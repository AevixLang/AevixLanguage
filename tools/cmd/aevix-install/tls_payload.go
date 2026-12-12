package main

import (
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
)

const tlsArchiveLimit = 128 << 20
const tlsNoticeLimit = 1 << 20

var openssl3Version = regexp.MustCompile(`^3\.[0-9]+\.[0-9]+$`)
var tlsFiles = []struct {
	path    string
	archive bool
}{
	{"libexec/aevix/tls/libaevix-tls.a", true},
	{"libexec/aevix/tls/libssl.a", true},
	{"libexec/aevix/tls/libcrypto.a", true},
	{"share/aevix/licenses/OpenSSL.txt", false},
}

type tlsPayload struct {
	OpenSSLVersion string            `json:"openssl_version"`
	SourceSHA256   string            `json:"source_sha256"`
	Files          map[string]string `json:"files"`
}

func validateTLSPayload(root string, payload *tlsPayload) error {
	root = filepath.Clean(root)
	if payload == nil {
		// Older releases have no TLS directory or capability record.
		if _, err := os.Lstat(filepath.Join(root, "libexec", "aevix", "tls")); !os.IsNotExist(err) {
			return errors.New("bundle contains TLS archives without provider metadata")
		}
		return nil
	}
	if !openssl3Version.MatchString(payload.OpenSSLVersion) ||
		!componentDigestPattern.MatchString(payload.SourceSHA256) || len(payload.Files) != len(tlsFiles) {
		return errors.New("invalid OpenSSL provider metadata")
	}
	for _, spec := range tlsFiles {
		want := payload.Files[spec.path]
		if !componentDigestPattern.MatchString(want) {
			return fmt.Errorf("missing or invalid TLS fingerprint: %s", spec.path)
		}
		p := filepath.Join(root, filepath.FromSlash(spec.path))
		for parent := filepath.Dir(p); parent != root; parent = filepath.Dir(parent) {
			info, err := os.Lstat(parent)
			if err != nil || !info.IsDir() {
				return fmt.Errorf("untrusted TLS bundle directory: %s", parent)
			}
		}
		info, err := os.Lstat(p)
		limit := int64(tlsNoticeLimit)
		if spec.archive {
			limit = tlsArchiveLimit
		}
		if err != nil || !info.Mode().IsRegular() || info.Size() <= 0 ||
			info.Size() > limit || info.Mode().Perm()&0o022 != 0 {
			return fmt.Errorf("missing or invalid TLS bundle file: %s", spec.path)
		}
		if spec.archive && !ordinaryTLSArchive(p, info) {
			return fmt.Errorf("not a nonempty ordinary static TLS archive: %s", spec.path)
		}
		if got, err := digestComponentFile(p, info); err != nil || got != want {
			return fmt.Errorf("TLS bundle file does not match provider metadata: %s", spec.path)
		}
	}
	return nil
}

func ordinaryTLSArchive(path string, expected os.FileInfo) bool {
	f, err := os.Open(path)
	if err != nil {
		return false
	}
	defer f.Close()
	info, err := f.Stat()
	if err != nil || !os.SameFile(expected, info) || info.Size() <= 8 {
		return false
	}
	var magic [8]byte
	_, err = io.ReadFull(f, magic[:])
	return err == nil && string(magic[:]) == "!<arch>\n"
}
