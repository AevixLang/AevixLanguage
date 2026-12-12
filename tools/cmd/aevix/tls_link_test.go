package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestNeedsNativeTLSReadsOnlyDeclarations(t *testing.T) {
	tests := []struct {
		name   string
		source string
		want   bool
	}{
		{"ordinary", "define i32 @main() { ret i32 42 }\n", false},
		{"text", "@text = constant [80 x i8] c\"declare i32 @__aevix_tls_accept_raw\"\n", false},
		{"tls", "declare i32 @__aevix_tls_accept_raw(i32, i32, i32)\n", true},
		{"long prior line", strings.Repeat("x", 9000) + "\ndeclare void @__aevix_tls_receive_raw(i32)\n", true},
		{"continued constant", strings.Repeat("x", 4096) + "declare i32 @__aevix_tls_accept_raw\n", false},
	}
	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			path := filepath.Join(t.TempDir(), "program.ll")
			if err := os.WriteFile(path, []byte(test.source), 0600); err != nil {
				t.Fatal(err)
			}
			got, err := needsNativeTLS(path)
			if err != nil || got != test.want {
				t.Fatalf("got %t, %v; want %t", got, err, test.want)
			}
		})
	}
}
