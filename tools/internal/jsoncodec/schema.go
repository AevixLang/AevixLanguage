// Package jsoncodec consumes the versioned schema from the native frontend.
package jsoncodec

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"
	"time"
	"unicode/utf8"
)

const maxSchema = 256 << 10

type Model struct {
	Version int      `json:"schema"`
	Records []Record `json:"records"`
}

type Record struct {
	Name   string  `json:"name"`
	Line   int     `json:"line"`
	Column int     `json:"byte_column"`
	Fields []Field `json:"fields"`
}

type Field struct {
	Name string `json:"name"`
	Type string `json:"type"`
}

var identifier = regexp.MustCompile(`^[A-Za-z_][A-Za-z0-9_]{0,31}$`)

func scalar(typ string) bool {
	switch typ {
	case "bool", "int", "i64", "string":
		return true
	}
	return false
}

func reserved(name string) bool {
	if strings.HasPrefix(name, "_jc_") {
		return true
	}
	switch name {
	case "JsonCode", "JsonIssue", "DecodeResult", "decode", "encode",
		"pub", "func", "let", "hot", "print", "if", "else", "while", "for", "in", "return", "break", "continue",
		"struct", "enum", "new", "import", "as", "epoch", "ref", "match", "case", "default", "true", "false",
		"int", "float", "bool", "string", "i8", "i16", "i32", "i64", "u8", "u16", "u32", "u64", "f32", "f64",
		"Result", "Option":
		return true
	}
	return false
}

// Only the executable selected by the active toolchain is accepted from the
// caller. The model path is a file operand, never a flag or shell fragment.
func Extract(ctx context.Context, frontend, modelPath, root string) (Model, error) {
	modelPath, err := filepath.Abs(modelPath)
	if err != nil {
		return Model{}, err
	}
	ctx, cancel := context.WithTimeout(ctx, 10*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, frontend, "--json-model-schema", modelPath)
	cmd.WaitDelay = time.Second
	stdout := cappedBuffer{limit: maxSchema}
	stderr := cappedBuffer{limit: 8192}
	cmd.Stdout = &stdout
	cmd.Stderr = &stderr
	err = cmd.Run()
	if ctx.Err() != nil {
		return Model{}, fmt.Errorf("read JSON model: %w", ctx.Err())
	}
	if stdout.overflow || stderr.overflow {
		return Model{}, fmt.Errorf("JSON schema frontend output exceeds its limit")
	}
	if err != nil {
		if detail := strings.TrimSpace(stderr.String()); detail != "" {
			return Model{}, fmt.Errorf("read JSON model: %w: %s", err, detail)
		}
		return Model{}, fmt.Errorf("read JSON model: %w", err)
	}
	if stderr.Len() != 0 {
		return Model{}, fmt.Errorf("unexpected diagnostics on successful JSON schema extraction")
	}
	return Decode(stdout.Bytes(), root)
}

type cappedBuffer struct {
	data     bytes.Buffer
	limit    int
	overflow bool
}

func (b *cappedBuffer) Write(p []byte) (int, error) {
	remaining := b.limit - b.Len()
	if len(p) > remaining {
		// Returning an error closes the child's copy pipe, rather than draining
		// unbounded output. The context is still an upper bound on the subprocess.
		_, _ = b.data.Write(p[:remaining])
		b.overflow = true
		return remaining, fmt.Errorf("frontend output exceeds %d bytes", b.limit)
	}
	return b.data.Write(p)
}

func (b *cappedBuffer) Len() int       { return b.data.Len() }
func (b *cappedBuffer) String() string { return b.data.String() }
func (b *cappedBuffer) Bytes() []byte  { return b.data.Bytes() }

func Decode(wire []byte, root string) (Model, error) {
	if len(wire) == 0 || len(wire) > maxSchema || !utf8.Valid(wire) {
		return Model{}, fmt.Errorf("invalid JSON schema encoding or size")
	}
	if err := uniqueObjectKeys(json.NewDecoder(bytes.NewReader(wire)), 0); err != nil {
		return Model{}, fmt.Errorf("invalid JSON schema: %w", err)
	}
	d := json.NewDecoder(bytes.NewReader(wire))
	d.DisallowUnknownFields()
	var m Model
	if err := d.Decode(&m); err != nil {
		return Model{}, fmt.Errorf("invalid JSON schema: %w", err)
	}
	if _, err := d.Token(); err != io.EOF {
		return Model{}, fmt.Errorf("trailing data after JSON schema")
	}
	if err := m.validate(root); err != nil {
		return Model{}, err
	}
	return m, nil
}

