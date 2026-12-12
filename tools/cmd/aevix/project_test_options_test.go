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
	opts, err := parseProjectTestFlags([]string{"--filter", "tests/io_*.aev", "--timeout", "125ms"})
	if err != nil || opts.timeout != 125*time.Millisecond {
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
	if err != nil || opts.timeout != 0 || !opts.matches("tests/legacy.aev") {
		t.Fatalf("default options %+v: %v", opts, err)
	}
	for _, args := range [][]string{
		{"--filter", "["}, {"--timeout", "-1ms"}, {"--timeout", "unknown"}, {"--format", "xml"}, {"unexpected"}, {"--unknown"},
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
