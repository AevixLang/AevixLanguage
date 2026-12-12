package main

import (
	"bufio"
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
)

func needsNativeUnicode(path string) (bool, error) {
	file, err := os.Open(path)
	if err != nil {
		return false, err
	}
	defer file.Close()
	reader := bufio.NewReader(file)
	continued := false
	for {
		line, prefix, err := reader.ReadLine()
		if !continued && bytes.HasPrefix(line, []byte("declare ")) &&
			bytes.Contains(line, []byte(" @__aevix_unicode_transform_raw(")) {
			return true, nil
		}
		if errors.Is(err, io.EOF) {
			return false, nil
		}
		if err != nil {
			return false, err
		}
		continued = prefix
	}
}

const unicodeInstalledRelative = "libexec/aevix/unicode/libaevix-unicode.a"
const unicodeArchiveLimit = 4 << 20

func verifyUnicodeArchive(path, expected string) error {
	want, err := hex.DecodeString(expected)
	if err != nil || len(want) != sha256.Size {
		return errors.New("Unicode archive checksum is absent or invalid")
	}
	file, err := os.Open(path)
	if err != nil {
		return err
	}
	defer file.Close()
	hash := sha256.New()
	n, err := io.Copy(hash, io.LimitReader(file, unicodeArchiveLimit+1))
	if err != nil {
		return err
	}
	if n <= 8 || n > unicodeArchiveLimit || !bytes.Equal(hash.Sum(nil), want) {
		return errors.New("Unicode archive SHA-256 mismatch")
	}
	return nil
}

func nativeUnicodeLinkArgs(ir string) ([]string, error) {
	needed, err := needsNativeUnicode(ir)
	if err != nil {
		return nil, fmt.Errorf("inspect the program's Unicode requirement: %w", err)
	}
	if !needed {
		return nil, nil
	}
	path := filepath.Join(filepath.Dir(nativeComponent("runtime.o")), "unicode", "libaevix-unicode.a")
	info, err := os.Lstat(path)
	if err != nil || !info.Mode().IsRegular() || info.Size() <= 8 || info.Size() > unicodeArchiveLimit {
		return nil, fmt.Errorf("this program requires the toolchain's pinned Unicode component (missing or invalid %s)", path)
	}
	if installed() {
		manifest, err := readInstallLayout(rootDir)
		if err != nil {
			return nil, err
		}
		unicode := manifest.Unicode
		if unicode == nil || unicode.Provider != "utf8proc" ||
			unicode.ProviderVersion != "2.11.3" || unicode.UnicodeVersion != "17.0.0" {
			return nil, errors.New("installed toolchain does not declare the pinned Unicode provider")
		}
		if err := verifyUnicodeArchive(path, unicode.Files[unicodeInstalledRelative]); err != nil {
			return nil, fmt.Errorf("verify installed Unicode provider: %w", err)
		}
	}
	return []string{path}, nil
}
