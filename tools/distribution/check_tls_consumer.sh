#!/bin/sh
# Exercise the installed stdlib without a source tree override or provider on PATH.
set -eu
[ "$#" -eq 3 ] || { echo "usage: $0 AEVIX PYTHON CHECKOUT" >&2; exit 2; }
cli=$1 python=$2
root=$(cd "$3" && pwd -P)
tmp=$(mktemp -d "${TMPDIR:-/tmp}/aevix-tls-installed.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
export PATH=/usr/bin:/bin
unset AEVIX_STDLIB AEVIX_FRONTEND AEVIX_SEMA AEVIX_BACKEND OPENSSL_CONF OPENSSL_MODULES DYLD_LIBRARY_PATH DYLD_FALLBACK_LIBRARY_PATH LD_LIBRARY_PATH
case "$(uname -s)" in
  Darwin) depends() { /usr/bin/otool -L "$1"; }; symbols() { /usr/bin/nm "$1"; } ;;
  Linux) depends() { /usr/bin/readelf -d "$1"; }; symbols() { /usr/bin/nm "$1"; } ;;
  *) exit 2 ;;
esac
cat > aevix.toml <<'TOML'
[package]
name = "installed_tls_smoke"
version = "1.0.0"
[build]
entry = "main.aev"
TOML
printf 'print 42;\n' > main.aev
"$cli" build -o "$tmp/plain"
test "$(./plain)" = 42
depends ./plain > plain.deps
symbols ./plain > plain.syms
if grep -iE 'lib(ssl|crypto)' plain.deps || grep -E '[[:space:]]_?(__aevix_tls_|SSL_|EVP_|OPENSSL_)' plain.syms; then
    echo "unrelated executable pulled in the TLS provider" >&2
    exit 1
fi
# The signed same-version compiler gets TLS solely from its core archives.
for pair in 'stdlib_tls echo.aev' 'stdlib_https_service service.aev'; do
    set -- $pair
    cp "$root/frontend/tests/$1/$2" main.aev
    AEVIX_OBJECT_CACHE=1 "$cli" build -o "$tmp/tls"
    AEVIX_OBJECT_CACHE=1 "$cli" build -v -o "$tmp/tls" > cache.log 2>&1 || { cat cache.log >&2; exit 1; }
    grep -F 'object cache hit (skipped opt and llc)' cache.log
    depends ./tls > tls.deps
    if grep -iE 'lib(ssl|crypto)' tls.deps; then
        echo "TLS executable linked a host OpenSSL shared library" >&2
        exit 1
    fi
    "$python" "$root/frontend/tests/$1/check.py" "$tmp/tls" /usr/bin/openssl
done
