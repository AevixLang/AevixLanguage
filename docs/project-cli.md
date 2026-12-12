# Create and build a project

```sh
aevix new sample_app
cd sample_app
aevix check
aevix test
aevix run
aevix build
```

The scaffold creates a manifest, source, smoke test, and README. Project names
start with an ASCII letter and use letters, numbers, and underscores. The
command does not overwrite an existing path. Run the manifest commands from
the root or any subdirectory under it. Single-file commands still accept
an explicit source file.

A manifest build puts its durable executable in `.aevix/release/program`
(`program.exe` on Windows, where the toolchain is available). To choose a path,
pass `-o path/to/program`; an explicit output path is relative to the calling
directory. An incomplete build does not replace a previously built executable.

`aevix build --mode debug` uses the unoptimized LLVM pipeline and writes to
`.aevix/debug/program`. On macOS and Linux, it includes source line tables for
`.aev` files, including imported modules. On macOS, keep the generated
`program.dSYM` beside the executable; on Linux, line tables are embedded.
For example, open the executable with LLDB and use
`breakpoint set --file helper.aev --line 2` to resolve a source breakpoint.
Debug info includes named by-value scalar parameters and supported local
scalar variables. Aggregate values and references do not yet have source types.
`--mode release` is the default and does not add Aevix source line tables. Debug mode cannot be combined with SOS, PGO
or a single-stage build. Use `aevix run -- <args...>` for literal application
arguments, and see [JSON diagnostics](cli-json-diagnostics.md) for tooling.

## Select project tests and limit their runtime

```sh
aevix test --filter 'tests/io_*.aev' --timeout 5s
```

The filter matches the normalized test path relative to the project root.
Quote globs to prevent shell expansion; `*` does not cross a slash. No matches
is an error. Selected tests still run in manifest order. The timeout applies
to each test executable, not to the compiler, and does not stop the next
test from running. Omit it or use `0` for no time limit.

## Format source

```sh
aevix fmt
aevix fmt src/main.aev
aevix fmt --check
```

With no file, formatting walks the current project, excluding hidden paths,
nested projects, and `deps`, `vendor`, `build`, `dist`, and `generated`
directories. Symlinks and files marked with a first-line
`// Code generated … DO NOT EDIT.` comment are not formatted automatically.
A named regular file can be formatted explicitly even outside a project.
The formatter prints changed paths (or paths that would change in check
mode). Check mode makes no writes and exits nonzero if formatting is needed.

This pass normalizes whitespace and indentation without reflowing lines or
rewriting source tokens. Comments and the exact spelling of strings remain
unchanged. All selected files are checked before rewriting; syntax errors
leave them untouched.

To assert output and exit status, add either optional table to your manifest:

```toml
[test]
files = ["tests/read_bad_save.aev"]

[test.stdout]
"tests/read_bad_save.aev" = "tests/expected/read_bad_save.txt"

[test.exit]
"tests/read_bad_save.aev" = 2
```

The stdout fixture is a regular file inside the project. Its bytes, including
the final newline, must match exactly. Output is checked rather than printed
when this expectation is set. Stderr is unchanged. The capture limit is
4 MiB per test; an oversized response fails. If an exit status is not listed,
the test must exit normally with zero as before. A signal, timeout, or compiler
failure does not satisfy an expected exit status.

Use `aevix test --format json` for CI and tooling. After the manifest and
selection have been validated, stdout contains one schema-1 JSON report
with pass/fail totals and results in manifest order. A failed result includes
the build or run stage and a diagnostic. Compiler logs, uncaptured program
output, and the human-readable summary go to stderr. The CLI exit status
still indicates failure.
