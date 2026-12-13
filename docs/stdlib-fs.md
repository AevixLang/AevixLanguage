# Filesystem metadata and temporary directories

**English** · [Русский](ru/stdlib-fs.ru.md)

`std:fs` adds typed metadata and scratch directories on macOS and Linux.
Use [`std:io`](file-utilities.md) for handles, file bytes and a bounded stream of
directory names. Use `std:path` for lexical path operations. The two
scratch-directory operations are not recursive.

```aevix
import "std:fs" as fs;

match (fs.inspect("notes.txt")) {
    case Result.Ok(info): {
        if (info.size_known) { print info.size_bytes; }
    }
    case Result.Err(problem): { exit(1); }
}
```

- `inspect(path)` reports the final symbolic link itself, even if its
  target is missing. `inspect_target(path)` explicitly follows it. Both
  resolve intermediate components with normal POSIX semantics.
- `Info.kind` is regular file, directory, symlink, pipe, socket, device,
  or other. `mode` contains the low 12 permission/special bits of the POSIX
  mode (including set-ID and sticky bits), not the file type. It describes
  the object's mode, not the current caller's effective ACL access.
- `size_known` is true only for regular files. `size_bytes` is signed
  64-bit, nonnegative, and reports logical bytes, not on-disk allocation.
  Other kinds return zero with `size_known=false`.
- `temporary_directory(parent)` calls `mkdtemp` to atomically create one
  empty, unique directory in the explicit parent. It never uses `TMPDIR`
  or a shell. The returned pathname is relative if its parent is relative,
  and is a byte string owned by the current arena epoch.
- `remove_empty_directory(path)` calls `rmdir` once. It rejects final
  symlinks, preserves contents if the directory is nonempty, and does
  not attempt recursive cleanup.

Paths are byte strings of at most 4,096 bytes (OS limits can be stricter).
Empty paths and embedded NUL are invalid. Metadata and removal reject a
trailing slash except for the metadata spelling `/`; this prevents
implicit traversal of a final directory symlink. Temporary-directory
parents may have a trailing slash. Empty-directory removal also refuses
`/` and final `.` or `..`.

Use an existing, trusted parent directory for temporary creation. The
new directory has no group/other access bits; normal owner access can be
reduced by the process umask. Clean it up explicitly when done and empty.
These APIs are ordinary pathname operations, not a sandbox or authority
check: intermediate symlinks can be followed, path components can change
after metadata is read, and a pathname is not a lasting reference.
Do not use these results to prove that a later operation is confined to
a directory writable by untrusted parties. They do not change modes,
evaluate a glob, or follow a directory tree.

`Error` distinguishes invalid input, limits, missing items, denied
access, non-directory components, nonempty directories, symlink loops,
other I/O failures, and target unavailability. Errors do not contain a
path or other user data.
