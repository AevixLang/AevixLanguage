# Bounded filesystem walks and globbing

**English** · [Русский](ru/stdlib-fs-walk.ru.md)

`std:fs_walk` builds on [`std:fs`](stdlib-fs.md) and the typed directory
reader in `std:io`. It returns paths relative to an explicit root, without
a leading separator or a trailing slash. Paths are sorted in ascending
unsigned byte order, not locale order. No root entry is returned.

```aevix
import "std:fs_walk" as walk;

let files = walk.glob("notes", "**/*.txt", 8, 1024);
if (files.status != walk.Error.Ok) { exit(1); }
let at = 0;
while (at < files.count) {
    print files.paths[at];
    at += 1;
}
```

- `walk(root, depth, limit)` lists all descendants through the given
  depth. Depth 0 returns no paths (the root must still be a directory),
  and depth 1 lists direct children. The supported depth is 0–32.
- `glob(root, pattern, depth, limit)` performs the same bounded traversal
  and filters the sorted result. The entry budget counts **all visited
  children**, not just matches. Hidden files and symlink entries can
  match, but symlinks are not descended on an unchanging tree.
- Both functions return `Entries { status, paths, count }`. Check for
  `Error.Ok` and use the first `count` entries of `paths`. Treat the slice as
  read-only in the current arena epoch. A failure returns count 0, not a
  partial traversal. The supported entry budget is 0–4096; reaching it
  exactly is allowed, and finding one more entry fails with `EntryLimit`.
  Overlong full paths report `PathLimit` (maximum 4096 bytes; the OS can
  impose a smaller limit). A directory-open resource limit reports
  `DirectoryLimit`, separate from the enumeration budget.
- `matches(pattern, relative)` is pure matching, returning
  `Result<bool, Error>` and performing no file access. Its path must
  be a valid relative path of up to 32 components and 4096 bytes.

## Patterns

Patterns are nonempty relative byte strings of at most 512 bytes and
32 nonempty slash-separated components. Leading/trailing slashes, empty
components, `.`, `..`, and NUL are rejected.

| Pattern | Meaning |
| --- | --- |
| `*` | Zero or more bytes inside one path component |
| `?` | Exactly one byte inside a component, not one Unicode character |
| `**` | Zero or more whole components, only when it is a component by itself |
| `\*`, `\?`, `\\` | Literal asterisk, question mark, or backslash |

Repeated unescaped stars inside a regular component and any other
escape are invalid. Square brackets and braces are ordinary bytes;
there are no shell expansions, character classes or environment
lookups. Dot-prefixed names match like other names. For example,
`**/*.txt` matches both `one.txt` and `docs/one.txt`.

The matcher bounds work across one entire call (2,000,000 internal
steps, including all candidate matches in `glob`). Excessive matching
fails with `WorkLimit`. Matching uses iterative component-state
transitions, not unbounded recursive backtracking.

## What no-follow means here

The root must be a real directory at inspection time, not a final
symlink. Every candidate directory is checked by `lstat` again right
before opening; only one directory stream is held at a time. This is
ordinary pathname access, not descriptor-rooted confinement: intermediate
components can be symlinks, and an attacker with write access could swap
a checked directory before it is opened. Do not treat this walk as a
sandbox, a consistent filesystem snapshot, or proof that a later write
will stay under the root. Use it with a trusted or stable tree; errors
stop the walk and return no list.
