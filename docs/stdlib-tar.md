# Bounded USTAR inspection (development)

**English** · [Русский](ru/stdlib-tar.ru.md)

`std:tar` reads a strict subset of USTAR from bytes already in memory.
Call `read_entry(bytes, 0, entry_limit)` and continue with each
result's `next` offset until `EntryKind.End`. For a file, slice the
original input at `data_start` for exactly `data_bytes`. The library
does not copy the member payload. A directory has no payload.

The archive cap is 64 MiB and the caller supplies a separate member size
cap. Offsets must be multiples of 512. The reader verifies checksums,
padding size and archive end markers. It accepts regular files and
directories; symbolic links, hard links, devices, PAX and GNU metadata
extensions are not supported. Absolute, empty, dotted traversal and
backslash-separated archive paths are rejected.

This is not an extraction API. When saving a member to a directory, the
application must still enforce filesystem containment, safe treatment
of existing symlinks, duplicate member policy and atomic publication.
Do not treat a checked lexical path as a rooted file descriptor.

## Writing USTAR

`write_archive(Member[], output_limit)` emits a deterministic in-memory
USTAR file. It writes files and directories in caller order, with
zero modification time and numeric owner, modes 0600/0700, and a two-block
trailer. It rejects duplicate names, file/directory conflicts and entries
that cannot fit USTAR path fields or the selected output budget. It does
not walk a source directory or modify the filesystem.
