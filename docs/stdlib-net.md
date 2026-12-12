# TCP transport for local services (development)

**English** · [Русский](ru/stdlib-net.ru.md)

`std:net` provides synchronous TCP with explicit, bounded waits on
macOS and Linux. Use a loopback listener for local applications or
pass a specific numeric address explicitly. DNS, UDP and server TLS
are not part of this module.

- Call `listen_loopback(family, port, backlog)`, with port 0 for an
  ephemeral port and backlog from 1 to 64. Use `local_port` to read
  the assigned port, then `accept(listener, timeout_ms)`.
- `listen_literal(family, address, port, backlog)` binds the requested
  numeric address. Binding `0.0.0.0` or `::` exposes the listener
  on all suitable interfaces of that family; choose this explicitly.
  IPv6 listeners use IPv6 only; there is no implicit dual-stack.
- `connect_literal(family, host, port, timeout_ms)` requires an IPv4
  or IPv6 literal matching the specified family and a nonzero port.
  Pass IPv6 without URI brackets. Scope IDs are unsupported.
- `receive(connection, max_bytes, timeout_ms)` distinguishes exact
  byte data, orderly end-of-stream, and a typed failure. A short
  read does not imply EOF; the maximum is 1–65,536 bytes.
  `send_chunk` similarly writes 1–65,536 bytes and returns the
  actual positive count, which may be less than the supplied length.
- Timeouts accept 0–600,000 ms; zero does not wait. Retries after a
  signal use the original monotonic deadline. A timeout does not
  automatically close a handle. Use the checked close functions
  or the explicit `*_on_exit` wrappers with `defer`.
- At most 64 listeners and connections combined per process.
  Handles are tokens for one synchronous owner. Copying a token does
  not create a new socket, and closing it invalidates all copies.
  Do not share a token across threads. Different synchronous owners
  may use distinct handles. Returned bytes live in the current epoch.

[Native IPv4 and IPv6 loopback example](../frontend/tests/stdlib_net/loopback.aev)
