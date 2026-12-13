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
Debug info includes named by-value scalar parameters and local scalar
variables in supported scopes. It also exposes fields of flat records
with numeric or boolean members. Nested aggregates and references do not
yet have source types.
`--mode release` is the default and does not add Aevix source line tables. Debug mode cannot be combined with SOS, PGO
or a single-stage build. Use `aevix run -- <args...>` for literal application
arguments, and see [JSON diagnostics](cli-json-diagnostics.md) for tooling.

## Fetch existing locked dependencies before building (Aevix 0.18.0)

From a project directory, use `aevix build --fetch` to install dependencies
from the existing `aevix.lock` with the package manager bundled with the
selected toolchain. Remote sources need verified checksums. Missing or stale
lock data, missing required checksums or a failed fetch stop the build.
This does not resolve new versions, edit the manifest/lock, or run install
scripts. An ordinary `aevix build` still never fetches. The option is not
available with an explicit source path or `--stage`.

## Select project tests and limit their runtime

```sh
aevix test --filter 'tests/io_*.aev' --timeout 5s
```

The filter matches the normalized test path relative to the project root.
Quote globs to prevent shell expansion; `*` does not cross a slash. No matches
is an error. Selected tests still run in manifest order. The timeout applies
to each test executable, not to the compiler, and does not stop the next
test from running. Omit it or use `0` for no time limit.

Add `--isolate` to run each selected test executable in a fresh, empty
temporary working directory. Relative runtime files from one test do not
appear in the next. The runner removes its test directory after success,
failure, or a `--timeout` deadline. Source files, imports, and expected
stdout fixtures still resolve against the project. Without the flag the
executable runs in the project directory as before.

This changes only the working directory. It does not sandbox filesystem,
network, environment, or child-process access. Use it for trusted tests
that should not share relative runtime files.
[Русская документация](ru/project-test-isolation.ru.md).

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
when this expectation is set. On a mismatch, stderr shows the first differing
line and byte column (both starting at 1), short surrounding context, and
`- want` / `+ got` excerpts. The first quoted byte is the one that differs;
escape sequences make control and binary bytes visible, and `<EOF>` denotes
the end of output. Program stderr is still passed through. The capture limit is
4 MiB per test; an oversized response fails. If an exit status is not listed,
the test must exit normally with zero as before. A signal, timeout, or compiler
failure does not satisfy an expected exit status.

Use `aevix test --format json` for CI and tooling. After the manifest and
selection have been validated, stdout contains one schema-1 JSON report
with pass/fail totals and results in manifest order. A failed result includes
the build or run stage and a diagnostic. Compiler logs, uncaptured program
output, and the human-readable summary go to stderr. The CLI exit status
still indicates failure.

## Work in a repository with more than one project

Add an `aevix.workspace.toml` at the repository root:

```toml
[workspace]
members = ["packages/shared", "apps/demo"]
```

Each member has its own `aevix.toml` and keeps its own lockfile and output.
Commands may run from the root or a member:

```sh
aevix workspace list
aevix workspace check
aevix workspace build
aevix workspace test --member apps/demo
aevix workspace sync --locked --offline
```

List, check, build and test use the explicit member order. Use `--member` for
one project. Check runs the normal project semantic check for each entry,
reports all failed members, and does not link or install anything. Build and
test also do not install dependencies. Sync uses the ordinary
package manager, requires `--locked`, and does not change lockfiles.
A workspace run uses one toolchain; a member pinned to a different version
is reported before any member is built, tested, or installed.

To use a sibling package in development, add it from the dependent member
with `aevix pkg add shared --path ../path/to/shared`. The workspace will
not replace a locked Git or catalog package with an identically named
member. Local paths are explicit; commit the relevant sources and lockfiles
together, or pin an immutable published package for a separate checkout.

Editor integrations may use `aevix fmt --stdin` to send the current buffer
on stdin and receive only the formatted source on stdout. This mode does not
read or write a source file, and it cannot be combined with a path or
`--check`. A malformed buffer returns a diagnostic on stderr and no output.
