package main

import (
	"bufio"
	"bytes"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"runtime"
)

// The backend's raw TLS ABI has reserved linker names. Looking only at
// declarations in optimized IR avoids treating an ordinary string as a need
// for TLS and skips provider files entirely for unrelated executables.
func needsNativeTLS(path string) (bool, error) {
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
			bytes.Contains(line, []byte("@__aevix_tls_")) {
			return true, nil
		}
		if err == io.EOF {
			return false, nil
		}
		if err != nil {
			return false, err
		}
		continued = prefix
	}
}

func nativeTLSLinkArgs(ir string) ([]string, error) {
	needed, err := needsNativeTLS(ir)
	if err != nil {
		return nil, fmt.Errorf("inspect the program's TLS requirement: %w", err)
	}
	if !needed {
		return nil, nil
	}
	dir := filepath.Join(filepath.Dir(nativeComponent("runtime.o")), "tls")
	names := []string{"libaevix-tls.a", "libssl.a", "libcrypto.a"}
	args := make([]string, 0, len(names)+4)
	for _, name := range names {
		path := filepath.Join(dir, name)
		info, err := os.Lstat(path)
		if err != nil || !info.Mode().IsRegular() || info.Size() == 0 {
			return nil, fmt.Errorf("this program requires the verified OpenSSL 3 TLS component (missing %s)", path)
		}
		args = append(args, path)
	}
	switch runtime.GOOS {
	case "linux":
		// Prevent a separately loaded system libcurl from binding to the
		// OpenSSL bundled in this executable.
		args = append(args, "-Wl,--exclude-libs,libaevix-tls.a:libssl.a:libcrypto.a")
	case "darwin":
		args = append(args, "-Wl,-exported_symbol,_main", "-framework", "Security",
			"-framework", "CoreFoundation")
	}
	return args, nil
}
