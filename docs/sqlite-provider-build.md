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
The source driver is the separately versioned `aevix_sqlite` package, not
a standard library module or an installer payload. Add a local or pinned
package with the package manager and import `"aevix_sqlite:sqlite"`. Omit
the provider option to build a bundle without native SQLite support. The
installer checks the provider inventory and hashes before accepting it.

Before publishing this variant, run `check_sqlite_consumer.sh` against its
installed compiler for both native targets. Pass the reviewed package checkout
as the third argument. The check verifies the unrelated build, a locked offline
package install, cached linking, persisted bytes and no host SQLite dependency.

For the compiler integration tests, set `AEVIX_TEST_SQLITE=1` and
`AEVIX_TEST_SQLITE_PACKAGE` to an absolute path to the reviewed checkout.
