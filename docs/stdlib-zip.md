# Bounded ZIP inspection (development)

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

This is an inspection API: it does not decompress or verify file
contents against the CRC, enforce duplicate-member policy or extract
files. Treat entry data and path names as untrusted until the
application completes those checks. Format reference: [PKWARE APPNOTE](https://pkware.cachefly.net/webdocs/casestudies/APPNOTE.TXT).
