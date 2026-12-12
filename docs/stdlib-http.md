# HTTP request heads (development)

**English** · [Русский](ru/stdlib-http.ru.md)

`std:http` currently parses a bounded HTTP/1.x request head from bytes.
It does not accept a connection, read a body, make a client request,
terminate TLS or send a response.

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
