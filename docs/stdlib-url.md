# HTTP URIs and percent encoding (development)

**English** · [Русский](ru/stdlib-url.ru.md)

`std:url` parses a subset of absolute HTTP(S) URIs and transforms
individual components. It does not resolve DNS, connect, redirect, canonicalize
URLs, or make an address safe for a particular network policy.

- `encode_component` leaves RFC 3986 unreserved ASCII bytes alone and uses
  uppercase `%HH` for the others. `decode_component` decodes once; a literal
  plus remains a plus. The query-value variants encode space as plus and
  decode a raw plus to space. `%2B` still decodes to a literal plus.
- Components are byte strings, not necessarily UTF-8. Raw or decoded
  components are capped at 1 MiB. A malformed percent escape is a typed
  error at the offending encoded byte. Decoding a path is not a permission
  check; e.g., decoded slash and NUL still require application policy.
- `parse_http` accepts ASCII HTTP(S) URIs up to 65,536 bytes, with DNS-style
  host names or bracketed IPv6 literals and an optional port from 1 to 65535.
  It supplies the usual default port and `/` when the path is omitted.
  It rejects credentials, scoped IPv6, invalid escapes and unexpected
  characters. Unicode hostnames must first be supplied as ASCII IDNs;
  this module does not perform that conversion.
- The parser preserves host spelling and raw path, query and fragment bytes.
  Empty and absent query/fragment values are different. Do not send a
  fragment as part of an HTTP request target. No path normalization or
  percent decoding is implicit. URL results live in the current arena.

[RFC 3986](https://www.rfc-editor.org/rfc/rfc3986.html) ·
[Encoding tests](../frontend/tests/stdlib_url/encoding.aev) ·
[Parser tests](../frontend/tests/stdlib_url/parse.aev)
