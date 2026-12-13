package main

import (
	"errors"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
)

const managedSymbolsMarker = ".aevix-generated-symbols"
const managedSymbolsVersion = "aevix-dsym-v1\n"

func copyDarwinSymbols(source, out string) error {
	return filepath.WalkDir(source, func(p string, entry fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		rel, err := filepath.Rel(source, p)
		if err != nil {
			return err
		}
		dest := filepath.Join(out, rel)
		if entry.IsDir() {
			return os.Mkdir(dest, 0755)
		}
		if !entry.Type().IsRegular() {
			return errors.New("unexpected non-regular file in generated dSYM")
		}
		in, err := os.Open(p)
		if err != nil {
			return err
		}
		defer in.Close()
		f, err := os.OpenFile(dest, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0644)
		if err != nil {
			return err
		}
		_, copyErr := io.Copy(f, in)
		return errors.Join(copyErr, f.Close())
	})
}

// Darwin keeps DWARF in the object until dsymutil stitches it together.
// Publish the generated sidecar before removing the isolated build tree.
// Do not replace external bundles the CLI did not create.
func publishDarwinDebugExecutable(program, out string) error {
	dest := out + ".dSYM"
	var hasPrevious bool
	if info, err := os.Lstat(dest); err == nil {
		if !info.IsDir() {
			return fmt.Errorf("refusing to replace non-Aevix symbol bundle %q", dest)
		}
		marker := filepath.Join(dest, managedSymbolsMarker)
		markerInfo, markErr := os.Lstat(marker)
		if markErr != nil || !markerInfo.Mode().IsRegular() ||
			markerInfo.Size() != int64(len(managedSymbolsVersion)) {
			return fmt.Errorf("refusing to replace non-Aevix symbol bundle %q", dest)
		}
		version, err := os.ReadFile(marker)
		if err != nil || string(version) != managedSymbolsVersion {
			return fmt.Errorf("refusing to replace non-Aevix symbol bundle %q", dest)
		}
		hasPrevious = true
	} else if !errors.Is(err, os.ErrNotExist) {
		return err
	}

	stage, err := os.MkdirTemp(filepath.Dir(out), ".aevix-debug-")
	if err != nil {
		return err
	}
	keepStage := false
	defer func() {
		if !keepStage {
			_ = os.RemoveAll(stage)
		}
	}()
	candidate, previous := filepath.Join(stage, "new.dSYM"), filepath.Join(stage, "old.dSYM")
	if err := copyDarwinSymbols(program+".dSYM", candidate); err != nil {
		return err
	}
	dwarf := filepath.Join(candidate, "Contents", "Resources", "DWARF")
	if filepath.Base(out) != filepath.Base(program) {
		if err := os.Rename(filepath.Join(dwarf, filepath.Base(program)), filepath.Join(dwarf, filepath.Base(out))); err != nil {
			return err
		}
	}
	if err := os.WriteFile(filepath.Join(candidate, managedSymbolsMarker), []byte(managedSymbolsVersion), 0644); err != nil {
		return err
	}
	if hasPrevious {
		if err := os.Rename(dest, previous); err != nil {
			return err
		}
	}

	restore := func() error {
		if !hasPrevious {
			return nil
		}
		if err := os.Rename(previous, dest); err != nil {
			// Leave the user's old debugger symbols recoverable if their
			// output directory changed concurrently.
			recovery := dest + ".aevix-previous"
			if _, statErr := os.Lstat(recovery); errors.Is(statErr, os.ErrNotExist) {
				if os.Rename(previous, recovery) == nil {
					return fmt.Errorf("previous symbols are in %s: %w", recovery, err)
				}
			}
			keepStage = true
			return fmt.Errorf("could not restore previous symbols; preserved at %s: %w", previous, err)
		}
		return nil
	}
	if err := os.Rename(candidate, dest); err != nil {
		return errors.Join(err, restore())
	}
	if err := publishExecutable(program, out); err != nil {
		rollback := os.Rename(dest, candidate)
		return errors.Join(err, rollback, restore())
	}
	return nil
}
