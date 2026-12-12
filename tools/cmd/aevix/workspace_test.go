package main

import (
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"
)

func TestLoadWorkspaceFindsMembersAndChecksPins(t *testing.T) {
	root := t.TempDir()
	write := func(name, text string) {
		t.Helper()
		p := filepath.Join(root, name)
		if err := os.MkdirAll(filepath.Dir(p), 0700); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(p, []byte(text), 0600); err != nil {
			t.Fatal(err)
		}
	}
	write(workspaceManifest, "[workspace]\nmembers = [\n\"libs/shared\", # retained comment\n\"app\",\n]\n")
	write(".aevix-version", "0.17.0\n")
	write("libs/shared/aevix.toml", "[build]\nentry = \"main.aev\"\n")
	write("app/aevix.toml", "[build]\nentry = \"main.aev\"\n")
	m, err := loadWorkspace(filepath.Join(root, "app"))
	if err != nil {
		t.Fatal(err)
	}
	if got := []string{m[0].label, m[1].label}; !reflect.DeepEqual(got, []string{"libs/shared", "app"}) {
		t.Fatal(got)
	}
	if err := checkWorkspaceMemberPin(m[0], "0.17.0"); err != nil {
		t.Fatal(err)
	}
	write("app/.aevix-version", "0.16.0\n")
	if err := checkWorkspaceMemberPin(m[1], "0.17.0"); err == nil || !strings.Contains(err.Error(), "0.16.0") {
		t.Fatalf("mismatched pin: %v", err)
	}
	write(workspaceManifest, "[workspace]\nmembers = [\"app\", \"./app\"]\n")
	if _, err := loadWorkspace(root); err == nil {
		t.Fatal("duplicate path accepted")
	}
	write(workspaceManifest, "[workspace]\nmembers = [\"../outside\"]\n")
	if _, err := loadWorkspace(root); err == nil {
		t.Fatal("escaping path accepted")
	}
	if err := os.Symlink(filepath.Join(root, "app"), filepath.Join(root, "link")); err == nil {
		write(workspaceManifest, "[workspace]\nmembers = [\"link\"]\n")
		if _, err := loadWorkspace(root); err == nil {
			t.Fatal("symlink accepted")
		}
	}
}
