package main

import (
	"debug/elf"
	"debug/macho"
	"fmt"
	"runtime"
	"strings"
)

type nativeProviderRequirements struct {
	tls, unicode, sqlite bool
}

func (p *nativeProviderRequirements) reference(symbol string) {
	p.tls = p.tls || strings.HasPrefix(symbol, "__aevix_tls_")
	p.unicode = p.unicode || symbol == "__aevix_unicode_transform_raw"
	p.sqlite = p.sqlite || symbol == "__aevix_sqlite_call_raw"
}

// Inspect the actual undefined ABI references selected by code generation.
// Cached objects do not have a companion optimized IR file.
func inspectNativeProviders(object, optimizedIR string) (p nativeProviderRequirements, err error) {
	switch runtime.GOOS {
	case "linux":
		f, err := elf.Open(object)
		if err != nil {
			return p, err
		}
		defer f.Close()
		symbols, err := f.Symbols()
		if err != nil {
			return p, err
		}
		for _, symbol := range symbols {
			binding := elf.ST_BIND(symbol.Info)
			if symbol.Section == elf.SHN_UNDEF && (binding == elf.STB_GLOBAL || binding == elf.STB_WEAK) {
				p.reference(symbol.Name)
			}
		}
	case "darwin":
		f, err := macho.Open(object)
		if err != nil {
			return p, err
		}
		defer f.Close()
		if f.Symtab == nil {
			return p, fmt.Errorf("object has no Mach-O symbol table")
		}
		for _, symbol := range f.Symtab.Syms {
			// N_STAB|N_TYPE|N_EXT: an external undefined symbol, not a local
			// definition or a debugging record. Mach-O decorates C ABI names.
			if symbol.Type&0xef == 1 {
				if name, ok := strings.CutPrefix(symbol.Name, "_"); ok {
					p.reference(name)
				}
			}
		}
	default:
		p.tls, err = needsNativeTLS(optimizedIR)
		if err == nil {
			p.unicode, err = needsNativeUnicode(optimizedIR)
		}
		return p, err
	}
	return p, nil
}
