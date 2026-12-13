# Binary integers (development)

**English** · [Русский](ru/stdlib-binary.ru.md)

Import `std:binary` to read and write unsigned binary integers in
arbitrary bytes, including NUL and non-UTF-8 data.

| API | Contract |
| --- | --- |
| `read_u16`, `read_u32`, `read_u64` | Read 2, 4 or 8 bytes at a zero-based offset. Pass `ByteOrder.Little` or `ByteOrder.Big`. Return a typed result. |
| `write_u16`, `write_u32`, `write_u64` | Return exactly 2, 4 or 8 bytes in the selected order. |
| `read_varuint` | Read canonical unsigned base-128 bytes, low group first. On success, `VarUint.value` is a `u64` and `next` is the index after the consumed bytes. |
| `write_varuint` | Write the shortest encoding of a `u64`, always 1–10 bytes. |

Read issues report the invalid offset, the end of the input if truncated,
or the offending byte for overflow and noncanonical encodings. An offset
equal to the length is valid as a cursor, but a read there is truncated.
Fixed reads leave trailing bytes intact. Variable reads accept extra bytes
after a complete value, so callers can decode consecutive fields using
`next`. Writers allocate only their bounded output in the current arena.
No signed/ZigZag formats or alignment assumptions are imposed.
