package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

const maxTestStdout = 4 << 20

type projectTestExpectation struct {
	stdoutFile string
	exitCode   *int
}

func (p *projectConfig) parseTestExpectation(section, line string) error {
	var testPath string
	decoder := json.NewDecoder(strings.NewReader(line))
	if !strings.HasPrefix(line, "\"") || decoder.Decode(&testPath) != nil ||
		!filepath.IsLocal(testPath) || filepath.Ext(testPath) != ".aev" {
		return errors.New("expected a quoted project-relative .aev test path")
	}
	key := filepath.Clean(testPath)
	value := strings.TrimSpace(line[decoder.InputOffset():])
	if !strings.HasPrefix(value, "=") {
		return fmt.Errorf("missing '=' after test path %q", testPath)
	}
	value = strings.TrimSpace(value[1:])
	expect := p.expect[key]
	switch section {
	case "test.stdout":
		if expect.stdoutFile != "" {
			return fmt.Errorf("duplicate stdout expectation for %q", testPath)
		}
		if !strings.HasPrefix(value, "\"") || json.Unmarshal([]byte(value), &expect.stdoutFile) != nil ||
			!filepath.IsLocal(expect.stdoutFile) {
			return errors.New("expected a quoted project-relative stdout fixture path")
		}
	case "test.exit":
		if expect.exitCode != nil {
			return fmt.Errorf("duplicate exit expectation for %q", testPath)
		}
		code, err := strconv.Atoi(value)
		if err != nil || code < 0 || code > 255 {
			return errors.New("expected an exit status from 0 to 255")
		}
		expect.exitCode = &code
	}
	if p.expect == nil {
		p.expect = make(map[string]projectTestExpectation)
	}
	p.expect[key] = expect
	return nil
}

func (p projectConfig) expectedTestStdout(expect projectTestExpectation) ([]byte, error) {
	if expect.stdoutFile == "" {
		return nil, nil
	}
	name := expect.stdoutFile
	resolved, err := filepath.EvalSymlinks(filepath.Join(p.root, name))
	if err != nil {
		return nil, fmt.Errorf("read expected stdout %q: %w", name, err)
	}
	rel, err := filepath.Rel(p.root, resolved)
	if err != nil || !filepath.IsLocal(rel) {
		return nil, fmt.Errorf("stdout fixture %q resolves outside the project", name)
	}
	info, err := os.Stat(resolved)
	if err != nil || !info.Mode().IsRegular() {
		return nil, fmt.Errorf("stdout fixture %q must be a regular file", name)
	}
	in, err := os.Open(resolved)
	if err != nil {
		return nil, err
	}
	defer in.Close()
	opened, err := in.Stat()
	if err != nil || !os.SameFile(info, opened) {
		return nil, fmt.Errorf("stdout fixture %q changed while opening", name)
	}
	data, err := io.ReadAll(io.LimitReader(in, maxTestStdout+1))
	if len(data) > maxTestStdout {
		return nil, fmt.Errorf("stdout fixture %q exceeds %d MiB", name, maxTestStdout>>20)
	}
	return data, err
}

type limitedTestOutput struct {
	buffer   bytes.Buffer
	overflow bool
}

func (b *limitedTestOutput) Write(p []byte) (int, error) {
	n := len(p)
	if left := maxTestStdout - b.buffer.Len(); len(p) > left {
		p = p[:left]
		b.overflow = true
	}
	_, _ = b.buffer.Write(p)
	return n, nil
}

func runProjectTestWithExpectation(program, dir string, timeout time.Duration, expect projectTestExpectation, expectedStdout []byte) error {
	var captured limitedTestOutput
	var stdout io.Writer = os.Stdout
	if expect.stdoutFile != "" {
		stdout = &captured
	}
	err := runProjectTestProgramTo(program, dir, timeout, stdout)
	got := 0
	if err != nil {
		var status *exec.ExitError
		if expect.exitCode == nil || !errors.As(err, &status) || status.ExitCode() < 0 {
			return err
		}
		got = status.ExitCode()
	}
	if expect.exitCode != nil && got != *expect.exitCode {
		return fmt.Errorf("exit status %d, want %d", got, *expect.exitCode)
	}
	if expect.stdoutFile == "" {
		return nil
	}
	if captured.overflow {
		return fmt.Errorf("test stdout exceeds %d MiB", maxTestStdout>>20)
	}
	if !bytes.Equal(captured.buffer.Bytes(), expectedStdout) {
		pos := 0
		for pos < captured.buffer.Len() && pos < len(expectedStdout) && captured.buffer.Bytes()[pos] == expectedStdout[pos] {
			pos++
		}
		return fmt.Errorf("stdout differs at byte %d (got %d bytes; %q has %d bytes)", pos+1, captured.buffer.Len(), expect.stdoutFile, len(expectedStdout))
	}
	return nil
}
