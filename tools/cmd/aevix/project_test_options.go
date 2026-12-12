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
}

func parseProjectTestFlags(args []string) (projectTestOptions, error) {
	var opts projectTestOptions
	flags := flag.NewFlagSet("aevix test", flag.ContinueOnError)
	flags.SetOutput(io.Discard)
	flags.StringVar(&opts.filter, "filter", "", "slash-separated glob matching test paths")
	flags.DurationVar(&opts.timeout, "timeout", 0, "time limit for each test executable; zero disables")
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
	return opts, nil
}

func (opts projectTestOptions) matches(label string) bool {
	if opts.filter == "" {
		return true
	}
	match, err := path.Match(opts.filter, filepath.ToSlash(filepath.Clean(label)))
	return err == nil && match
}

func runProjectTestProgram(program, dir string, timeout time.Duration) error {
	ctx := context.Background()
	if timeout > 0 {
		var cancel context.CancelFunc
		ctx, cancel = context.WithTimeout(ctx, timeout)
		defer cancel()
	}
	cmd := exec.CommandContext(ctx, program)
	cmd.Dir, cmd.Stdout, cmd.Stderr = dir, os.Stdout, os.Stderr
	err := cmd.Run()
	if err != nil && errors.Is(ctx.Err(), context.DeadlineExceeded) {
		return fmt.Errorf("test exceeded %s: %w", timeout, context.DeadlineExceeded)
	}
	return err
}
