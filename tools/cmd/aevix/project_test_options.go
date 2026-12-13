package main

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path"
	"path/filepath"
	"time"
)

type projectTestOptions struct {
	filter  string
	timeout time.Duration
	format  string
	isolate bool
}

func parseProjectTestFlags(args []string) (projectTestOptions, error) {
	var opts projectTestOptions
	flags := flag.NewFlagSet("aevix test", flag.ContinueOnError)
	flags.SetOutput(io.Discard)
	flags.StringVar(&opts.filter, "filter", "", "slash-separated glob matching test paths")
	flags.DurationVar(&opts.timeout, "timeout", 0, "time limit for each test executable; zero disables")
	flags.StringVar(&opts.format, "format", "text", "report format: text or json")
	flags.BoolVar(&opts.isolate, "isolate", false, "run each test executable in a fresh temporary working directory")
	if err := flags.Parse(args); err != nil {
		return opts, err
	}
	if flags.NArg() != 0 {
		return opts, fmt.Errorf("unexpected argument %q", flags.Arg(0))
	}
	if opts.filter != "" {
		if _, err := path.Match(opts.filter, ""); err != nil {
			return opts, fmt.Errorf("invalid --filter glob %q: %w", opts.filter, err)
		}
	}
	if opts.timeout < 0 {
		return opts, errors.New("--timeout cannot be negative")
	}
	if opts.format != "text" && opts.format != "json" {
		return opts, fmt.Errorf("unsupported test report format %q", opts.format)
	}
	return opts, nil
}

func (opts projectTestOptions) matches(label string) bool {
	if opts.filter == "" {
		return true
	}
	match, err := path.Match(opts.filter, filepath.ToSlash(filepath.Clean(label)))
	return err == nil && match
}

// Only the executable changes cwd; imports, sources and fixtures were
// already resolved against the project before this step.
func withProjectTestDirectory(projectRoot string, isolate bool, run func(string) error) (err error) {
	if !isolate {
		return run(projectRoot)
	}
	dir, err := os.MkdirTemp("", "aevix-project-test-")
	if err != nil {
		return fmt.Errorf("create isolated test directory: %w", err)
	}
	defer func() {
		if cleanupErr := os.RemoveAll(dir); cleanupErr != nil {
			err = errors.Join(err, fmt.Errorf("remove isolated test directory: %w", cleanupErr))
		}
	}()
	return run(dir)
}

func runProjectTestProgram(program, dir string, timeout time.Duration) error {
	return runProjectTestProgramTo(program, dir, timeout, os.Stdout)
}

func runProjectTestProgramTo(program, dir string, timeout time.Duration, stdout io.Writer) error {
	ctx := context.Background()
	if timeout > 0 {
		var cancel context.CancelFunc
		ctx, cancel = context.WithTimeout(ctx, timeout)
		defer cancel()
	}
	cmd := exec.CommandContext(ctx, program)
	// A descendant holding the capture pipe open must not hang the runner
	// after the test executable exits or is killed at its deadline.
	if stdout != os.Stdout {
		cmd.WaitDelay = 250 * time.Millisecond
	}
	cmd.Dir, cmd.Stdout, cmd.Stderr = dir, stdout, os.Stderr
	err := cmd.Run()
	if err != nil && errors.Is(ctx.Err(), context.DeadlineExceeded) {
		return fmt.Errorf("test exceeded %s: %w", timeout, context.DeadlineExceeded)
	}
	return err
}
