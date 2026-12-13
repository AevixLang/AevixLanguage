# Optional SQLite provider source build

The provider builder uses the SQLite amalgamation from the
[official download page](https://sqlite.org/download.html). The source is
pinned by archive SHA3-256, amalgamation SHA3-256 and the exact header source
ID from [SQLite's release record](https://sqlite.org/releaselog/3_55_0.html).
SQLite publishes its deliverable under its [public-domain dedication](https://sqlite.org/copyright.html).

```sh
python3 tools/distribution/build_locked_sqlite.py /absolute/new/build/directory
```

With a saved exact source archive, add `--archive /absolute/path/to/zip` for
a network-free build. Verification happens before reading archive members
or compiling. The program builds only the library and header, not the
SQLite shell. Its static archive disables dynamic extension loading,
double-quoted string literals and URI interpretation. The output directory
contains a machine-readable record of the pinned source and the target.

The builder produces a provider input for local testing, not an installed
or signed Aevix package. The separate Aevix link layer must still prove that
programs not using SQLite do not accidentally link it.

## Stage an explicit bundle candidate

Point the compiler build at the verified prefix with `AEVIX_SQLITE_PREFIX`,
then pass the provider build directory (not its `prefix` child) to
`build_bundle.py --sqlite-provider`. This puts the adapter and exact static
archive in the signed core; ordinary executables still do not link SQLite.
The Aevix source module is separate from stdlib at
`share/aevix/packages/sqlite/sqlite.aev`. Remove that option to build a
bundle without provider archives or module. A signed installer rechecks the
provider inventory and file fingerprints before it accepts the bundle.

Before publishing this variant, run `check_sqlite_consumer.sh` against its
installed compiler for both native targets. It verifies the unrelated build,
cached linking, persisted bytes, and absence of a host SQLite dependency.
