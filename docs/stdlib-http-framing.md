# HTTP/1.x request framing in a caller-owned buffer

**English** · [Русский](ru/stdlib-http-framing.ru.md)

`http.parse_request_frame(input, offset, body_limit, eof)` classifies
one request, including its body, without changing `input` or reading a
socket. On success, use the absolute `body_start` and `body_bytes` to read
the body and `next_offset` to retain everything after it. These offsets
refer to the supplied string even when the frame began at a nonzero offset.
The parser does not copy the body or trailing data.

The request head is limited to 16 KiB and at most 64 fields per frame. Only
unambiguous fixed-length bodies are supported; the caller sets a body cap
from 0 to 1 MiB. Duplicate Content-Length and any Transfer-Encoding,
Expect or Upgrade header are rejected rather than used to guess a boundary.

For an origin server, `keep_alive` is the request's protocol preference:
HTTP/1.1 defaults to reuse; HTTP/1.0 requires the explicit `keep-alive`
option; `close` wins in either version and across repeated Connection
fields. Comparison is ASCII case-insensitive. This deliberately strict
profile rejects malformed or empty options and options that name framing
fields (or signal an upgrade). Applications must not parse buffered
suffixes after a request that requires close. They may close earlier for
timeouts, resource limits or policy.

`NeedMore` means an incomplete head or body when more bytes may arrive.
`Truncated` means an incomplete frame after the peer ended input; do not
retry it. Clean EOF only occurs at an exact frame boundary (`End`).
`InvalidHead` retains the error and absolute byte position. At a known
EOF, a complete request can still be read; `keep_alive` does not predict
whether the peer will send more bytes.

This is a parser, not a persistent socket reader or proxy. The original
`parse_request_head`, `read_request` and `write_response` keep their
existing behavior; the response writer still sends `Connection: close`.
A reusable TCP session needs a bounded owner buffer, compaction/retention
across receives, explicit idle/body/request limits, and a response writer
that closes on failed or partial sends. TLS and multi-client scheduling
are separate from this parser.

The version and close-option ordering follows the origin-server policy in
[RFC 9112, section 9.3](https://www.rfc-editor.org/rfc/rfc9112.html#section-9.3).
