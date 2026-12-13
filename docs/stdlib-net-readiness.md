# Wait for bounded TCP readiness

**English** · [Русский](ru/stdlib-net-readiness.ru.md)

`net.wait_ready(watches, events, timeout_ms)` checks one batch of 1–64
distinct sockets already belonging to the caller. Supply a `net.Watch[]`
from `watch_listener` (accept readiness) or `watch_connection` (want read,
write, or both), and a caller-allocated `net.Ready[]` of the same length.
The result is the number of entries with any readiness flag. A timeout is
a successful count of zero; the corresponding entries are all cleared.
Errors leave the output array unchanged.

The deadline is 0–600,000 ms on macOS and Linux. A zero timeout probes once
without waiting; timed waits use a fixed monotonic deadline across signal
interruptions. Results preserve input order and expose `readable`,
`writable`, `hangup` and `failed` separately. More than one flag may be
true. A hangup is an OS hint, not an instruction to drop data: drain readable
bytes when appropriate, and trust `receive` for the actual EOF. Readiness is
a snapshot, not an assertion that the next syscall will succeed.

The owning synchronous thread supplies all tokens; do not copy them to
other threads or close them concurrently. The runtime snapshots generation
tokens and close-on-exec descriptor pins, releases the registry lock for
the wait, and validates generations when it wakes before producing results.
No watch retains any resource after the call. Wrong-kind, duplicate or stale
tokens reject the whole batch. No callbacks, socket ownership transfer or
HTTP multiplexing are introduced by this operation.
