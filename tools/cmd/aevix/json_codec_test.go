package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestPublishNewCodec(t *testing.T) {
	dir := t.TempDir()
	dest := filepath.Join(dir, "model.aev")
	if err := publishNewCodec(dest, "first"); err != nil {
		t.Fatal(err)
	}
	if err := publishNewCodec(dest, "second"); err == nil || !strings.Contains(err.Error(), "already exists") {
		t.Fatal(err)
	}
	b, err := os.ReadFile(dest)
	if err != nil || string(b) != "first" {
		t.Fatalf("original destination changed: %q, %v", b, err)
	}
	entries, err := os.ReadDir(dir)
	if err != nil || len(entries) != 1 {
		t.Fatalf("temporary output leaked: %+v, %v", entries, err)
	}
}
