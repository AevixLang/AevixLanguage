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

func TestProjectTestStdoutMismatch(t *testing.T) {
	tests := []struct {
		name, expected, actual, message, excerpt string
	}{
		{
			"text", "first\nvalue: green\n", "first\nvalue: blue\n",
			`stdout differs at byte 14 (got 18 bytes; "gold.bin" has 19 bytes)`,
			"  line 2, byte column 8 (first difference)\n  context: \"value: \"\n  - want: \"g\" \"reen\\n\"\n  + got:  \"b\" \"lue\\n\"\n",
		},
		{
			"missing newline", "hello\n", "hello",
			`stdout differs at byte 6 (got 5 bytes; "gold.bin" has 6 bytes)`,
			"  line 1, byte column 6 (first difference)\n  context: \"hello\"\n  - want: \"\\n\"\n  + got:  <EOF>\n",
		},
		{
			"extra line after EOF", "hello\n", "hello\n!",
			`stdout differs at byte 7 (got 7 bytes; "gold.bin" has 6 bytes)`,
			"  line 2, byte column 1 (first difference)\n  - want: <EOF>\n  + got:  \"!\"\n",
		},
		{
			"binary", "кот: \x00\xff", "кот: \x1b\xfe",
			`stdout differs at byte 9 (got 10 bytes; "gold.bin" has 10 bytes)`,
			"  line 1, byte column 9 (first difference)\n  context: \"кот: \"\n  - want: \"\\x00\" \"\\xff\"\n  + got:  \"\\x1b\" \"\\xfe\"\n",
		},
	}
	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			err := compareProjectTestStdout("gold.bin", []byte(tc.expected), []byte(tc.actual))
			mismatch, ok := err.(*projectTestStdoutMismatch)
			if !ok || mismatch.Error() != tc.message || mismatch.excerpt != tc.excerpt {
				t.Fatalf("unexpected mismatch: %#v", err)
			}
		})
	}
	if err := compareProjectTestStdout("gold.bin", []byte{0, 0xff}, []byte{0, 0xff}); err != nil {
		t.Fatalf("byte-identical binary output failed: %v", err)
	}
}

func TestProjectTestStdoutMismatchExcerptIsBounded(t *testing.T) {
	prefix := bytes.Repeat([]byte{0xff}, maxTestStdout-1024)
	expected := append(bytes.Clone(prefix), bytes.Repeat([]byte{0x00}, 1024)...)
	actual := append(bytes.Clone(prefix), bytes.Repeat([]byte{0x1b}, 1024)...)
	err := compareProjectTestStdout("gold.bin", expected, actual)
	mismatch, ok := err.(*projectTestStdoutMismatch)
	if !ok {
		t.Fatalf("unexpected mismatch: %#v", err)
	}
	if mismatch.offset != len(prefix) || len(mismatch.excerpt) > 640 ||
		strings.Count(mismatch.excerpt, "...") != 3 || strings.ContainsRune(mismatch.excerpt, 0x1b) {
		t.Fatalf("excerpt must be short, marked as clipped and terminal-safe: %q", mismatch.excerpt)
	}
}
