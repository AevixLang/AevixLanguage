# HTTP request heads (development)

**English** · [Русский](ru/stdlib-http.ru.md)

`std:http` parses HTTP/1.x request heads and can read a complete
bounded request and write a response over a borrowed TCP connection.
It does not listen by itself, make client requests or terminate TLS.

`parse_request_head(input, body_limit)` returns `RequestHead` with the
method, still-escaped origin-form target, HTTP/1.1 flag, Host authority,
declared body length and exact offset immediately after the final CRLF.
The call need not receive any of the body. The body cap is application-set
from 0 to 1 MiB, and the head cap is 16 KiB plus at most 64 fields.
`NeedMore` means more head bytes are necessary, not that an I/O failure
or EOF occurred. Once EOF is known, the application must not retry a
`NeedMore` result indefinitely.

It requires CRLF, case-insensitive ASCII header names, one valid Host for
HTTP/1.1, and no duplicate Host or Content-Length. Transfer-Encoding,
Expect, Upgrade and request-target forms other than origin form are not
supported. Header values in this profile accept tabs and printable
ASCII only. Method is a token, not an authorization decision. Keep method
allowlists, path resolution and percent decoding in application policy.

## Synchronous loopback exchanges

Open or accept a connection using `std:net`. Pass its token to
`borrow_tcp`; the resulting `Session` does not own it. The caller
must close the connection on all outcomes. Do not copy tokens to
other threads or use one session to process persistent requests.

- `read_request(session, body_limit, timeout_ms)` reads one request.
  It returns the method, escaped target, HTTP/1.1 flag, Host and exact
  body bytes. The entire read has one deadline, including the body.
  A short body is `Truncated`; a deadline is `TimedOut`. Framing
  failures retain the original `head_code` and byte position.
- `write_response(session, status, content_type, body, head_only,
  timeout_ms)` sends a bounded response, including partial-write
  retries inside one deadline. Pass the representation body for
  HEAD, but set `head_only` so only the headers are sent. A nonempty
  body for 204, 205 or 304 is rejected. The generated response
  always includes `Connection: close`.
- Deadlines accept 1–600,000 ms. Body size is capped by the given
  limit and never exceeds 1 MiB. The library does not support
  keep-alive, pipelining, chunked framing, upgrades or TLS.
  If a response write fails, close rather than retrying the whole
  response; a prefix may already be visible to the peer.

For callers that own their input buffer, see the distinct [request framing API](stdlib-http-framing.md). It does not enable persistent sockets.

[Runnable test server](../frontend/tests/stdlib_http/exchange.aev)