func uniqueObjectKeys(d *json.Decoder, depth int) error {
	if depth > 8 {
		return fmt.Errorf("schema nesting exceeds limit")
	}
	t, err := d.Token()
	if err != nil {
		return err
	}
	switch t {
	case json.Delim('{'):
		keys := map[string]bool{}
		for d.More() {
			t, err = d.Token()
			if err != nil {
				return err
			}
			k, ok := t.(string)
			if !ok {
				return fmt.Errorf("invalid object key")
			}
			normalized := strings.ToLower(k)
			if keys[normalized] {
				return fmt.Errorf("duplicate object key %q", k)
			}
			keys[normalized] = true
			if err := uniqueObjectKeys(d, depth+1); err != nil {
				return err
			}
		}
	case json.Delim('['):
		for d.More() {
			if err := uniqueObjectKeys(d, depth+1); err != nil {
				return err
			}
		}
	default:
		return nil
	}
	_, err = d.Token()
	return err
}

type shape struct {
	depth, width int
	array        bool
}

func (m Model) validate(root string) error {
	if m.Version != 1 || len(m.Records) < 1 || len(m.Records) > 32 {
		return fmt.Errorf("expected JSON model schema 1 with 1–32 records")
	}
	records := make(map[string]Record, len(m.Records))
	for _, r := range m.Records {
		if !identifier.MatchString(r.Name) || reserved(r.Name) || r.Line < 1 || r.Column < 1 {
			return fmt.Errorf("invalid or reserved record name or location: %q", r.Name)
		}
		if _, ok := records[r.Name]; ok {
			return fmt.Errorf("duplicate record %s", r.Name)
		}
		if len(r.Fields) < 1 || len(r.Fields) > 32 {
			return fmt.Errorf("record %s requires 1–32 fields", r.Name)
		}
		seen := map[string]bool{}
		for _, f := range r.Fields {
			if !identifier.MatchString(f.Name) || seen[f.Name] {
				return fmt.Errorf("invalid or duplicate field %s.%s", r.Name, f.Name)
			}
			if !identifier.MatchString(strings.TrimSuffix(f.Type, "[]")) {
				return fmt.Errorf("unsupported field type at %s.%s: %q", r.Name, f.Name, f.Type)
			}
			seen[f.Name] = true
		}
		records[r.Name] = r
	}
	if _, ok := records[root]; !ok {
		return fmt.Errorf("unknown model root: %q", root)
	}
	memo := map[string]shape{}
	active := map[string]bool{}
	var walk func(string) (shape, error)
	walk = func(typ string) (shape, error) {
		if scalar(typ) {
			return shape{width: 1}, nil
		}
		if prior, ok := memo[typ]; ok {
			return prior, nil
		}
		if active[typ] {
			return shape{}, fmt.Errorf("recursive record dependency: %s", typ)
		}
		if base, ok := strings.CutSuffix(typ, "[]"); ok {
			item, err := walk(base)
			if err != nil {
				return shape{}, err
			}
			if item.array {
				return shape{}, fmt.Errorf("lists may not contain further lists")
			}
			if item.depth >= 12 {
				return shape{}, fmt.Errorf("model depth exceeds 12")
			}
			return shape{depth: item.depth + 1, width: 1, array: true}, nil
		}
		record, ok := records[typ]
		if !ok {
			return shape{}, fmt.Errorf("unsupported field type %q", typ)
		}
		active[typ] = true
		defer delete(active, typ)
		result := shape{depth: 1}
		for _, f := range record.Fields {
			item, err := walk(f.Type)
			if err != nil {
				return shape{}, fmt.Errorf("%s.%s: %w", typ, f.Name, err)
			}
			result.depth = max(result.depth, item.depth+1)
			result.width += item.width
			result.array = result.array || item.array
			if result.depth > 12 || result.width > 64 {
				return shape{}, fmt.Errorf("%s.%s: model depth or expanded width limit", typ, f.Name)
			}
		}
		memo[typ] = result
		return result, nil
	}
	for _, r := range m.Records {
		if _, err := walk(r.Name); err != nil {
			return err
		}
	}
	return nil
}
