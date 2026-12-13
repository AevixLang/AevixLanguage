# Read sequential HTTP requests over one TCP connection

**English** · [Русский](ru/stdlib-http-tcp-reader.ru.md)

`borrow_persistent_tcp(session, body_limit, idle_ms, request_ms, request_cap)`
creates a synchronous reader borrowing one accepted `std:net` connection.
The connection owner remains responsible for closing it on **all** outcomes.
Do not copy the reader, start another reader on the same connection, or share
it with other threads. The caller must not change its fields directly.

`read_next_request(ref reader)` returns one complete bounded request. A
16 KiB reader buffer keeps bytes read ahead during header scanning. Once a
head is parsed, body receives request exactly the bytes still missing; any
next head already in the buffer is shifted down rather than lost. Bodies are
fully buffered, with a caller-set cap from 0 to 1 MiB. Use a request-local
`epoch` to release finished request data before serving more requests. Keep
the reader's own storage in the connection scope outside that epoch.

The idle budget applies only while waiting for the first byte of a request.
After the first receive, or immediately if bytes were retained, one monotonic
request budget covers the rest of the head and body. New chunks do not restart
the budget. Both budgets accept 1–600,000 ms; the request cap accepts 1–64.
The budgets do not count application work between calls.

If a returned request has `can_continue == false`, honor that after
processing it: the peer requested close, or the request cap was reached.
Close rather than attempting to drain further pipelined input. Subsequent
reads return `Closed` or `RequestLimit` respectively. Clean EOF at a frame
boundary is `End`. Partial EOF is `Truncated`; limits, invalid framing,
idle timeout, request timeout and transport failures have distinct errors.
Every such failure stops this reader rather than attempting resynchronization.
A later read returns `Closed` without doing I/O.

This does not change the original one-request `read_request` and
`write_response`. The latter still sends `Connection: close`; do not use
it for responses that advertise reuse. For paired, in-order responses use the distinct
[persistent TCP exchange API](stdlib-http-tcp-exchange.md). This reader is
not a multi-client server or TLS transport. See
[request framing](stdlib-http-framing.md) for parsing without a socket.
