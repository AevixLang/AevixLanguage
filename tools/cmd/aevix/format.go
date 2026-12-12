package main

import (
	"bytes"
	"errors"
	"flag"
	"fmt"
	"io"
	"io/fs"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
)

const formatUsage = "Usage: aevix fmt [--stdin | [--check] [FILE]]"
const maxFormatSource = 8 << 20
const maxFormatProjectChanges = 64 << 20

type formatEdit struct {
	path          string
	before, after []byte
	mode          os.FileMode
}

func executeFormat(args []string, out io.Writer) error {
	flags := flag.NewFlagSet("aevix fmt", flag.ContinueOnError)
	flags.SetOutput(io.Discard)
	check := flags.Bool("check", false, "show paths that would change, without writing")
	stdin := flags.Bool("stdin", false, "format an editor buffer without writing to disk")
	if err := flags.Parse(args); err != nil {
		if errors.Is(err, flag.ErrHelp) {
			_, err = fmt.Fprintln(out, formatUsage)
			return err
		}
		return fmt.Errorf("%s\n%w", formatUsage, err)
	}
	if *stdin {
		if *check || flags.NArg() != 0 {
			return errors.New(formatUsage)
		}
		source, err := io.ReadAll(io.LimitReader(os.Stdin, maxFormatSource+1))
		if err != nil {
			return err
		}
		if len(source) > maxFormatSource {
			return fmt.Errorf("source exceeds %d MiB", maxFormatSource>>20)
		}
		formatted, err := formatSourceBytes(source)
		if err != nil {
			return err
		}
		_, err = out.Write(formatted)
		return err
	}
	if flags.NArg() > 1 {
		return errors.New(formatUsage)
	}
	base := workDir
	var inputs []string
	if flags.NArg() == 1 {
		source := flags.Arg(0)
		if !filepath.IsAbs(source) {
			source = filepath.Join(workDir, source)
		}
		if filepath.Ext(source) != ".aev" {
			return fmt.Errorf("%s: expected an .aev source file", source)
		}
		inputs = []string{source}
	} else {
		project, err := loadProject(workDir)
		if err != nil {
			return err
		}
		base = project.root
		inputs, err = formatProjectFiles(base)
		if err != nil {
			return err
		}
	}

	edits := make([]formatEdit, 0)
	total := 0
	for _, file := range inputs {
		label := formatLabel(base, file)
		original, mode, err := readFormatFile(file)
		if err != nil {
			return fmt.Errorf("%s: %w", label, err)
		}
		if flags.NArg() == 0 && isGeneratedFormatSource(original) {
			continue
		}
		formatted, err := formatSourceBytes(original)
		if err != nil {
			return fmt.Errorf("%s:%w", label, err)
		}
		if bytes.Equal(original, formatted) {
			continue
		}
		total += len(original) + len(formatted)
		if total > maxFormatProjectChanges {
			return fmt.Errorf("format preview exceeds %d MiB; format individual files instead", maxFormatProjectChanges>>20)
		}
		edits = append(edits, formatEdit{file, original, formatted, mode})
	}

	// Do not write anything until all selected sources have parsed and
	// passed token/comment equivalence, including in project mode.
	for _, edit := range edits {
		if !*check {
			if err := writeFormatEdit(edit); err != nil {
				return fmt.Errorf("%s: %w", formatLabel(base, edit.path), err)
			}
		}
		if _, err := fmt.Fprintln(out, formatLabel(base, edit.path)); err != nil {
			return err
		}
	}
	if *check && len(edits) > 0 {
		return fmt.Errorf("%d Aevix source file(s) need formatting", len(edits))
	}
	return nil
}

func formatSourceBytes(source []byte) ([]byte, error) {
	cmd := exec.Command(nativeComponent("aevix-frontend"), "--format-stdin")
	cmd.Stdin = bytes.NewReader(source)
	var diagnostic bytes.Buffer
	cmd.Stderr = &diagnostic
	formatted, err := cmd.Output()
	if err != nil {
		if message := strings.TrimSpace(diagnostic.String()); message != "" {
			return nil, errors.New(message)
		}
		return nil, fmt.Errorf("formatter failed: %w", err)
	}
	return formatted, nil
}

func formatLabel(base, file string) string {
	if rel, err := filepath.Rel(base, file); err == nil && filepath.IsLocal(rel) {
		return filepath.ToSlash(rel)
	}
	return file
}

func formatProjectFiles(root string) ([]string, error) {
	var files []string
	err := filepath.WalkDir(root, func(file string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if file == root {
			return nil
		}
		if d.IsDir() {
			switch d.Name() {
			case "deps", "vendor", "build", "dist", "generated":
				return filepath.SkipDir
			}
			if strings.HasPrefix(d.Name(), ".") {
				return filepath.SkipDir
			}
			if _, err := os.Lstat(filepath.Join(file, projectManifest)); err == nil {
				return filepath.SkipDir // a different project
			} else if !errors.Is(err, os.ErrNotExist) {
				return err
			}
			return nil
		}
		if d.Type().IsRegular() && filepath.Ext(d.Name()) == ".aev" && !strings.HasPrefix(d.Name(), ".") {
			files = append(files, file)
		}
		return nil
	})
	return files, err
}

func isGeneratedFormatSource(source []byte) bool {
	line, _, _ := bytes.Cut(source, []byte{'\n'})
	line = bytes.TrimSpace(line)
	return bytes.HasPrefix(line, []byte("// Code generated ")) && bytes.HasSuffix(line, []byte(" DO NOT EDIT."))
}

func readFormatFile(path string) ([]byte, os.FileMode, error) {
	info, err := os.Lstat(path)
	if err != nil {
		return nil, 0, err
	}
	if !info.Mode().IsRegular() {
		return nil, 0, errors.New("expected a regular file, not a symlink")
	}
	file, err := os.Open(path)
	if err != nil {
		return nil, 0, err
	}
	defer file.Close()
	opened, err := file.Stat()
	if err != nil {
		return nil, 0, err
	}
	if !os.SameFile(info, opened) {
		return nil, 0, errors.New("file changed while opening")
	}
	data, err := io.ReadAll(io.LimitReader(file, maxFormatSource+1))
	if len(data) > maxFormatSource {
		return nil, 0, fmt.Errorf("source exceeds %d MiB", maxFormatSource>>20)
	}
	return data, info.Mode().Perm(), err
}

func writeFormatEdit(edit formatEdit) error {
	tmp, err := os.CreateTemp(filepath.Dir(edit.path), ".aevix-fmt-")
	if err != nil {
		return err
	}
	defer os.Remove(tmp.Name())
	defer tmp.Close()
	if _, err := tmp.Write(edit.after); err != nil {
		return err
	}
	if err := tmp.Chmod(edit.mode); err != nil {
		return err
	}
	if err := tmp.Close(); err != nil {
		return err
	}
	latest, mode, err := readFormatFile(edit.path)
	if err != nil {
		return err
	}
	if mode != edit.mode || !bytes.Equal(latest, edit.before) {
		return errors.New("file changed while formatting; retry")
	}
	return os.Rename(tmp.Name(), edit.path)
}
