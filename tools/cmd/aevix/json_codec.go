package main

import (
	"context"
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"

	"aevix/tools/internal/jsoncodec"
)

const jsonCodecUsage = "Usage: aevix json-codec --root RECORD [-o NEW_CODEC.aev] MODEL.aev"

func executeJSONCodec(args []string, out io.Writer) error {
	flags := flag.NewFlagSet("json-codec", flag.ContinueOnError)
	flags.SetOutput(io.Discard)
	root := flags.String("root", "", "root model record")
	path := flags.String("o", "", "new output file; defaults to stdout")
	if err := flags.Parse(args); err != nil {
		return err
	}
	if *root == "" || flags.NArg() != 1 {
		return fmt.Errorf("provide one model file and a root record")
	}
	model, err := jsoncodec.Extract(context.Background(), nativeComponent("aevix-frontend"), flags.Arg(0), *root)
	if err != nil {
		return err
	}
	data, err := jsoncodec.Generate(model, *root)
	if err != nil {
		return err
	}
	if *path == "" || *path == "-" {
		_, err = io.WriteString(out, data)
		return err
	}
	if filepath.Ext(*path) != ".aev" {
		return fmt.Errorf("codec output must end in .aev")
	}
	return publishNewCodec(*path, data)
}

// A completed temporary file is linked into place exclusively, so an input
// model, existing codec, or symbolic link can never be overwritten.
func publishNewCodec(path, data string) error {
	tmp, err := os.CreateTemp(filepath.Dir(path), ".aevix-json-codec-")
	if err != nil {
		return err
	}
	defer os.Remove(tmp.Name())
	defer tmp.Close()
	if _, err := io.WriteString(tmp, data); err != nil {
		return err
	}
	if err := tmp.Close(); err != nil {
		return err
	}
	if err := os.Link(tmp.Name(), path); err != nil {
		if os.IsExist(err) {
			return fmt.Errorf("codec output already exists: %s", path)
		}
		return fmt.Errorf("publish codec output: %w", err)
	}
	return nil
}
