# std:log

Use this synchronous logger for line-oriented diagnostics, not for application
output. `log_policy(Level.Info)` includes Info, Warn and Error, but suppresses
Trace and Debug. `log_disabled()` suppresses every level. Pass the configured
policy explicitly from your application's entry point; no globals,
environment variables, runtime configuration files or background tasks are
used. Expensive message arguments are evaluated before the call; check
`log_accepts` first to skip their construction.

```aevix
import "std:log" as lg;
let policy = lg.log_policy(lg.Level.Info);
lg.log_stderr(policy, lg.Level.Info, "worker", "ready");
```

`log_format_line(level, source, message)` returns a record without the final LF
and performs no I/O. Both fields share a 4,096-byte input budget. Excess returns
`TooLong`: nothing is truncated or written. The shape is
`INFO source="worker" msg="ready"`, with a fixed uppercase level token.
Fields preserve bytes: quotes and backslashes are escaped; LF, CR and tab use
the familiar backslash escapes; every other control or non-ASCII byte is
encoded as uppercase `\xHH`. Thus arbitrary UTF-8 or binary input cannot add
a line, switch terminal modes or inject another field. The output is printable
ASCII even for Unicode input. This is not JSON and does not redact secrets.

`log_stderr` returns `Filtered`, `Written`, or `Failed(LogError)`. Filtering
runs before allocation or validation; stdout is untouched. `Written` means
the formatted line and trailing LF were written and flushed via
`stderr_line`. A reported write/flush failure is `StderrWrite`; output may be
partially visible and is not retried. The process's OS-level signal behavior,
such as SIGPIPE on a closed pipe, is unchanged. No atomicity or ordering is
promised for concurrent writers sharing stderr.
