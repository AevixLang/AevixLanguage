#!/bin/sh
# Use only the installed Aevix toolchain, not the source build or host SQLite.
set -eu
[ "$#" -eq 3 ] || { echo "usage: $0 INSTALLED_AEVIX PYTHON SQLITE_PACKAGE" >&2; exit 2; }
[ -f "$1" ] && [ ! -L "$1" ]
cli="$(cd "$(dirname "$1")" && pwd -P)/$(basename "$1")"
python=$2
package="$(cd "$3" && pwd -P)"
test -f "$package/aevix.toml"
test -f "$package/sqlite.aev"
tmp=$(mktemp -d "${TMPDIR:-/tmp}/aevix-sqlite-installed.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
export PATH=/usr/bin:/bin
unset AEVIX_STDLIB AEVIX_FRONTEND AEVIX_SEMA AEVIX_BACKEND AEVIX_SQLITE_PREFIX DYLD_LIBRARY_PATH DYLD_FALLBACK_LIBRARY_PATH LD_LIBRARY_PATH
case "$(uname -s)" in
  Darwin) depends() { /usr/bin/otool -L "$1"; }; symbols() { /usr/bin/nm "$1"; };;
  Linux) depends() { /usr/bin/readelf -d "$1"; }; symbols() { /usr/bin/nm "$1"; };;
  *) exit 2;;
esac
cat > aevix.toml <<'TOML'
[package]
name = "installed_sqlite_smoke"
version = "1.0.0"
[build]
entry = "main.aev"
TOML
printf 'print 42;\n' > main.aev
"$cli" build -o "$tmp/plain"
test "$(./plain)" = 42
depends ./plain > plain.deps
symbols ./plain > plain.syms
if grep -iE 'libsqlite3' plain.deps || grep -E '[[:space:]]_?(__aevix_sqlite_|sqlite3_)' plain.syms; then
    echo "unrelated executable pulled in the SQLite provider" >&2
    exit 1
fi
sed '1s|"../sqlite.aev"|"aevix_sqlite:sqlite"|' "$package/examples/roundtrip.aev" > main.aev
"$cli" pkg add aevix_sqlite --path "$package"
"$cli" pkg install --locked --offline
AEVIX_OBJECT_CACHE=1 "$cli" build -o "$tmp/database"
AEVIX_OBJECT_CACHE=1 "$cli" build -v -o "$tmp/database" > cache.log 2>&1 || { cat cache.log >&2; exit 1; }
grep -F 'object cache hit (skipped opt and llc)' cache.log
depends ./database > database.deps
if grep -iE 'libsqlite3' database.deps; then
    echo "database executable linked a host SQLite shared library" >&2
    exit 1
fi
test "$(./database exact.db)" = true
"$python" - <<'PY'
import sqlite3

with sqlite3.connect("exact.db") as db:
    assert db.execute("SELECT id, memo FROM note").fetchall() == [(-(2**63), "A\x00🔩")]
    assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
PY
