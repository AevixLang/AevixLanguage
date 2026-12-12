# Changes from Aevix 0.16.0 to 0.17.0

**English** · [Русский](CHANGES.ru.md) · [0.17 reference](README.md) ·
[0.16 reference](../0.16.0/README.md)

- Format a file or project with `aevix fmt`. Check with no writes, or
  format an unsaved editor buffer over stdin. The compiler preserves
  string lexemes and comments and refuses invalid source.
- Debug builds point to original Aevix files, including imports. Scalar
  parameters, scalar locals and fields of supported flat records have
  named debug information. macOS ships the symbols next to the executable
  as a dSYM; Linux includes them in the executable.
- Project tests can select a subset, impose a deadline, compare exact
  stdout and exit status, and produce a JSON report. A workspace lists
  multiple separate projects and can sync existing locks or build and
  test each member. Local dependency paths remain explicit.
- Typed stream and terminal handles coexist with the numeric or
  legacy APIs. A flat numeric/bool record can be captured by value in
  a deferred call, allowing typed handles to be closed at scope exit.
- `std:process` captures stdout/stderr separately, launches an explicit
  executable pathname without a shell, and enforces a deadline and a
  size cap for each stream.
- Generic calls infer compatible exact argument types. `Result` may
  carry an `Option` on success; type-argument inference and nesting use
  the same epoch and nominal checks as explicit code.

No new dependency is required to format source. The VS Code debugger
uses a locally installed LLDB DAP, not a component of the Aevix bundle.
