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

func TestBundleValidatesOptionalTLSProvider(t *testing.T) {
	for _, test := range []struct {
		name, failure string
	}{
		{"older", ""},
		{"complete", ""},
		{"missing", "missing or invalid TLS bundle file"},
		{"modified", "does not match provider metadata"},
		{"symlink", "missing or invalid TLS bundle file"},
		{"thin", "not a nonempty ordinary static TLS archive"},
		{"bad-version", "invalid OpenSSL provider metadata"},
		{"bad-source-sha", "invalid OpenSSL provider metadata"},
		{"unexpected-inventory", "invalid OpenSSL provider metadata"},
		{"unmarked-payload", "without provider metadata"},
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
			m := manifest{Schema: 1, Version: "0.18.0", Target: runtime.GOOS + "-" + runtime.GOARCH}
			for _, name := range commands {
				write("bin/"+name, "fixture", 0755)
			}
			if test.name != "older" {
				m.TLS = &tlsPayload{OpenSSLVersion: "3.5.0", SourceSHA256: strings.Repeat("ab", 32), Files: make(map[string]string)}
				for i, spec := range tlsFiles {
					data := "public upstream notice"
					if spec.archive {
						data = "!<arch>\nfixture"
					}
					if test.name == "thin" && i == 0 {
						data = "!<thin>\nfixture"
					}
					m.TLS.Files[spec.path] = fmt.Sprintf("%x", sha256.Sum256([]byte(data)))
					if test.name == "missing" && i == 0 {
						continue
					}
					if test.name == "modified" && i == 0 {
						data += " modified"
					}
					write(spec.path, data, 0644)
				}
			}
			switch test.name {
			case "symlink":
				if runtime.GOOS == "windows" {
					t.Skip("symlink fixture needs a native POSIX installer")
				}
				p := filepath.Join(root, filepath.FromSlash(tlsFiles[0].path))
				if err := os.Remove(p); err != nil {
					t.Fatal(err)
				}
				if err := os.Symlink("libssl.a", p); err != nil {
					t.Fatal(err)
				}
			case "bad-version":
				m.TLS.OpenSSLVersion = "1.1.1"
			case "bad-source-sha":
				m.TLS.SourceSHA256 = "unpinned"
			case "unexpected-inventory":
				m.TLS.Files["untrusted"] = strings.Repeat("aa", 32)
			case "unmarked-payload":
				m.TLS = nil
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
