package main

import (
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
)

const workspaceManifest = "aevix.workspace.toml"
const workspaceUsage = "Usage: aevix workspace list|check|build|test|sync [--member PATH] [--locked [--offline]]"

type workspaceMember struct{ label, dir string }

func readSmallWorkspaceFile(filename string, max int64) ([]byte, error) {
	before, err := os.Lstat(filename)
	if err != nil {
		return nil, err
	}
	if !before.Mode().IsRegular() || before.Size() > max {
		return nil, fmt.Errorf("%s must be a regular file no larger than %d bytes", filename, max)
	}
	f, err := os.Open(filename)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	info, err := f.Stat()
	if err != nil || !os.SameFile(info, before) {
		return nil, fmt.Errorf("%s changed while opening", filename)
	}
	data, err := io.ReadAll(io.LimitReader(f, max+1))
	if int64(len(data)) > max {
		return nil, fmt.Errorf("%s exceeds %d bytes", filename, max)
	}
	return data, err
}

func parseWorkspaceMembers(data []byte) ([]string, error) {
	lines := strings.Split(string(data), "\n")
	section, found := false, false
	var members []string
	for i := 0; i < len(lines); i++ {
		line := trimManifestComment(lines[i])
		if line == "" {
			continue
		}
		if line == "[workspace]" && !section {
			section = true
			continue
		}
		key, value, ok := strings.Cut(line, "=")
		if !section || !ok || found || strings.TrimSpace(key) != "members" {
			return nil, fmt.Errorf("line %d: expected only [workspace] with one members array", i+1)
		}
		value = strings.TrimSpace(value)
		for strings.HasPrefix(value, "[") && !strings.HasSuffix(value, "]") && i+1 < len(lines) {
			i++
			value = strings.TrimSpace(value + " " + trimManifestComment(lines[i]))
		}
		if strings.HasSuffix(value, "]") {
			value = strings.TrimSuffix(strings.TrimSpace(strings.TrimSuffix(value, "]")), ",") + "]"
		}
		if !strings.HasPrefix(value, "[") || json.Unmarshal([]byte(value), &members) != nil ||
			len(members) == 0 || len(members) > 128 {
			return nil, errors.New("workspace members must list 1 to 128 project-relative paths")
		}
		found = true
	}
	if !found {
		return nil, errors.New("workspace is missing a members array")
	}
	return members, nil
}

func loadWorkspace(dir string) ([]workspaceMember, error) {
	start, err := filepath.Abs(dir)
	if err != nil {
		return nil, err
	}
	start, err = filepath.EvalSymlinks(start)
	if err != nil {
		return nil, err
	}
	for root := start; ; root = filepath.Dir(root) {
		stage := filepath.Join(root, workspaceManifest)
		data, err := readSmallWorkspaceFile(stage, 64<<10)
		if err == nil {
			paths, err := parseWorkspaceMembers(data)
			if err != nil {
				return nil, fmt.Errorf("%s: %w", stage, err)
			}
			seen := map[string]bool{}
			members := make([]workspaceMember, 0, len(paths))
			for _, name := range paths {
				local := filepath.FromSlash(name)
				if !filepath.IsLocal(local) || filepath.Clean(local) == "." {
					return nil, fmt.Errorf("workspace member %q must be a project subdirectory", name)
				}
				local = filepath.Clean(local)
				full := filepath.Join(root, local)
				physical, err := filepath.EvalSymlinks(full)
				if err != nil {
					return nil, fmt.Errorf("workspace member %q: %w", name, err)
				}
				if physical != full {
					return nil, fmt.Errorf("workspace member %q must not traverse symlinks", name)
				}
				if seen[full] {
					return nil, fmt.Errorf("duplicate workspace member %q", name)
				}
				seen[full] = true
				info, err := os.Lstat(filepath.Join(physical, projectManifest))
				if err != nil || !info.Mode().IsRegular() {
					return nil, fmt.Errorf("workspace member %q requires its own regular %s", name, projectManifest)
				}
				members = append(members, workspaceMember{filepath.ToSlash(local), physical})
			}
			return members, nil
		}
		if !errors.Is(err, os.ErrNotExist) {
			return nil, err
		}
		if root == filepath.Dir(root) {
			return nil, fmt.Errorf("no %s in %s or its parents", workspaceManifest, start)
		}
	}
}

