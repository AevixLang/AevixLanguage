# Byte integrity and message authentication

**English** · [Русский](ru/stdlib-hash.ru.md)

`std:hash` operates on exact bytes, including embedded NUL and non-UTF-8
bytes. Each function returns a typed `Result<…, HashError>`.

| Function | Successful value |
| --- | --- |
| `sha256(data)` | 32 raw digest bytes |
| `sha256_hex(data)` | 64 lowercase hex characters |
| `crc32(data)` | 4 raw CRC-32/ISO-HDLC bytes in big-endian order |
| `crc32_hex(data)` | 8 lowercase hex characters, including leading zeroes |
| `hmac_sha256(key, data)` | 32 raw authentication-tag bytes |
| `hmac_sha256_hex(key, data)` | 64 lowercase hex characters |

```aevix
import "std:hash" as hash;

match (hash.sha256_hex("abc")) {
    case Result.Ok(digest): { print digest; }
    case Result.Err(problem): { exit(1); }
}
```

These are one-shot operations. The data limit is 16 MiB per call; empty
data is allowed. A MAC key must contain 1–4096 bytes; choose a fresh
high-entropy key from a cryptographically secure source (typically 32
random bytes), not a password. `max_data_bytes()` and `max_key_bytes()`
report these caps. Results belong to the current Aevix arena lifetime.
The wrapper does not own or erase caller key storage. It never prints
inputs or keys.

- **CRC-32** detects routine accidental corruption. It is not secure
  against deliberate changes and is not authentication.
- **SHA-256** checks integrity when the expected digest came from a trusted
  source. An attacker who can replace both data and an unsigned digest
  can replace them together. SHA-256 is not a password hashing scheme.
- **HMAC-SHA256** authenticates bytes using a shared secret. This module
  computes tags; it does not offer a verification API. Do not verify MACs
  with ordinary string equality: use a vetted constant-time verifier and
  an authenticated protocol. A MAC does not encrypt data or prevent replay.

Errors distinguish invalid arguments (such as an empty MAC key), size
limits, an unavailable native library and native provider failure. Native
providers are CommonCrypto (macOS), OpenSSL 3 `libcrypto.so.3` (Linux) and
system zlib for CRC-32 (both). No unsigned or handwritten fallback runs when
a provider is unavailable. The module does not claim FIPS validation.
