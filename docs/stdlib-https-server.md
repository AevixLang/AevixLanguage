# Bounded HTTPS services (development)

**English** · [Русский](ru/stdlib-https-server.ru.md)

Open an explicit TCP listener through `std:net`, establish a TLS
session through `std:tls`, and pass its token to
`std:https_server.borrow_tls`. The borrower never closes the socket.
Use the caller-owned TLS session to send a close notification and
release the underlying descriptor.

`read_request(session, body_limit, timeout_ms)` parses one bounded
HTTP/1.x request using the same head parser as `std:http`. It reads
the exact body within one overall timeout. `write_response` validates
status, media type and byte length using the shared HTTP response-head
formatter, and sends the body unless `head_only` is set. Both sides
support binary bodies. Each response closes the connection; HTTP/2,
chunked requests, keep-alive and routing middleware are not included.

The sample [HTTPS service](../frontend/tests/stdlib_https_service/service.aev)
accepts a configured certificate and key, binds loopback and answers
GET, HEAD and a binary POST in separate TLS sessions. This module needs
the toolchain's verified OpenSSL 3 provider; unrelated HTTP-only
programs do not.