func checkWorkspaceMemberPin(member workspaceMember, selected string) error {
	for dir := member.dir; ; dir = filepath.Dir(dir) {
		path := filepath.Join(dir, ".aevix-version")
		data, err := readSmallWorkspaceFile(path, 128)
		if err == nil {
			pin := strings.TrimSpace(string(data))
			if pin != selected {
				return fmt.Errorf("%s pins Aevix %q in %s, but workspace is running %s",
					member.label, pin, path, selected)
			}
			return nil
		}
		if !errors.Is(err, os.ErrNotExist) {
			return err
		}
		if dir == filepath.Dir(dir) {
			return nil
		}
	}
}

func executeWorkspace(args []string, out io.Writer) error {
	if len(args) == 1 && (args[0] == "--help" || args[0] == "-h") {
		_, err := fmt.Fprintln(out, workspaceUsage)
		return err
	}
	if len(args) == 0 {
		return errors.New(workspaceUsage)
	}
	action := args[0]
	switch action {
	case "list", "check", "build", "test", "sync":
	default:
		return errors.New(workspaceUsage)
	}
	flags := flag.NewFlagSet("aevix workspace", flag.ContinueOnError)
	flags.SetOutput(io.Discard)
	only := flags.String("member", "", "select one project-relative path")
	locked := flags.Bool("locked", false, "use member lockfiles")
	offline := flags.Bool("offline", false, "do not fetch packages")
	if err := flags.Parse(args[1:]); err != nil {
		if errors.Is(err, flag.ErrHelp) {
			_, err = fmt.Fprintln(out, workspaceUsage)
			return err
		}
		return err
	}
	if flags.NArg() != 0 || action != "sync" && (*locked || *offline) || action == "sync" && !*locked {
		return errors.New(workspaceUsage)
	}
	members, err := loadWorkspace(workDir)
	if err != nil {
		return err
	}
	if *only != "" {
		wanted := filepath.ToSlash(filepath.Clean(filepath.FromSlash(*only)))
		var selected []workspaceMember
		for _, member := range members {
			if member.label == wanted {
				selected = append(selected, member)
			}
		}
		if len(selected) == 0 {
			return fmt.Errorf("no workspace member %q", *only)
		}
		members = selected
	}
	if action == "list" {
		for _, member := range members {
			if _, err := fmt.Fprintln(out, member.label); err != nil {
				return err
			}
		}
		return nil
	}
	// The driver is already the pinned executable chosen by the launcher.
	// Don't run member commands under the wrong compiler without warning.
	for _, member := range members {
		if err := checkWorkspaceMemberPin(member, releaseVersion); err != nil {
			return err
		}
	}
	compiler, err := os.Executable()
	if err != nil {
		return err
	}
	root, err := filepath.Abs(rootDir)
	if err != nil {
		return err
	}
	child := []string{"-root", root, action}
	if action == "check" {
		child = append(child, "--project")
	}
	if action == "sync" {
		child = []string{"-root", root, "pkg", "install", "--locked"}
		if *offline {
			child = append(child, "--offline")
		}
	}
	failures := 0
	for _, member := range members {
		if _, err := fmt.Fprintf(out, "==> %s\n", member.label); err != nil {
			return err
		}
		cmd := exec.Command(compiler, child...)
		cmd.Dir, cmd.Stdout, cmd.Stderr, cmd.Stdin = member.dir, out, os.Stderr, os.Stdin
		if err := cmd.Run(); err != nil {
			failures++
			fmt.Fprintf(os.Stderr, "%s: %v\n", member.label, err)
		}
	}
	if failures != 0 {
		return fmt.Errorf("%d of %d workspace members failed", failures, len(members))
	}
	return nil
}
