package main

import (
	"bytes"
	"io"
	"path/filepath"
	"strings"
	"testing"
)

func TestParseProjectOutputExpectations(t *testing.T) {
	cfg, err := parseProjectManifest([]byte(`
[test]
files = ["tests/io=case.aev"]
[test.stdout]
"tests/io=case.aev" = "gold/io.txt"
[test.exit]
"tests/io=case.aev" = 7
`))
	expect := cfg.expect[filepath.FromSlash("tests/io=case.aev")]
	if err != nil || expect.stdoutFile != "gold/io.txt" || expect.exitCode == nil || *expect.exitCode != 7 {
		t.Fatalf("bad expectations %+v: %v", cfg.expect, err)
	}
	for _, spec := range []string{
		"[test.stdout]\n\"a.aev\" = \"../outside\"\n",
		"[test.exit]\n\"../a.aev\" = 1\n",
		"[test.exit]\n\"a.aev\" = 256\n",
		"[test.exit]\n\"a.aev\" = 0\n\"./a.aev\" = 1\n",
	} {
		if _, err := parseProjectManifest([]byte(spec)); err == nil {
			t.Fatalf("accepted invalid expectation %q", spec)
		}
	}
}

func TestProjectTestOutputIsBounded(t *testing.T) {
	var sink limitedTestOutput
	payload := strings.Repeat("x", maxTestStdout+2)
	n, err := io.Copy(&sink, bytes.NewBufferString(payload))
	if err != nil || n != int64(len(payload)) || sink.buffer.Len() != maxTestStdout || !sink.overflow {
		t.Fatalf("incorrect bounded capture: wrote %d stored %d overflow %t err %v",
			n, sink.buffer.Len(), sink.overflow, err)
	}
}
