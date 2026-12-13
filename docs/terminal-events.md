# Typed terminal input

`std:terminal.open_input()` opens the same single POSIX terminal input reader
as the legacy `open_keys()`, but returns `Result<KeyInput, KeyOpenError>`.
Opening may fail with `NotTerminal`, `Busy`, or `Io`.

Pass its `KeyInput` to `read_event(input, timeout_ms)`. Choose a timeout from
0 to 60,000 milliseconds; zero polls. An event is one of:

- `Byte(int)`, in the range 0–255. UTF-8 data still arrives as bytes.
- `Arrow(ArrowKey)`: `Up`, `Down`, `Right`, or `Left`.
- `Timeout`, `Interrupted`, `End`, or `UnknownSequence`.
- `Failed(KeyReadError)`: `Closed`, `InvalidTimeout`, `Unsupported`, or `Io`.

`close_input(input)` reports whether it restored the reader. A copied handle
identifies the same session and cannot close it twice. It is not a second
reader or an automatically owned resource. Do not mix line-buffered stdin
and terminal events in the same session. Legacy numerical calls remain
available with unchanged status codes.

Use `defer terminal.close_input_on_exit(keys);` to restore terminal mode
when the surrounding scope ends. It captures the current handle by value.
Use the explicit `close_input` call if the result must be checked.
