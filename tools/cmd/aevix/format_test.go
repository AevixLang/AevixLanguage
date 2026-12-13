package main

import (
	"os"
	"path/filepath"
	"reflect"
	"testing"
)

func TestFormatProjectFilesKeepsLocalScope(t *testing.T) {
	root := t.TempDir()
	write := func(name string) {
		t.Helper()
		p := filepath.Join(root, name)
		if err := os.MkdirAll(filepath.Dir(p), 0700); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(p, nil, 0600); err != nil {
			t.Fatal(err)
		}
	}
	for _, name := range []string{
		"aevix.toml", "main.aev", "src/main.aev", "readme.md", ".hidden.aev",
		".aevix/cache.aev", "deps/other.aev", "generated/out.aev", "build/out.aev",
		"nested/aevix.toml", "nested/main.aev",
	} {
		write(name)
	}
	if err := os.Symlink(filepath.Join(root, "main.aev"), filepath.Join(root, "linked.aev")); err == nil {
		if _, _, err := readFormatFile(filepath.Join(root, "linked.aev")); err == nil {
			t.Fatal("explicit symlink must not be rewritten")
		}
	}
	got, err := formatProjectFiles(root)
	if err != nil {
		t.Fatal(err)
	}
	for i := range got {
		got[i] = formatLabel(root, got[i])
	}
	if want := []string{"main.aev", "src/main.aev"}; !reflect.DeepEqual(got, want) {
		t.Fatalf("files %q, want %q", got, want)
	}
}

func TestWriteFormatEditChecksCurrentBytes(t *testing.T) {
	path := filepath.Join(t.TempDir(), "main.aev")
	if err := os.WriteFile(path, []byte("first"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := writeFormatEdit(formatEdit{path, []byte("stale"), []byte("new"), 0600}); err == nil {
		t.Fatal("stale edit unexpectedly succeeded")
	}
	if bytes, _ := os.ReadFile(path); string(bytes) != "first" {
		t.Fatalf("file changed: %q", bytes)
	}
	if err := writeFormatEdit(formatEdit{path, []byte("first"), []byte("new"), 0600}); err != nil {
		t.Fatal(err)
	}
	if bytes, _ := os.ReadFile(path); string(bytes) != "new" {
		t.Fatalf("wrong result: %q", bytes)
	}
	if info, err := os.Stat(path); err != nil || info.Mode().Perm() != 0600 {
		t.Fatalf("wrong mode: %v %v", info, err)
	}
}
