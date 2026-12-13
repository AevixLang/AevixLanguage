package main

import (
	"fmt"
	"os"
	"path/filepath"
	"regexp"
)

const sqliteArchiveLimit = 16 << 20
const sqliteTextLimit = 1 << 20

var sqliteVersion = regexp.MustCompile(`^3\.[0-9]+\.[0-9]+$`)
var sqliteFiles = []struct {
	path    string
	archive bool
}{
	{"libexec/aevix/sqlite/libaevix-sqlite.a", true},
	{"libexec/aevix/sqlite/libsqlite3.a", true},
	{"share/aevix/packages/sqlite/sqlite.aev", false},
	{"share/aevix/licenses/SQLite.txt", false},
	{"share/aevix/licenses/SQLite-provenance.json", false},
}

type sqlitePayload struct {
	SQLiteVersion string            `json:"sqlite_version"`
	SourceSHA3    string            `json:"source_sha3_256"`
	Files         map[string]string `json:"files"`
}

func validateSQLitePayload(root string, payload *sqlitePayload) error {
	root = filepath.Clean(root)
	if payload == nil {
		for _, spec := range sqliteFiles {
			if _, err := os.Lstat(filepath.Join(root, filepath.FromSlash(spec.path))); !os.IsNotExist(err) {
				return fmt.Errorf("bundle contains SQLite data without provider metadata: %s", spec.path)
			}
		}
		return nil
	}
	if !sqliteVersion.MatchString(payload.SQLiteVersion) ||
		!componentDigestPattern.MatchString(payload.SourceSHA3) || len(payload.Files) != len(sqliteFiles) {
		return fmt.Errorf("invalid SQLite provider metadata")
	}
	for _, spec := range sqliteFiles {
		want := payload.Files[spec.path]
		if !componentDigestPattern.MatchString(want) {
			return fmt.Errorf("missing or invalid SQLite fingerprint: %s", spec.path)
		}
		p := filepath.Join(root, filepath.FromSlash(spec.path))
		for parent := filepath.Dir(p); parent != root; parent = filepath.Dir(parent) {
			info, err := os.Lstat(parent)
			if err != nil || !info.IsDir() {
				return fmt.Errorf("untrusted SQLite bundle directory: %s", parent)
			}
		}
		info, err := os.Lstat(p)
		limit := int64(sqliteTextLimit)
		if spec.archive {
			limit = sqliteArchiveLimit
		}
		if err != nil || !info.Mode().IsRegular() || info.Size() <= 0 ||
			info.Size() > limit || info.Mode().Perm()&0o022 != 0 {
			return fmt.Errorf("missing or invalid SQLite bundle file: %s", spec.path)
		}
		if spec.archive && !ordinaryTLSArchive(p, info) {
			return fmt.Errorf("not a nonempty ordinary static SQLite archive: %s", spec.path)
		}
		if got, err := digestComponentFile(p, info); err != nil || got != want {
			return fmt.Errorf("SQLite bundle file does not match provider metadata: %s", spec.path)
		}
	}
	return nil
}
