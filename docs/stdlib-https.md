# Verified bounded HTTPS GET (development)

**English** · [Русский](ru/stdlib-https.ru.md)

`std:https.get(address, timeout_ms, body_limit)` performs a synchronous
HTTPS GET and returns a status code and exact response bytes. It does
not follow redirects, accept embedded URL credentials, discover
environment proxies, honor URL fragments, or accept plain HTTP.
HTTP error status codes still return a response; transport errors do not.

The client verifies both the certificate chain and the hostname.
`get_with_ca_file` explicitly supplies a CA file to the native TLS
provider; it never disables verification. Trust that file before using
it. The provider's default trust store is used by ordinary `get`.
This API does not include credentials, cookies, POST, or server TLS.

Timeouts are 1–600,000 ms, including name resolution. The caller sets a
response body limit from 0 to 1 MiB. Headers have a separate 16 KiB
limit. Exceeding either cap discards partial data. The response body
lives in the calling arena.

The native adapter loads a compatible system libcurl on first use
(macOS or Linux), not when unrelated programs start. It requires a TLS
backend and asynchronous DNS. Lack of a compatible adapter returns
`Unavailable` and does not fall back to a shell command or insecure TLS.
