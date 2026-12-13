# Standard-library release roadmap

Target: Aevix 0.18.0. This is a coverage and acceptance plan, not a list
of APIs already shipped. Compare capabilities against the [Go library
index](https://pkg.go.dev/std), [C++ standard headers](https://gcc.gnu.org/onlinedocs/libstdc++/manual/using_headers.html)
and the [Python standard library](https://docs.python.org/3/library/index.html).
Match the common use cases, not language-specific types and abstractions.

## Coverage checklist

| Area | Release coverage to implement or complete |
| --- | --- |
| Streams and buffers | A common read/write contract for memory, files, pipes and sockets; buffering, copy in chunks, EOF versus failure, explicit close and limits. |
| Files, paths and OS | Directory iteration and walking, globbing, stat and permissions, temporary files, atomic replace, safe path joins, rooted output, environment and process helpers; binary-safe files. |
| Text and Unicode | UTF-8 validation and scalar iteration, common search/replace/split/join, casing, Unicode tables as needed, regular expressions with bounded execution and clear limitations. |
| Bytes and encoding | Slices and buffers, little/big endian, varints, hex, Base64, URL and percent encoding, stable errors for invalid data. |
| Structured data | JSON read/write and streaming, bounded and streaming CSV, XML with external resolution off by default, basic configuration parsing. |
| Data structures and algorithms | Existing lists/maps/sets plus queues, deques, heaps, sorting, binary search, iteration and basic set operations. No containers that bypass arena ownership. |
| Numbers and random | Numeric limits, checked operations, bit helpers, core math, deterministic seeded random plus a distinct secure OS random path. |
| Clocks and dates | Monotonic durations separated from wall time, ISO/RFC parsing and formatting, UTC, date arithmetic and time-zone policy. |
| Network and HTTP | DNS and TCP/UDP foundation, TLS through a maintained implementation, outbound HTTP, bounded server and routing, timeout, cancellation and graceful shutdown. No insecure TLS defaults. |
| Concurrency | Improve task utilities, bounded queues, synchronization, cancellation and joins on existing language/runtime rules; no new syntax in this release. |
| Compression and archives | Bounded gzip/zlib, tar and ZIP with explicit path policy, symlink handling and output/resource ceilings. |
| Hashing and data integrity | SHA-256, CRC32 and HMAC using established primitives; keep integrity checks distinct from authentication. |
| CLI and diagnostics | Extend arguments, terminal and structured logging; test helpers, reproducible fixtures, basic timing/benchmark support. |
| Explicit dependency fetch | `aevix build --fetch` may install the existing locked dependencies and then build. No lock regeneration, network added to plain builds, or unrequested dependency upgrades. |

The in-memory codec and bounded streaming CSV reader/writer are implemented in
the candidate. See the [versioned module index](language/0.18.0/stdlib.md) for
implemented coverage; this checklist also includes work not committed to 0.18. Keep platform-specific APIs behind checked
interfaces when feasible. No GUI, database drivers, protocol families such as
mail, or language-specific reflection/template facilities are implied by this
baseline. These do not all belong in the default toolchain.

## Release gate

- Real projects without third-party packages: a streaming import/export CLI,
  a multi-request HTTPS service and a local archive/backup workflow.
- On both macOS ARM64 and Linux x86-64: native correctness, boundary/error
  cases, memory limits, cancellation, offline builds and clean install.
- Explicit lifetime and resource contracts for every module; no global GC,
  mandatory runtime scheduler, or new syntax to make the APIs usable.
- Bilingual reference, examples, migration notes and changelog for the exact
  candidate. Feature branches start on dev; main and the tag only at release.

## Coverage beyond the first implementation tranche

Do not call the baseline complete without comparing the public support
matrix against common workflows in Go, C++ and Python. Add portable
building blocks for binary serialization, time-zone data, XML and structured
configuration, template rendering with context-aware escaping, multiplexed
network I/O, image metadata and common image codecs, and IPC. For facilities
with a heavy standalone dependency, such as a database engine or GUI,
document the official package path rather than silently dropping the use
case. Do not equate official packages with source-level API compatibility
or remove supported local/locked package workflows.
