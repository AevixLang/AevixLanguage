# Byte encodings (development)

**English** · [Русский](ru/stdlib-codec.ru.md)

Import `std:codec` for two byte encodings. These transform arbitrary
bytes without assuming UTF-8. They do not encrypt or authenticate input.

- `hex_encode` emits lowercase hexadecimal. `hex_decode` accepts
  either case, even length, and no whitespace or prefix.
- `base64_encode` emits the padded standard alphabet from
  [RFC 4648](https://www.rfc-editor.org/rfc/rfc4648.html). The decoder
  rejects whitespace, the URL-safe alphabet, out-of-place or missing
  padding, and nonzero unused bits.
- Each function returns `Result<string, CodecIssue>`. The issue has
  a code and a zero-based byte position. Invalid length points to the
  end. Oversize input or output returns `Limit`; the position is the
  encoded-input cap or the end of the input where appropriate.
  Empty input is a successful empty result.
- The unencoded size is capped at 1 MiB. The result belongs to the
  current arena. There is no streaming interface in this module yet.

[Runnable vectors and rejection cases](../frontend/tests/stdlib_codec/vectors.aev)
