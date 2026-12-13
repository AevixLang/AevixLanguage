package jsoncodec

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
)

func rec(name string, fields ...Field) Record {
	return Record{Name: name, Line: 1, Column: 5, Fields: fields}
}
func wire(t *testing.T, records ...Record) []byte {
	t.Helper()
	b, err := json.Marshal(Model{Version: 1, Records: records})
	if err != nil {
		t.Fatal(err)
	}
	return b
}

func TestDecodeModel(t *testing.T) {
	b := wire(t, rec("Line", Field{"delta", "i64"}, Field{"label", "string"}), rec("Batch", Field{"lines", "Line[]"}, Field{"valid", "bool"}))
	m, err := Decode(b, "Batch")
	if err != nil {
		t.Fatal(err)
	}
	if got := m.Records[0].Fields[1]; got != (Field{"label", "string"}) {
		t.Fatalf("field order or types changed: %+v", m)
	}
	text := string(b)
	cases := []struct{ name, wire, root, want string }{
		{"version", strings.Replace(text, `"schema":1`, `"schema":2`, 1), "Batch", "schema 1"},
		{"unknown", strings.Replace(text, `"schema":1`, `"schema":1,"extra":false`, 1), "Batch", "unknown field"},
		{"duplicate", strings.Replace(text, `"schema":1`, `"schema":1,"SCHEMA":1`, 1), "Batch", "duplicate object key"},
		{"trailing", text + "null", "Batch", "trailing data"},
		{"root", text, "Unknown", "unknown model root"},
		{"long", strings.Repeat(" ", maxSchema+1), "Batch", "encoding or size"},
		{"invalid utf8", text + "\xff", "Batch", "encoding or size"},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			_, err := Decode([]byte(c.wire), c.root)
			if err == nil || !strings.Contains(err.Error(), c.want) {
				t.Fatalf("expected %q, got %v", c.want, err)
			}
		})
	}
}

func TestModelGraph(t *testing.T) {
	cases := []struct {
		name    string
		records []Record
		want    string
	}{
		{"unknown", []Record{rec("Box", Field{"value", "Remote"})}, "Box.value: unsupported field"},
		{"duplicate record", []Record{rec("Box", Field{"value", "i64"}), rec("Box", Field{"other", "bool"})}, "duplicate record"},
		{"duplicate field", []Record{rec("Box", Field{"value", "i64"}, Field{"value", "bool"})}, "duplicate field Box.value"},
		{"qualified", []Record{rec("Box", Field{"value", "remote.Type"})}, "unsupported field type at Box.value"},
		{"multi-dimensional", []Record{rec("Box", Field{"value", "i64[][]"})}, "unsupported field type at Box.value"},
		{"reserved", []Record{rec("_jc_name", Field{"value", "i64"}), rec("Box", Field{"value", "i64"})}, "reserved record"},
		{"recursive", []Record{rec("Box", Field{"value", "Child"}), rec("Child", Field{"parent", "Box[]"})}, "Box.value: Child.parent: recursive"},
		{"nested list", []Record{rec("Box", Field{"value", "Child[]"}), rec("Child", Field{"inner", "i64[]"})}, "Box.value: lists may not"},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			_, err := Decode(wire(t, c.records...), "Box")
			if err == nil || !strings.Contains(err.Error(), c.want) {
				t.Fatalf("expected %q, got %v", c.want, err)
			}
		})
	}
	fields := make([]Field, 32)
	for i := range fields {
		fields[i] = Field{fmt.Sprintf("f%d", i), "i64"}
	}
	leaf := rec("Wide", fields...)
	if _, err := Decode(wire(t, rec("Box", Field{"a", "Wide"}, Field{"b", "Wide"}), leaf), "Box"); err != nil {
		t.Fatal(err)
	}
	if _, err := Decode(wire(t, rec("Box", Field{"a", "Wide"}, Field{"b", "Wide"}, Field{"c", "bool"}), leaf), "Box"); err == nil || !strings.Contains(err.Error(), "expanded width") {
		t.Fatal(err)
	}
	var chain []Record
	for i := 0; i < 13; i++ {
		name := fmt.Sprintf("R%d", i)
		typ := fmt.Sprintf("R%d", i+1)
		if i == 12 {
			typ = "bool"
		}
		chain = append(chain, rec(name, Field{"next", typ}))
	}
	if _, err := Decode(wire(t, chain...), "R0"); err == nil || !strings.Contains(err.Error(), "depth") {
		t.Fatal(err)
	}
}

func TestOutputLimit(t *testing.T) {
	out := cappedBuffer{limit: 5}
	n, err := io.Copy(&out, strings.NewReader("0123456789"))
	if n != 5 || err == nil || !out.overflow || out.String() != "01234" {
		t.Fatalf("n=%d, err=%v, data=%q", n, err, out.String())
	}
}

func TestExtract(t *testing.T) {
	if runtime.GOOS == "windows" {
		t.Skip("uses POSIX shell stub")
	}
	dir := t.TempDir()
	stub := filepath.Join(dir, "frontend")
	data := wire(t, rec("Box", Field{"count", "i64"}))
	script := "#!/bin/sh\n[ \"$1\" = --json-model-schema ] || exit 4\ncase \"$2\" in /*) ;; *) exit 5;; esac\ncat <<'EOF'\n" + string(data) + "\nEOF\n"
	if err := os.WriteFile(stub, []byte(script), 0700); err != nil {
		t.Fatal(err)
	}
	if _, err := Extract(context.Background(), stub, "--a file.aev", "Box"); err != nil {
		t.Fatal(err)
	}
	c, cancel := context.WithCancel(context.Background())
	cancel()
	if _, err := Extract(c, stub, "--a file.aev", "Box"); err == nil || !strings.Contains(err.Error(), "canceled") {
		t.Fatal(err)
	}
	if err := os.WriteFile(stub, []byte("#!/bin/sh\nprintf 'bad model' >&2\nexit 1\n"), 0700); err != nil {
		t.Fatal(err)
	}
	if _, err := Extract(context.Background(), stub, "a.aev", "Box"); err == nil || !strings.Contains(err.Error(), "bad model") {
		t.Fatal(err)
	}
}

func TestRealFrontend(t *testing.T) {
	frontend := os.Getenv("AEVIX_TEST_SCHEMA_FRONTEND")
	if frontend == "" {
		t.Skip("schema frontend not supplied")
	}
	input := filepath.Join(t.TempDir(), "-warehouse.aev")
	if err := os.WriteFile(input, []byte("pub struct Change { request_id: string, name: string, delta: i64 }\n"), 0600); err != nil {
		t.Fatal(err)
	}
	m, err := Extract(context.Background(), frontend, input, "Change")
	if err != nil || len(m.Records) != 1 || m.Records[0].Fields[2] != (Field{"delta", "i64"}) {
		t.Fatalf("model=%+v error=%v", m, err)
	}
}
