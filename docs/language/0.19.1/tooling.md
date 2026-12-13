# Formatting, debugging and working with projects

**English** · [Русский](tooling.ru.md) · [Reference](README.md)

## Format

Run `aevix fmt` in a project, pass one `.aev` path to limit its scope, or use
`--check` to print paths needing a change without touching them. Project
mode excludes hidden paths, other projects, vendored code and generated
sources, and validates all selected files before rewriting. The printer
uses the parser's roles to distinguish `left < right` from `first<int>()`.
String and comment bytes are carried through unchanged. It leaves the
existing arrangement of lines in place. `aevix fmt --stdin` is a no-write
pipe for integrations.

## Debug

Run `aevix build --mode debug` and open `.aevix/debug/program` in your
debugger. Set a breakpoint by the actual source file and line, including
an imported file. Scalar by-value parameters and supported local variables can be inspected.
Debug types cover nested value-only numeric/bool records. That is not support
for arbitrary reference, tagged union or slice inspection. Keep the executable and its matching dSYM together on macOS;
Linux stores Aevix debug info inside the executable. Release mode stays
optimized and does not add Aevix debug info.

**Aevix: Debug Project** in VS Code needs a local LLDB DAP 21 or newer.
It builds the project with its selected compiler, never silently replaces
a project pin, and starts the generated binary. The Debug Console is the
default; use normal **Run** for terminal-first applications. An optional
integrated-terminal debugging mode depends on the local adapter.

## Workspaces and testing

A workspace is an `aevix.workspace.toml` with `[workspace]` and an ordered
`members` list of project subdirectories. Each has its own manifest and
lockfile. One workspace invocation uses one exact toolchain. Build and
test never install dependencies as a side effect. Run
`aevix workspace sync --locked --offline` to verify and restore members via
existing locally available pins. Select a single member with `--member`.

The test runner accepts `--filter 'tests/io_*.aev'`, `--timeout 1s` and
`--format json`. A timeout applies to the program, not compilation. In
`[test.stdout]` a quoted source path maps to a project-local byte fixture;
in `[test.exit]` it maps to an expected exit status. Failure includes the
file and build or run stage. Test output is not mixed into JSON stdout.

See the [complete CLI guide](../../project-cli.md),
[interactive Dungeon](../../../examples/aevix-dungeon/README.md), and
[Jobcheck workspace](../../../examples/jobcheck/README.md).

The compatible VS Code extension is distributed separately from the compiler.

## Fetch existing locked dependencies before building (since Aevix 0.18.0)

From a project directory, use `aevix build --fetch` to install dependencies
from the existing `aevix.lock` with the package manager bundled with the
selected toolchain. Remote sources need verified checksums. Missing or stale
lock data, missing required checksums or a failed fetch stop the build.
This does not resolve new versions, edit the manifest/lock, or run install
scripts. An ordinary `aevix build` still never fetches. The option is not
available with an explicit source path or `--stage`.

## Additional development commands

- `aevix workspace check` checks the listed project entries; it does not build or fetch.
- `aevix test --isolate` gives each test program a private temporary working directory.
  Build and import resolution are still project-local. This is not an OS sandbox.
- Text test output shows a bounded difference around the first mismatching stdout byte.
  JSON results keep schema 1.
- [Generate typed JSON codecs](../../json-codec.md) and see [SOS decisions](../../SOS-report.md).
