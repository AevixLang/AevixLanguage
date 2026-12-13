package main

import (
	"context"
	"errors"
	"flag"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"testing"
	"time"
)

func TestParseProjectTestFlags(t *testing.T) {
	opts, err := parseProjectTestFlags([]string{"--filter", "tests/io_*.aev", "--timeout", "125ms", "--isolate"})
	if err != nil || opts.timeout != 125*time.Millisecond || !opts.isolate {
		t.Fatalf("options %+v: %v", opts, err)
	}
	for name, want := range map[string]bool{
		"./tests/io_chunk.aev":      true,
		"tests/nested/io_chunk.aev": false,
		"tests/terminal.aev":        false,
	} {
		if got := opts.matches(name); got != want {
			t.Errorf("%s matched %t; want %t", name, got, want)
		}
	}
	opts, err = parseProjectTestFlags(nil)
	if err != nil || opts.timeout != 0 || opts.isolate || !opts.matches("tests/legacy.aev") {
		t.Fatalf("default options %+v: %v", opts, err)
	}
	for _, args := range [][]string{
		{"--filter", "["}, {"--timeout", "-1ms"}, {"--timeout", "unknown"}, {"--format", "xml"}, {"--isolate=maybe"}, {"unexpected"}, {"--unknown"},
	} {
		if _, err := parseProjectTestFlags(args); err == nil {
			t.Errorf("accepted invalid flags %q", args)
		}
	}
	if _, err := parseProjectTestFlags([]string{"--help"}); !errors.Is(err, flag.ErrHelp) {
		t.Fatalf("--help: %v", err)
	}
}

func TestRunProjectTestProgramStatuses(t *testing.T) {
	if runtime.GOOS == "windows" {
		t.Skip("shell fixtures use a Unix executable header")
	}
	dir := t.TempDir()
	makeProgram := func(name, script string) string {
		t.Helper()
		p := filepath.Join(dir, name)
		if err := os.WriteFile(p, []byte("#!/bin/sh\n"+script+"\n"), 0700); err != nil {
			t.Fatal(err)
		}
		return p
	}
	if err := runProjectTestProgram(makeProgram("pass", "exit 0"), dir, 0); err != nil {
		t.Fatal(err)
	}
	var status *exec.ExitError
	if err := runProjectTestProgram(makeProgram("fail", "exit 7"), dir, time.Second); !errors.As(err, &status) || status.ExitCode() != 7 {
		t.Fatalf("want exit 7; got %v", err)
	}
	if err := runProjectTestProgram(makeProgram("slow", "exec /bin/sleep 5"), dir, 35*time.Millisecond); !errors.Is(err, context.DeadlineExceeded) {
		t.Fatalf("want timeout; got %v", err)
	}
}

func TestWithProjectTestDirectoryLegacy(t *testing.T) {
	root := t.TempDir()
	want := errors.New("test error")
	err := withProjectTestDirectory(root, false, func(dir string) error {
		if dir != root {
			t.Fatalf("legacy runtime directory %q, want %q", dir, root)
		}
		if err := os.WriteFile(filepath.Join(dir, "marker"), []byte("legacy"), 0600); err != nil {
			t.Fatal(err)
		}
		return want
	})
	data, readErr := os.ReadFile(filepath.Join(root, "marker"))
	if err != want || readErr != nil || string(data) != "legacy" {
		t.Fatalf("legacy result %v, file %q: %v", err, data, readErr)
	}
}

func TestWithProjectTestDirectoryCleansAfterProgram(t *testing.T) {
	if runtime.GOOS == "windows" {
		t.Skip("fixtures use a Unix executable header")
	}
	project := t.TempDir()
	temp := t.TempDir()
	t.Setenv("TMPDIR", temp)
	tests := []struct {
		name, tail string
		timeout    time.Duration
		status     int
	}{
		{name: "pass", tail: "exit 0"},
		{name: "fail", tail: "exit 7", status: 7},
		{name: "deadline", tail: "exec /bin/sleep 5", timeout: 50 * time.Millisecond},
	}
	used := make(map[string]bool)
	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			program := filepath.Join(project, tc.name)
			script := "#!/bin/sh\n[ ! -e marker ] || exit 99\nprintf new > marker\n" + tc.tail + "\n"
			if err := os.WriteFile(program, []byte(script), 0700); err != nil {
				t.Fatal(err)
			}
			var runtimeDir string
			err := withProjectTestDirectory(project, true, func(dir string) error {
				if filepath.Dir(dir) != temp || used[dir] {
					t.Fatalf("not a fresh temporary directory: %q", dir)
				}
				used[dir] = true
				runtimeDir = dir
				info, err := os.Stat(dir)
				if err != nil || info.Mode().Perm()&0077 != 0 {
					t.Fatalf("temporary directory is not private: %v, %v", info, err)
				}
				items, err := os.ReadDir(dir)
				if err != nil || len(items) != 0 {
					t.Fatalf("temporary directory not empty: %v, %v", items, err)
				}
				return runProjectTestProgram(program, dir, tc.timeout)
			})
			if tc.timeout > 0 {
				if !errors.Is(err, context.DeadlineExceeded) {
					t.Fatalf("expected deadline, got %v", err)
				}
			} else if tc.status != 0 {
				var status *exec.ExitError
				if !errors.As(err, &status) || status.ExitCode() != tc.status {
					t.Fatalf("expected exit %d, got %v", tc.status, err)
				}
			} else if err != nil {
				t.Fatal(err)
			}
			if _, err := os.Stat(runtimeDir); !errors.Is(err, os.ErrNotExist) {
				t.Fatalf("temporary directory survived test: %q: %v", runtimeDir, err)
			}
			if _, err := os.Stat(filepath.Join(project, "marker")); !errors.Is(err, os.ErrNotExist) {
				t.Fatalf("test wrote to the project directory: %v", err)
			}
		})
	}
}

func TestWithProjectTestDirectoryReportsSetupFailure(t *testing.T) {
	if runtime.GOOS == "windows" {
		t.Skip("TMPDIR selection is Unix-specific")
	}
	root := t.TempDir()
	t.Setenv("TMPDIR", filepath.Join(root, "nonexistent"))
	err := withProjectTestDirectory(root, true, func(string) error {
		t.Fatal("test ran even though creating its runtime directory failed")
		return nil
	})
	if !errors.Is(err, os.ErrNotExist) {
		t.Fatalf("expected directory setup error, got %v", err)
	}
}
