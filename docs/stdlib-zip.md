# Bounded ZIP inspection and reading (development)

**English** · [Русский](ru/stdlib-zip.ru.md)

`std:zip.open_directory(bytes)` validates a single-disk directory
record and returns its range and declared count. Call
`read_entry(bytes, directory, offset, max_payload)` starting at
`directory.start`, then use each result's `next`. After the declared
count, the next offset must equal `directory.end`.

Entries expose the name, stored/deflated method, compressed and
expanded sizes, expected CRC32 and source offset. The local header
must agree with the directory record. Archive bytes are capped at
64 MiB with at most 4096 entries. Encryption, ZIP64, data descriptors
and Unix links/devices are outside this first profile.

Call `read_payload(bytes, entry, maximum)` with a caller-chosen limit
up to 16 MiB. Store and Deflate return bytes only after the actual length
and CRC32 agree with the entry. CRC32 detects corruption, not authenticity.
This does not check duplicates across the archive or write to disk.
[ZIP format specification](https://pkware.cachefly.net/webdocs/casestudies/APPNOTE.TXT).

## Writing ZIP

`write_archive(Member[], output_limit)` emits deterministic in-memory
ZIP32 with Store (no compression). Entries are kept in input order,
use UTF-8 paths, Unix modes 0600/0700 and a fixed 1980-01-01 timestamp.
A directory is specified with empty bytes and no trailing slash; payloads
are binary. Lexically invalid paths, duplicates and file/directory
conflicts are errors; file payloads have a 16 MiB limit. Writer errors
report the member index rather than an archive byte offset.
