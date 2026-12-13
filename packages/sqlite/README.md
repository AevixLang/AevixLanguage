# Optional SQLite module (development)

The Aevix API uses nominal database and statement handles, typed errors, and
prepared statement parameters. SQL NULL is different from empty text. Bind
parameters are one-based; result columns are zero-based. Statements must be
finalized before closing their database. Closing a database rolls back an
open transaction; the caller must explicitly commit to retain writes.

The native build accepts an explicit SQLite prefix with include/sqlite3.h
and lib/libsqlite3.a. It does not fetch a provider or change unrelated
programs. A package registry entry and official signed redistribution are
not established by this development prefix. Example: copy src/sqlite.aev
next to examples/roundtrip.aev in a separate project, then build it with
an Aevix compiler configured with the provider. The example creates a fresh
database and demonstrates exact UTF-8 bytes, typed columns, commit and rollback.
