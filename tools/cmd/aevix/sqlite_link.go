package main

import (
	"fmt"
	"os"
	"path/filepath"
	"runtime"
)

func nativeSQLiteLinkArgs(needed bool) ([]string, error) {
	if !needed {
		return nil, nil
	}
	if runtime.GOOS != "darwin" && runtime.GOOS != "linux" {
		return nil, fmt.Errorf("this target does not support the optional SQLite component")
	}
	dir := filepath.Join(filepath.Dir(nativeComponent("runtime.o")), "sqlite")
	names := []string{"libaevix-sqlite.a", "libsqlite3.a"}
	args := make([]string, 0, len(names)+1)
	for _, name := range names {
		path := filepath.Join(dir, name)
		info, err := os.Lstat(path)
		if err != nil || !info.Mode().IsRegular() || info.Size() == 0 {
			return nil, fmt.Errorf("this program requires the optional SQLite component (missing %s)", path)
		}
		args = append(args, path)
	}
	if runtime.GOOS == "linux" {
		args = append(args, "-Wl,--exclude-libs,libaevix-sqlite.a:libsqlite3.a")
	}
	return args, nil
}
