#!/bin/sh
# Exercise only the installed stdlib/compiler/provider in a disposable prefix.
set -eu
[ "$#" -eq 3 ] || { echo "usage: $0 DISPOSABLE_INSTALL_PREFIX VERSION CHECKOUT" >&2; exit 2; }
prefix=$(cd "$1" && pwd -P)
version=$2
root=$(cd "$3" && pwd -P)
case "$version" in ''|*[!0-9A-Za-z.+-]*|.|..) exit 2 ;; esac
cli="$prefix/bin/aevix"
version_dir="$prefix/lib/aevix/versions/$version"
unicode_dir="$version_dir/libexec/aevix/unicode"
archive="$unicode_dir/libaevix-unicode.a"
fixture="$root/frontend/tests/stdlib_unicode/main.aev"
test -x "$cli"
test "$(cd "$unicode_dir" && pwd -P)" = "$unicode_dir"
test -f "$archive" && test ! -L "$archive"
test -f "$version_dir/libexec/aevix/stdlib/unicode.aev"
test -f "$fixture"

tmp=$(mktemp -d "${TMPDIR:-/tmp}/aevix-unicode-installed.XXXXXXXX")
restore=0
cleanup() {
    status=$?
    trap - EXIT
    if [ "$restore" = 1 ]; then
        mv -f "$tmp/original.a" "$archive" || {
            printf '%s\n' "Could not restore Unicode provider at $archive; backup is at $tmp/original.a" >&2
            exit 1
        }
    fi
    rm -rf "$tmp"
    exit "$status"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
mkdir "$tmp/isolated-home" "$tmp/cache" "$tmp/temporary"
cd "$tmp"
export PATH=/usr/bin:/bin
run_launcher() {
    # Ignore all inherited AEVIX_*, loader and toolchain overrides. Only the
    # installed launcher, its bundled LLVM, and platform SDK/system tools.
    env -i PATH=/usr/bin:/bin HOME="$tmp/isolated-home" XDG_CACHE_HOME="$tmp/cache" \
        TMPDIR="$tmp/temporary" LC_ALL=C AEVIX_OBJECT_CACHE=1 "$cli" "$@"
}
run_cli() { run_launcher "+$version" "$@"; }
test "$(run_launcher toolchain which "+$version")" = "$version_dir/bin/aevix"
case "$(uname -s)" in
    Darwin) deps() { /usr/bin/otool -L "$1"; }; syms() { /usr/bin/nm "$1"; } ;;
    Linux) deps() { /usr/bin/readelf -d "$1"; }; syms() { /usr/bin/nm "$1"; } ;;
    *) exit 2 ;;
esac
cat > aevix.toml <<'TOML'
[package]
name = "installed_unicode_smoke"
version = "1.0.0"
[build]
entry = "main.aev"
TOML
printf 'import "std:math";\nprint 42;\n' > plain.aev
cp "$fixture" main.aev
run_cli build --mode release -o "$tmp/using-unicode"
test "$(./using-unicode)" = "unicode integration ok"
deps ./using-unicode > unicode.deps
syms ./using-unicode > unicode.syms
grep -E '[[:space:]]_?__aevix_unicode_transform_raw$' unicode.syms
if grep -iE 'lib(utf8proc|icuuc|icudata)' unicode.deps; then
    echo "Unicode executable linked an external shared provider" >&2
    exit 1
fi

cp -p "$archive" "$tmp/original.a"
restore=1
printf '\000' >> "$archive"
if run_cli build --mode release -v -o "$tmp/should-not-link" > tamper.log 2>&1; then
    echo "The compiler accepted a modified Unicode provider in the installed prefix" >&2
    exit 1
fi
grep -F 'object cache hit (skipped opt and llc)' tamper.log
grep -F 'Unicode archive SHA-256 mismatch' tamper.log
test ! -e "$tmp/should-not-link"

# Keep the provider invalid until the independent plain project has linked.
cp plain.aev main.aev
run_cli build --mode release -o "$tmp/not-using-unicode"
test "$(./not-using-unicode)" = 42
deps ./not-using-unicode > plain.deps
syms ./not-using-unicode > plain.syms
if grep -iE 'lib(utf8proc|icuuc|icudata)' plain.deps ||
    grep -E '[[:space:]]_?(__aevix_unicode_|__aevix_vendor_utf8proc_|_?utf8proc_)' plain.syms; then
    echo "Plain program unexpectedly pulled in the Unicode provider" >&2
    exit 1
fi

mv -f "$tmp/original.a" "$archive"
restore=0
cp "$fixture" main.aev
run_cli build --mode release -o "$tmp/using-restored-unicode"
test "$(./using-restored-unicode)" = "unicode integration ok"
printf '%s\n' 'Installed Unicode: native fixture passed, tampering rejected, plain build unaffected, provider restored.'
