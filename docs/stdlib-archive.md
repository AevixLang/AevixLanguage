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

## Restoring a new directory

`restore_tar(bytes, parent, new_name, member_cap, node_cap, byte_cap)`
runs the complete preflight first. It writes regular files and directories
under a fresh private staging directory below the caller's trusted
parent. It validates components again during descriptor-relative writes,
does not follow existing symbolic links or case-folded aliases, and
publishes the new directory in a single no-replace rename.
An existing destination returns `AlreadyExists` without changes.

Files and directories use restrictive permissions; ownership, original
modes, timestamps and links are not restored. Ordinary failures remove
the owned staging tree. This release does not promise cleanup after
process termination or crash durability of the directory rename. The
destination parent must not be writable by unrelated processes.

## ZIP planning and restoration

`plan_zip_restore(bytes, member_cap, node_cap, byte_cap)` uses the
same `RestorePlan` limits as TAR, but counts expanded bytes. It checks
metadata without reading compressed payloads. `restore_zip` additionally
verifies the expanded size and CRC32 of every item (including directories)
before publishing a new directory. Temporary decoded buffers live only for
one member at a time. ZIP Store and Deflate are supported, with up to 16 MiB
per member. All destination and cleanup rules above apply.
