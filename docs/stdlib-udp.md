# UDP datagrams (development)

**English** · [Русский](ru/stdlib-udp.ru.md)

`std:udp.bind(Endpoint { family, address, scope, port })` opens an owned
IPv4 or IPv6 socket. Specify a numeric address, not a DNS name. Use
`127.0.0.1` or `::1` for local tests. `0.0.0.0` and `::` listen on all
interfaces of the selected family; IPv6 sockets are IPv6-only. Port 0 on
bind chooses an ephemeral port, available from `local(socket)`.

`send_to(socket, endpoint, bytes, timeout_ms)` sends one datagram. Success
is its byte count, not delivery confirmation. `receive_from(socket,
capacity, timeout_ms)` returns one datagram with its numeric sender address,
scope, port and bytes. Empty packets are not EOF. A packet larger than the
capacity is discarded with `Truncated`; no partial payload is returned.
The per-call cap is 65,507 bytes; the path may impose a lower limit.

Timeouts are 0–600,000 ms; zero attempts non-blocking I/O once. `close`
invalidates all copies of the token, but a concurrent operation that
already leased the old socket can still finish. For lexical cleanup use
`defer udp.close_on_exit(socket)`. There are up to 64 open handles per
process. This API has no built-in DNS, multicast join or reliable delivery.
