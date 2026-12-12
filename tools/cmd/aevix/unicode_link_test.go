package main

import (
	"crypto/sha256"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestNeedsNativeUnicodeReadsOnlyExactDeclarations(t *testing.T) {
	tests := []struct {
		source string
		want   bool
	}{
		{"define i32 @main() { ret i32 42 }\n", false},
		{"@text = constant [80 x i8] c\"declare void @__aevix_unicode_transform_raw(\"\n", false},
		{"declare void @__aevix_unicode_transform_raw_count(ptr)\n", false},
		{"declare void @__aevix_unicode_transform_raw(ptr, i32, i32, ptr, ptr)\n", true},
		{strings.Repeat("x", 9000) + "\ndeclare void @__aevix_unicode_transform_raw(ptr)\n", true},
		{strings.Repeat("x", 4096) + "declare void @__aevix_unicode_transform_raw(ptr)\n", false},
	}
	for i, test := range tests {
		p := filepath.Join(t.TempDir(), "program.ll")
		if err := os.WriteFile(p, []byte(test.source), 0600); err != nil {
			t.Fatal(err)
		}
		got, err := needsNativeUnicode(p)
		if err != nil || got != test.want {
			t.Fatalf("case %d: got %t, %v; want %t", i, got, err, test.want)
		}
	}
}

func TestVerifyUnicodeArchiveRejectsMissingChecksumsAndTampering(t *testing.T) {
	p := filepath.Join(t.TempDir(), "unicode.a")
	before := []byte("!<arch>\nexample")
	if err := os.WriteFile(p, before, 0600); err != nil {
		t.Fatal(err)
	}
	good := fmt.Sprintf("%x", sha256.Sum256(before))
	if err := verifyUnicodeArchive(p, good); err != nil {
		t.Fatal(err)
	}
	if err := verifyUnicodeArchive(p, ""); err == nil {
		t.Fatal("expected missing checksum to fail")
	}
	if err := os.WriteFile(p, []byte("!<arch>\ntamperd"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := verifyUnicodeArchive(p, good); err == nil {
		t.Fatal("expected changed archive to fail")
	}
}
