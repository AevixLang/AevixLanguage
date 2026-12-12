# Bounded TLS server sessions (development)

**English** · [Русский](ru/stdlib-tls.ru.md)

`server_open(chain_pem, key_pem)` opens an OpenSSL 3 server context
with a minimum protocol of TLS 1.2. It never prompts for a private-key
password. Use certificate/key paths supplied explicitly by the service
owner. This API does not provide automatic certificate renewal or mTLS.

Accept a TCP connection using `std:net`, then pass its token to
`accept_over(server, token, timeout_ms)`. Once the transfer begins,
the TCP token is invalid; TLS owns the socket and closes it on a failed
handshake. A refused invalid context or timeout does not take the socket.

`receive` distinguishes byte data, authenticated end-of-stream
(close_notify), and a typed failure. `send_chunk` writes 1–65,536 bytes
within one timeout, or reports failure. A prefix can have been written
when an error occurs. After an I/O failure, close instead of replaying
the whole chunk. Use `close(session, timeout_ms)` for a bounded shutdown
or `discard_on_exit` for nonblocking cleanup. Close contexts after their
sessions. Do not share context or connection tokens across threads.

An OpenSSL 3 provider is required for programs using this module.
A source build can be configured with a verified static
`AEVIX_OPENSSL_PREFIX`. The distributable provider must be verified
and shipped with the signed toolchain before calling clean installs
supported. Programs not using server TLS do not link OpenSSL.
