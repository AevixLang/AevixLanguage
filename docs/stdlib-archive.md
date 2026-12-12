# Restore preflight (development)

**English** · [Русский](ru/stdlib-archive.ru.md)

`std:archive.plan_tar_restore(bytes, member_cap, node_cap, byte_cap)`
validates all USTAR metadata before output begins. It counts explicit
members, distinct files/directories including implied parents, and total
payload bytes. It rejects duplicate paths and file-directory conflicts in
either ordering. Archive format failures carry the byte offset where possible.

This method has no filesystem side effects. An extraction implementation
must still defend against real filesystem aliases, symlinks, existing
destinations and interrupted writes before publishing a restored directory.
