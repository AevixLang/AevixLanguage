# A bounded HTTP reactor in Aevix

This example uses one owner thread and the standard library's socket readiness
API. While one client is still sending its request body, another can get a
response. It is an HTTP/1.x demo, not a production server.

From this directory with the matching Aevix toolchain:

```sh
aevix run
```

The first line prints the chosen loopback port. In another terminal:

```sh
curl -i http://127.0.0.1:PORT/health
curl -i --data-binary 'hello' http://127.0.0.1:PORT/echo
curl -i -X POST http://127.0.0.1:PORT/stop
```

Replace `PORT` with that number. The echo route preserves raw bytes. The event
loop uses at most eight sockets for peers, retains 200,704 bytes for their
input/output buffers plus 4 KiB of shared scratch space, and handles at most
eight requests per connection. It takes one nonblocking I/O step per ready peer
per snapshot. A request has a 4.5-second budget after the first bytes arrive,
and a response has a 1.5-second write budget. Oversized bodies are rejected at
the header rather than buffered; body capacity is 4 KiB.

Shutdown closes the listener, finishes already queued responses within their
write budgets, then closes the sockets. Keep-alive is not promised after
shutdown. No TLS, chunked framing, upgrades, external binding or web deployment
is provided. An unauthenticated local client may stop this demo via `/stop`.
