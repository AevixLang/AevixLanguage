package main

import (
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
)

func TestBundleValidatesOptionalSQLiteProvider(t *testing.T) {
	for _, test := range []struct {
		name, failure string
	}{
		{"prior", ""}, {"complete", ""}, {"missing", "missing or invalid SQLite"},
		{"corrupt", "does not match provider metadata"}, {"unmarked", "without provider metadata"},
		{"bad-source", "invalid SQLite provider metadata"}, {"thin", "not a nonempty ordinary static SQLite archive"},
	} {
		t.Run(test.name, func(t *testing.T) {
			root := t.TempDir()
			write := func(relative, contents string, mode os.FileMode) {
				t.Helper()
				p := filepath.Join(root, filepath.FromSlash(relative))
				if err := os.MkdirAll(filepath.Dir(p), 0755); err != nil {
					t.Fatal(err)
				}
				if err := os.WriteFile(p, []byte(contents), mode); err != nil {
					t.Fatal(err)
				}
			}
			m := manifest{Schema: 1, Version: "0.19.0", Target: runtime.GOOS + "-" + runtime.GOARCH}
			for _, name := range commands {
				write("bin/"+name, "fixture", 0755)
			}
			if test.name != "prior" {
				m.SQLite = &sqlitePayload{SQLiteVersion: "3.55.0", SourceSHA3: strings.Repeat("ab", 32), Files: make(map[string]string)}
				for i, spec := range sqliteFiles {
					data := "provider fixture"
					if spec.archive {
						data = "!<arch>\nfixture"
					}
					if test.name == "thin" && i == 0 {
						data = "!<thin>\nfixture"
					}
					m.SQLite.Files[spec.path] = fmt.Sprintf("%x", sha256.Sum256([]byte(data)))
					if test.name == "missing" && i == 0 {
						continue
					}
					if test.name == "corrupt" && i == 2 {
						data += " changed"
					}
					write(spec.path, data, 0644)
				}
			}
			if test.name == "unmarked" {
				m.SQLite = nil
			}
			if test.name == "bad-source" {
				m.SQLite.SourceSHA3 = "not-verified"
			}
			data, err := json.Marshal(m)
			if err != nil {
				t.Fatal(err)
			}
			write("share/aevix/install.json", string(data), 0644)
			err = validateContents(root, m.Version)
			if test.failure == "" && err != nil || test.failure != "" && (err == nil || !strings.Contains(err.Error(), test.failure)) {
				t.Fatalf("validateContents: %v; expected %q", err, test.failure)
			}
		})
	}
}
