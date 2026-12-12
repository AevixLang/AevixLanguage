package main

import (
	"os"
	"path/filepath"
	"testing"
)

func debugSymbolFixture(t *testing.T, dir, label string) string {
	t.Helper()
	program := filepath.Join(dir, label, "program")
	dwarf := filepath.Join(program+".dSYM", "Contents", "Resources", "DWARF")
	if err := os.MkdirAll(dwarf, 0700); err != nil {
		t.Fatal(err)
	}
	for name, mode := range map[string]os.FileMode{program: 0700, filepath.Join(dwarf, "program"): 0600} {
		if err := os.WriteFile(name, []byte(label), mode); err != nil {
			t.Fatal(err)
		}
	}
	return program
}

func TestPublishDarwinDebugExecutableNamesAndUpdates(t *testing.T) {
	dir := t.TempDir()
	first := debugSymbolFixture(t, dir, "first")
	second := debugSymbolFixture(t, dir, "second")
	out := filepath.Join(dir, "different")
	for _, fixture := range []struct{ input, want string }{{first, "first"}, {second, "second"}} {
		if err := publishDarwinDebugExecutable(fixture.input, out); err != nil {
			t.Fatal(err)
		}
		for _, name := range []string{out, filepath.Join(out+".dSYM", "Contents", "Resources", "DWARF", "different")} {
			got, err := os.ReadFile(name)
			if err != nil || string(got) != fixture.want {
				t.Fatalf("%s: got %q (%v), want %q", name, got, err, fixture.want)
			}
		}
	}
}

func TestPublishDarwinDebugExecutablePreservesForeignAndRollsBack(t *testing.T) {
	dir := t.TempDir()
	first := debugSymbolFixture(t, dir, "first")
	second := debugSymbolFixture(t, dir, "second")
	foreign := filepath.Join(dir, "foreign")
	if err := os.Mkdir(foreign+".dSYM", 0700); err != nil {
		t.Fatal(err)
	}
	if err := publishDarwinDebugExecutable(first, foreign); err == nil {
		t.Fatal("foreign bundle must not be overwritten")
	}
	if _, err := os.Stat(foreign); !os.IsNotExist(err) {
		t.Fatal("executable was published despite the foreign bundle")
	}
	out := filepath.Join(dir, "output")
	if err := publishDarwinDebugExecutable(first, out); err != nil {
		t.Fatal(err)
	}
	// Fail final executable publication after preparing its new symbols.
	if err := os.Remove(second); err != nil {
		t.Fatal(err)
	}
	if err := publishDarwinDebugExecutable(second, out); err == nil {
		t.Fatal("missing binary unexpectedly published")
	}
	for _, name := range []string{out, filepath.Join(out+".dSYM", "Contents", "Resources", "DWARF", "output")} {
		got, err := os.ReadFile(name)
		if err != nil || string(got) != "first" {
			t.Fatalf("previous output %q not restored: %q, %v", name, got, err)
		}
	}
}
