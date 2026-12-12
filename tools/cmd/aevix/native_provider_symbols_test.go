package main

import (
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"testing"
)

func TestNativeProvidersFromObjectWithoutIR(t *testing.T) {
	if runtime.GOOS != "linux" && runtime.GOOS != "darwin" {
		t.Skip("native object inspection requires ELF or Mach-O")
	}
	cc, err := exec.LookPath("cc")
	if err != nil {
		t.Skip("native C compiler unavailable")
	}
	dir := t.TempDir()
	input := filepath.Join(dir, "test.c")
	output := filepath.Join(dir, "test.o")
	missing := filepath.Join(dir, "not-generated.opt.ll")
	for _, tt := range []struct {
		name, source string
		want         nativeProviderRequirements
	}{
		{"plain", `int __aevix_tls_context_raw(void) { return 1; }
   const char *literal(void) { return "__aevix_unicode_transform_raw"; }`, nativeProviderRequirements{}},
		{"tls", `extern int __aevix_tls_context_raw(void);
   int f(void) { return __aevix_tls_context_raw(); }`, nativeProviderRequirements{tls: true}},
		{"unicode", `extern int __aevix_unicode_transform_raw(void);
   int f(void) { return __aevix_unicode_transform_raw(); }`, nativeProviderRequirements{unicode: true}},
		{"both", `extern int __aevix_tls_context_raw(void), __aevix_unicode_transform_raw(void);
   int f(void) { return __aevix_tls_context_raw() + __aevix_unicode_transform_raw(); }`, nativeProviderRequirements{tls: true, unicode: true}},
	} {
		t.Run(tt.name, func(t *testing.T) {
			if err := os.WriteFile(input, []byte(tt.source), 0600); err != nil {
				t.Fatal(err)
			}
			if out, err := exec.Command(cc, "-O2", "-c", input, "-o", output).CombinedOutput(); err != nil {
				t.Fatalf("compile object: %v: %s", err, out)
			}
			if got, err := inspectNativeProviders(output, missing); err != nil || got != tt.want {
				t.Fatalf("inspect object: got %+v, %v, want %+v", got, err, tt.want)
			}
		})
	}
	if _, err := inspectNativeProviders(input, missing); err == nil {
		t.Fatal("invalid object must be rejected")
	}
}
