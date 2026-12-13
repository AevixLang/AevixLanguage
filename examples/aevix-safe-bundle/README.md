# Safe Bundle: ZIP + SHA-256 in Aevix

[По-русски](README.ru.md)

Build with the Aevix 0.18 toolchain that provides `std:hash`, ZIP writing
and `restore_zip`, on a supported POSIX platform:

```sh
aevix build --mode release -o ./safe-bundle
(set -C; ./safe-bundle pack asset.bin ./source.bin notes.txt ./notes.txt > bundle.zip 2> bundle.sha256)
./safe-bundle restore "$(cat bundle.sha256)" bundle.zip . recovered
```

Check each command's exit status before proceeding. The packer does not
create output paths or replace files: it writes ZIP bytes to stdout and
the digest to stderr only after ZIP output succeeds. A shell redirection
creates its two output files, and `set -C` refuses to overwrite an existing
regular file. Choose fresh paths; a failed invocation can leave incomplete
files or diagnostic text instead of the digest. The packer never recurses,
never guesses file names, and never opens any file not listed by the user.
Use trusted, ordinary local input files rather than FIFO/device paths or
files that another process can replace.

List 1–16 pairs of archive entry name and input path. Portable entry names
are 1–64 lowercase ASCII letters, digits, dot, underscore or hyphen, start
with an ASCII letter/digit, and must be unique. At most 1 MiB per packed
file, 4 MiB total file bytes and 5 MiB archive bytes. Restore also caps
member count at 16, filesystem nodes at 64 and extracted bytes at 4 MiB.
Always use a trusted destination parent directory. Successful restore
publishes a newly named directory via `restore_zip`; a preexisting
destination is not overwritten. A report failure after publish does not
undo a successful restore.

SHA-256 detects changed data only if the expected digest came from a trusted
source. It is not a signature, and an attacker who can replace both outputs
can create a matching pair. Restore validates the digest before invoking
ZIP restore, which independently validates entries and rejects unsafe
paths even when the digest matches.

Statuses: 0 success, 2 invalid command or arguments, 3 I/O/limit/ZIP/provider
failure, 4 digest mismatch, 5 restore destination already exists. The offline test suite checks debug, release and SOS builds on the native
toolchain:

```sh
python3 -m pytest -q frontend/tests/test_acceptance_safe_bundle.py
```
