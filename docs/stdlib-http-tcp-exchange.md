# Pair sequential HTTP requests and responses on one TCP connection

**English** · [Русский](ru/stdlib-http-tcp-exchange.ru.md)

`borrow_exchange_tcp(session, body_limit, idle_ms, request_ms, request_cap)`
borrows an accepted connection and creates one protocol state. The caller
owns the socket: close it on every terminal outcome. Do not copy the state,
access its reader directly, or perform concurrent read/write calls.

1. Call `read_exchange_request(ref state)` for one complete request.
2. Build the response and call
   `send_exchange_response(ref state, status, content_type, body, force_close, timeout_ms)`.
3. Read the next request only if the response returned
   `ResponseCompletion.can_continue`. It can be false because of the peer's
   connection policy, the configured request cap, or `force_close`.

Reading while a response is pending returns `ResponsePending` without
consuming input. Sending before a request returns `NoRequest` without sending
bytes. One final, valid response is allowed per request; the library sends
responses in order. Retained but unprocessed requests are discarded when
the exchange closes. A read failure terminates the protocol state.

Response bodies are fixed-length and bounded to 1 MiB. The writer emits the
request's HTTP version and explicit `Connection` policy. A HEAD response
declares the supplied representation length but sends no body. Statuses
204 and 304 omit Content-Length; 205 requires an empty body and emits
Content-Length: 0. Informational responses, successful CONNECT tunneling,
upgrades and chunked response encoding are not supported. The supplied
Content-Type is bounded printable ASCII and cannot add headers.

The write timeout is 1–600,000 ms and covers the entire header and body, not
each chunk separately. Positive short sends continue within that deadline.
A timeout, a stalled/disconnected peer, or another write error after a
response attempt closes the protocol state; close the socket rather than
retrying a response. `bytes_sent` only counts bytes accepted by the local
socket API, not bytes processed by the peer. Invalid arguments also close
that exchange, without writing any response bytes.

This is single-connection synchronous HTTP, not an HTTP router, a concurrent
server, a persistent TLS session, or an HTTP streaming response writer.
The original `read_request` and `write_response` still do a one-shot close
exchange. For limits and lifetime of buffered input, see
[the TCP reader](stdlib-http-tcp-reader.md).
