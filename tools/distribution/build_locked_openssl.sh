#!/usr/bin/env bash
# Build the pinned upstream source for the native release runner. Never compile
# or extract until the committed SHA-256 agrees with the downloaded archive.
set -euo pipefail
[ "$#" -eq 1 ] || { echo "usage: $0 ABSOLUTE_NEW_BUILD_DIRECTORY" >&2; exit 2; }
dir=$(cd "$(dirname "$0")" && pwd -P)
out=$1
case "$out" in /*) ;; *) echo "absolute build directory required" >&2; exit 2;; esac
test ! -e "$out" && test ! -L "$out"
mkdir -m 700 "$out"
python3 - "$dir/openssl-source.lock.json" > "$out/source.tsv" <<'PYCODE'
import json
from pathlib import Path
import re
import sys
doc = json.loads(Path(sys.argv[1]).read_text())
if (not isinstance(doc, dict)
        or set(doc) != {"schema", "version", "source_sha256", "source_date_epoch"}
        or doc["schema"] != 1
        or not isinstance(doc["version"], str) or not re.fullmatch(r"3\.[0-9]+\.[0-9]+", doc["version"])
        or not isinstance(doc["source_sha256"], str) or not re.fullmatch(r"[a-f0-9]{64}", doc["source_sha256"])
        or type(doc["source_date_epoch"]) is not int or doc["source_date_epoch"] <= 0):
    sys.exit("invalid OpenSSL source lock")
print(doc["version"], doc["source_sha256"], doc["source_date_epoch"], sep="\t")
PYCODE
IFS=$'\t' read -r version sha source_date < "$out/source.tsv"
case "$(uname -s):$(uname -m)" in
  Darwin:arm64) target=darwin64-arm64-cc; cc=/usr/bin/clang ;;
  Linux:x86_64) target=linux-x86_64; cc=/usr/bin/cc ;;
  *) echo "OpenSSL builder requires native macOS ARM64 or Linux x86_64" >&2; exit 2 ;;
esac
test -x "$cc"
name="openssl-$version"
archive="$out/$name.tar.gz"
if [ -n "${AEVIX_OPENSSL_SOURCE_ARCHIVE:-}" ]; then
    test -f "$AEVIX_OPENSSL_SOURCE_ARCHIVE" && test ! -L "$AEVIX_OPENSSL_SOURCE_ARCHIVE"
    cp "$AEVIX_OPENSSL_SOURCE_ARCHIVE" "$archive"
else
    base=https://github.com/openssl/openssl/releases/download
    curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
        --retry 3 --connect-timeout 15 --max-time 240 --max-filesize 65000000 \
        "$base/$name/$name.tar.gz" --output "$archive"
fi
test "$(wc -c < "$archive")" -le 65000000
python3 - "$archive" "$sha" <<'PY'
from hashlib import sha256
from pathlib import Path
import sys
path, want = Path(sys.argv[1]), sys.argv[2]
with path.open("rb") as stream:
    h = sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        h.update(block)
if h.hexdigest() != want:
    sys.exit("OpenSSL source archive violates the committed SHA-256 pin")
PY
# Archive bytes are pinned. The private destination and numeric owner are not
# taken from the archive and no upstream path is rooted in the installed prefix.
tar -xzf "$archive" -C "$out" --no-same-owner
src="$out/$name"
test -f "$src/LICENSE.txt" && test ! -L "$src/LICENSE.txt"
test -f "$src/VERSION.dat"
test "$(sed -n 's/^MAJOR=//p' "$src/VERSION.dat").$(sed -n 's/^MINOR=//p' "$src/VERSION.dat").$(sed -n 's/^PATCH=//p' "$src/VERSION.dat")" = "$version"
mkdir -m 700 "$out/stage"
(
    cd "$src"
    unset CFLAGS CPPFLAGS LDFLAGS OPENSSL_CONF OPENSSL_MODULES
    export CC="$cc" SOURCE_DATE_EPOCH="$source_date" TZ=UTC LC_ALL=C ZERO_AR_DATE=1
    # Stable embedded prefixes and no ambient dynamic provider/engine.
    ./Configure "$target" no-shared no-module no-dso no-tests no-docs no-legacy \
        --prefix=/usr --openssldir=/etc/ssl --libdir=lib -fPIC
    make -j "${AEVIX_OPENSSL_JOBS:-2}" build_libs
    make -j1 DESTDIR="$out/stage" install_dev
)
prefix="$out/stage/usr"
for name in libssl.a libcrypto.a; do
    test -s "$prefix/lib/$name" && test ! -L "$prefix/lib/$name"
    test "$(head -c 7 "$prefix/lib/$name")" = '!<arch>'
done
test -s "$prefix/include/openssl/ssl.h"
test -s "$prefix/include/openssl/opensslv.h"
cp "$src/LICENSE.txt" "$out/OpenSSL.txt"
printf '%s\t%s\t%s\t%s\n' "$prefix" "$version" "$sha" "$out/OpenSSL.txt" > "$out/provider.tsv"
