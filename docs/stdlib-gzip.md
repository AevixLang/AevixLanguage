# Bounded gzip members (development)

**English** · [Русский](ru/stdlib-gzip.ru.md)

`std:gzip.compress(bytes, output_limit)` and
`std:gzip.decompress(bytes, output_limit)` encode or decode one gzip
member. Both input and output are capped at 16 MiB, and the caller can
set a smaller output cap. Binary bytes are preserved. No partial data
is returned on a limit, malformed header, truncated data, or checksum
error.

Compression does not include local time or platform metadata in its
headers. Equal data produces equal output within the same supported
zlib build. Callers must not depend on identical compressed bytes
across zlib releases. Concatenated members and trailing bytes are
intentionally rejected. The result belongs to the calling arena.

The module loads system zlib when used. It returns `Unavailable` if
the adapter cannot load it. It does not interpret the decompressed bytes
as a TAR/ZIP archive or write anything to disk.
