# Aevix 0.18.0 changes from 0.17.0

**English** · [Русский](CHANGES.ru.md)

[Reference](README.md) · [Previous edition](../0.17.0/README.md)

Aevix 0.18.0 extends the standard library. These notes describe the
versioned source and its observable behavior.

- **Dependencies:** `aevix build --fetch` installs existing locked,
  verified dependencies before building, without updating versions or
  rewriting the lock. Ordinary builds stay offline.
- **I/O:** bounded memory, file and TCP streams, explicit copy budgets,
  atomic output, distinct timeout, EOF and I/O results.
- **Formats and text:** CSV with streaming, strict hex and Base64, URL
  components, binary integers and canonical unsigned varints, bounded
  XML/TOML subsets, byte-oriented regex, UTF-8 scalar slicing and Unicode normalization/casefold.
- **Networking:** explicit IPv4/IPv6 TCP bind, bounded HTTP/1.x over TCP
  and TLS, verified HTTPS GET, HEAD, binary POST and server transport. The server serves
  one request per connection; no HTTP/2 or chunked transfer support.
  UDP supports IPv4/IPv6, empty packets, truncation and timeouts;
  DNS exposes strict numeric parsing and bounded system resolution.
- **Archives:** gzip, deterministic USTAR and Store ZIP writes, bounded
  Store/Deflate ZIP reads with CRC32, and atomic TAR/ZIP restore into
  a new directory without replacing an existing destination.
- **Files and tooling:** filesystem metadata, private scratch directories,
  bounded directory walk/glob, SHA-256/HMAC/CRC32, escaped logs and
  typed, accumulating application test checks, and OS-backed random bytes.
- **Data structures and time:** typed deque and min-heap, bounded sort
  and binary search, reproducible non-cryptographic random values,
  Gregorian dates, UTC wall clock, fixed-offset RFC3339 and historical
  TZif lookup (constant POSIX footer rules only outside the table).

- **Math:** [`std:math`](../../stdlib-math.md) adds binary64 classification,
  scaled `hypot_f64`, checked interpolation for finite endpoints and
  `t` in [0, 1], and explicit `fused_multiply_add` with one rounding.
  Integer additions include checked powers and factorials, checked narrow
  GCD/LCM, and exact widened GCD/LCM for all signed `int` inputs. Existing
  checked i64 addition/multiplication preserve their result contract.
  Legacy signatures and overflow/domain behavior are retained where documented;
  use the checked APIs when those inputs should return an error instead.
- **Remainder:** nested `%` expressions preserve the result's signed or
  unsigned integer type when used in another arithmetic expression.

- **Child processes:** the old synchronous capture API remains. Spawned
  children have owned tokens; waiting with a deadline does not kill or detach
  them. Explicitly release finished children.
- **Imports:** a lexically bound value used as a field receiver is not mangled
  as a same-named imported declaration. Named calls and nominal type
  references remain in their own resolution contexts.

No new syntax, implicit Unicode transformation, process detach, HTTP/2 or
automatic toolchain update is supplied by these changes.

Pin 0.18 in projects that use the new APIs after the release is available.
Pinned 0.17 projects do not change automatically. Development verification
is not a substitute for clean installation from signed 0.18 archives.

- **Explicit conversions:** a numeric cast checks a whole integer literal at the target width; large values are no longer truncated to int first.
