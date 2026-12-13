#!/usr/bin/env python3
"""Assemble a native release candidate from a freshly bootstrapped checkout."""

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile

from build_locked_sqlite import source_lock

ROOT = Path(__file__).resolve().parents[2]
NATIVE = ("aevix-frontend", "aevix-sema", "aevix-backend", "runtime.o")
CLI = ("aevix", "aevix-pm", "aevix-family", "aevix-toolchain", "aevix-install")
LLVM = ("opt", "llc", "clang", "llvm-profdata")
DARWIN_SYSTEM = ("/usr/lib/", "/System/Library/")
ELF_SYSTEM = frozenset(
    ("libc.so.6", "libm.so.6", "libgcc_s.so.1", "libpthread.so.0",
     "libdl.so.2", "librt.so.1", "libstdc++.so.6", "ld-linux-x86-64.so.2")
)


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def copy(source, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, dest)
    dest.chmod(0o755 if source.stat().st_mode & 0o111 else 0o644)


def mac_dep(binary, llvm):
    lines = output("otool", "-L", str(binary)).splitlines()[1:]
    for line in lines:
        name = line.strip().split(" (compatibility version", 1)[0]
        if name.startswith(DARWIN_SYSTEM):
            continue
        if name.startswith("@rpath/"):
            src = llvm / "lib" / name.removeprefix("@rpath/")
        elif name.startswith("@loader_path/"):
            src = binary.parent / name.removeprefix("@loader_path/")
        elif name.startswith("@executable_path/"):
            src = binary.parent / name.removeprefix("@executable_path/")
        else:
            src = Path(name)
        if not src.is_absolute() or not src.is_file():
            raise RuntimeError(f"cannot resolve {name} from {binary}")
        yield name, src.resolve()


def elf_dep(binary):
    report = output("ldd", str(binary))
    if report == "statically linked":
        # A dynamically loadable data-only ELF (e.g. ICU) can have no DT_NEEDED.
        # Independently verify the empty dependency table before accepting it.
        if output("patchelf", "--print-needed", str(binary)):
            raise RuntimeError(f"ldd did not resolve declared dependencies of {binary}")
        return
    for line in report.splitlines():
        parts = line.strip().split()
        if not parts or parts[0].startswith("linux-vdso"):
            continue
        name = Path(parts[0]).name
        if name in ELF_SYSTEM:
            if "not found" in line:
                raise RuntimeError(f"system prerequisite {name} missing from builder")
            continue
        if len(parts) < 4 or parts[1] != "=>" or not parts[2].startswith("/"):
            raise RuntimeError(f"cannot resolve {name} from {binary}: {line}")
        yield name, Path(parts[2]).resolve()


def relocate(initial, native, llvm, linux):
    """Copy non-system libraries and rewrite loader paths within the bundle."""
    lib = native / "lib"
    lib.mkdir(parents=True)
    queue = list(initial)
    sources = {}
    ignored = set()
    fixed = []
    while queue:
        source, dest, is_library = queue.pop(0)
        if dest in ignored:
            continue
        ignored.add(dest)
        copy(source, dest)
        # Runtime is relocatable object input to the program linker, not an executable.
        if dest.name == "runtime.o":
            continue
        depends = list(elf_dep(source) if linux else mac_dep(source, llvm))
        replacements = []
        for name, dep in depends:
            fname = Path(name).name
            if is_library and dep == source.resolve():
                # Mach-O otool includes the install ID as the first dependency.
                continue
            target = lib / fname
            old_dep = sources.setdefault(target, dep)
            if old_dep != dep:
                raise RuntimeError(f"two dependencies both require {target.name}")
            queue.append((dep, target, True))
            replacements.append((name, target))
        fixed.append((dest, is_library, replacements))
    for dest, is_library, deps in fixed:
        if linux:
            if deps:
                libpath = "$ORIGIN/" + os.path.relpath(lib, dest.parent)
                subprocess.run(["patchelf", "--set-rpath", libpath, str(dest)], check=True)
        else:
            args = ["install_name_tool"]
            if is_library:
                args.extend(("-id", "@loader_path/" + dest.name))
            for name, target in deps:
                args.extend(("-change", name, "@loader_path/" + os.path.relpath(target, dest.parent)))
            if len(args) > 1:
                subprocess.run(args + [str(dest)], check=True)
            subprocess.run(["codesign", "--force", "--sign", "-", str(dest)], check=True)
    return sources


def normalize(ti):
    if not (ti.isfile() or ti.isdir()):
        raise ValueError(f"bundle may only contain regular files and directories: {ti.name}")
    ti.uid = ti.gid = 0
    ti.uname = ti.gname = ""
    ti.mtime = 0
    ti.mode = 0o755 if ti.isdir() or ti.mode & stat.S_IXUSR else 0o644
    return ti


def digest(path):
    with path.open("rb") as f:
        digest = hashlib.sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
        return digest.hexdigest()


TLS_ARCHIVES = ("libaevix-tls.a", "libssl.a", "libcrypto.a")
TLS_INSTALL = Path("libexec/aevix/tls")
TLS_NOTICE = Path("share/aevix/licenses/OpenSSL.txt")
TLS_ARCHIVE_LIMIT = 128 << 20
TLS_NOTICE_LIMIT = 1 << 20


def tls_input(path, limit, archive=False):
    info = path.lstat() if path.exists() or path.is_symlink() else None
    if info is None or not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
        raise ValueError(f"TLS input is not a bounded regular file: {path}")
    if archive:
        with path.open("rb") as stream:
            if info.st_size <= 8 or stream.read(8) != b"!<arch>\n":
                raise ValueError(f"TLS input is not a nonempty ordinary static archive: {path}")


def stage_tls_provider(source, stage, version, upstream_sha256, license_path):
    """Put explicit static link inputs in the signed versioned core."""
    params = any((version, upstream_sha256, license_path))
    if not source.exists() and not source.is_symlink() and not params:
        return None
    if source.is_symlink() or not source.is_dir():
        raise ValueError(f"TLS build requires a real provider staging directory: {source}")
    if (not re.fullmatch(r"3\.[0-9]+\.[0-9]+", version) or
            not re.fullmatch(r"[a-f0-9]{64}", upstream_sha256) or not license_path):
        raise ValueError("TLS build requires --openssl-version, --openssl-source-sha256 and --openssl-license")
    if set(path.name for path in source.iterdir()) != set(TLS_ARCHIVES):
        raise ValueError("TLS staging must contain exactly the glue, ssl and crypto archives")
    for name in TLS_ARCHIVES:
        tls_input(source / name, TLS_ARCHIVE_LIMIT, archive=True)
    tls_input(license_path, TLS_NOTICE_LIMIT)
    hashes = {}
    for name in TLS_ARCHIVES:
        rel = TLS_INSTALL / name
        copy(source / name, stage / rel)
        (stage / rel).chmod(0o644)
        hashes[rel.as_posix()] = digest(stage / rel)
    if (stage / TLS_NOTICE).exists():
        raise ValueError("OpenSSL notice was already staged")
    copy(license_path, stage / TLS_NOTICE)
    (stage / TLS_NOTICE).chmod(0o644)
    hashes[TLS_NOTICE.as_posix()] = digest(stage / TLS_NOTICE)
    return {"openssl_version": version, "source_sha256": upstream_sha256, "files": hashes}


SQLITE_ARCHIVES = ("libaevix-sqlite.a", "libsqlite3.a")
SQLITE_INSTALL = Path("libexec/aevix/sqlite")
SQLITE_MODULE = Path("share/aevix/packages/sqlite/sqlite.aev")
SQLITE_NOTICE = Path("share/aevix/licenses/SQLite.txt")
SQLITE_PROVENANCE = Path("share/aevix/licenses/SQLite-provenance.json")
SQLITE_ARCHIVE_LIMIT = 16 << 20


def stage_sqlite_provider(source, compiled_provider, module, stage, target):
    """Stage SQLite only on explicit request and against the pinned static build."""
    if compiled_provider is None:
        return None
    proof = compiled_provider / "provider.json"
    if not proof.is_file() or proof.is_symlink() or proof.stat().st_size > 4096:
        raise ValueError("missing bounded SQLite build provenance")
    expected = source_lock()
    meta = json.loads(proof.read_text(encoding="utf-8"))
    machine = {"darwin-arm64": "Darwin-arm64", "linux-amd64": "Linux-x86_64"}[target]
    if (not isinstance(meta, dict) or set(meta) != set(expected) | {"target", "static_sha256"}
            or any(meta[key] != value for key, value in expected.items()) or meta["target"] != machine
            or not isinstance(meta["static_sha256"], str)
            or not re.fullmatch(r"[a-f0-9]{64}", meta["static_sha256"])):
        raise ValueError("SQLite build provenance does not match the pinned provider or target")
    if not source.is_dir() or source.is_symlink() or {p.name for p in source.iterdir()} != set(SQLITE_ARCHIVES):
        raise ValueError("SQLite staging must contain exactly the glue and SQLite static archives")
    files = {SQLITE_INSTALL / name: source / name for name in SQLITE_ARCHIVES}
    for path in files.values():
        try:
            tls_input(path, SQLITE_ARCHIVE_LIMIT, archive=True)
        except ValueError as exc:
            raise ValueError(f"invalid SQLite static archive: {exc}") from exc
    if digest(source / "libsqlite3.a") != meta["static_sha256"]:
        raise ValueError("SQLite link archive differs from the verified build")
    if not module.is_file() or module.is_symlink() or not 1 <= module.stat().st_size <= 1 << 20:
        raise ValueError("missing bounded SQLite source module")
    files[SQLITE_MODULE] = module
    files[SQLITE_PROVENANCE] = proof
    if any((stage / path).exists() or (stage / path).is_symlink() for path in [*files, SQLITE_NOTICE]):
        raise ValueError("SQLite payload was already staged")
    for path, origin in files.items():
        dest = stage / path
        copy(origin, dest)
        dest.chmod(0o644)
    notice = stage / SQLITE_NOTICE
    notice.write_text("SQLite deliverable: public-domain dedication.\n"
                      "Upstream: https://sqlite.org/copyright.html\n", encoding="utf-8")
    notice.chmod(0o644)
    return {
        "sqlite_version": meta["version"],
        "source_sha3_256": meta["archive_sha3_256"],
        "files": {p.as_posix(): digest(stage / p) for p in [*files, SQLITE_NOTICE]},
    }


# Keep LLVM tools and their shared loader libraries together. Unpacking the
# core and this component into one staging root reproduces the full layout.
LLVM_COMPONENT_PATHS = ("libexec/aevix/lib", "libexec/aevix/llvm")


UNICODE_ARCHIVE = Path("libexec/aevix/unicode/libaevix-unicode.a")
UNICODE_NOTICE = Path("share/aevix/licenses/utf8proc-and-Unicode.txt")
UNICODE_PROVENANCE = Path("share/aevix/licenses/utf8proc-provenance.json")
UNICODE_FILES = ("utf8proc.c", "utf8proc.h", "utf8proc_data.c", "LICENSE.md")


def stage_unicode_provider(vendor, archive, stage):
    """Validate exact pinned Unicode source/documentation and stage static core input."""
    metadata = json.loads((vendor / "provenance.json").read_text())
    if (metadata["provider"], metadata["provider_version"], metadata["unicode_version"],
            metadata["archive_sha256"]) != ("utf8proc", "2.11.3", "17.0.0",
            "abfed50b6d4da51345713661370290f4f4747263ee73dc90356299dfc7990c78"):
        raise ValueError("unexpected vendored Unicode version or provenance")
    if set(metadata["files"]) != set(UNICODE_FILES):
        raise ValueError("vendored Unicode inventory is incomplete")
    for name in UNICODE_FILES:
        if digest(vendor / name) != metadata["files"][name]:
            raise ValueError(f"vendored Unicode provider SHA-256 mismatch: {name}")
    try:
        tls_input(archive, 4 << 20, archive=True)
    except ValueError as exc:
        raise ValueError(f"invalid Unicode provider archive: {exc}") from exc
    inventory = {UNICODE_ARCHIVE: archive, UNICODE_NOTICE: vendor / "LICENSE.md",
                 UNICODE_PROVENANCE: vendor / "provenance.json"}
    for destination, source in inventory.items():
        copy(source, stage / destination)
        (stage / destination).chmod(0o644)
    return {
        **{key: metadata[key] for key in ("provider", "provider_version", "unicode_version", "archive_sha256")},
        "files": {p.as_posix(): digest(stage / p) for p in inventory},
    }


def write_archive(archive, paths, choose=normalize):
    with archive.open("xb") as f, gzip.GzipFile(
        fileobj=f, mode="wb", filename="", mtime=0, compresslevel=6
    ) as compressed, tarfile.open(fileobj=compressed, mode="w") as tar:
        for local, name in paths:
            tar.add(local, arcname=name, filter=choose)


def llvm_tree_digest(root):
    paths = []
    for rel in LLVM_COMPONENT_PATHS:
        path = root / rel
        paths += [path, *path.rglob("*")]
    hasher = hashlib.sha256(b"aevix-llvm-tree-v1\n")
    for path in sorted(paths, key=lambda p: p.relative_to(root).as_posix()):
        name = path.relative_to(root).as_posix()
        if any(c in name for c in ("\n", "\r", "\x00", "\\")):
            raise ValueError(f"invalid LLVM component path: {name!r}")
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode):
            row = f"D {name}\n"
        elif stat.S_ISREG(info.st_mode):
            executable = int(bool(info.st_mode & stat.S_IXUSR))
            row = f"F {name} {executable} {info.st_size} {digest(path)}\n"
        else:
            raise ValueError(f"invalid LLVM component file type: {name}")
        hasher.update(row.encode("utf-8"))
    return hasher.hexdigest()


def emit_split_packages(stage, output, version, target, full_sha256):
    """Emit deterministic, unsigned candidate assets beside the full bundle."""
    if output.exists():
        raise FileExistsError(output)
    for rel in LLVM_COMPONENT_PATHS:
        if not (stage / rel).is_dir():
            raise ValueError(f"stage does not contain the bundled LLVM component: {rel}")

    def core_only(ti):
        if any(ti.name == rel or ti.name.startswith(rel + "/") for rel in LLVM_COMPONENT_PATHS):
            return None
        return normalize(ti)

    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".aevix-split-", dir=output.parent) as temp:
        dest = Path(temp) / "assets"
        dest.mkdir()
        llvm = dest / ".llvm.tar.gz"
        write_archive(llvm, [(stage / rel, rel) for rel in LLVM_COMPONENT_PATHS])
        sha = digest(llvm)
        named = dest / f"aevix-llvm-{target}-{sha}.tar.gz"
        llvm.rename(named)
        core = dest / f"aevix-{version}-{target}-core.tar.gz"
        write_archive(core, [(path, path.name) for path in sorted(stage.iterdir())], core_only)
        def entry(file, check):
            return {"asset": file.name, "sha256": check, "bytes": file.stat().st_size}

        identity = {"schema": 1, "version": version, "target": target,
                    "full_sha256": full_sha256,
                    "core": entry(core, digest(core)), "llvm": entry(named, sha)}
        identity["llvm"]["tree_sha256"] = llvm_tree_digest(stage)
        (dest / f"aevix-components-{target}.json").write_text(
            json.dumps(identity, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8"
        )
        if output.exists():
            raise FileExistsError(output)
        dest.rename(output)
    return identity


def source_commit(root, given):
    if given is not None and not re.fullmatch(r"[a-f0-9]{40}", given):
        raise ValueError("source commit must be a full lowercase Git SHA-1")
    if (root / ".git").exists():
        head = output("git", "-C", str(root), "rev-parse", "HEAD")
        if given is not None and given != head:
            raise ValueError("source commit does not match the Git checkout")
        return head
    if given is None:
        raise ValueError("pass --source-commit for a verified Git source archive")
    return given


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--llvm-prefix", type=Path, required=True)
    p.add_argument("--license", action="append", metavar="NAME=PATH", default=[])
    p.add_argument("--license-for", action="append", metavar="SONAME=PATH", default=[],
                   help="license attribution for a bundled dependency from an unpacked toolchain")
    p.add_argument("--source-commit", help="full commit ID verified from an exported Git archive")
    p.add_argument("--version", required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--stage-only", action="store_true", help="create output directory rather than archive")
    p.add_argument("--catalog-public-key", default="", metavar="HEX",
                   help="separate official Ed25519 catalog public key (64 lowercase hex characters)")
    p.add_argument("--split-output", type=Path, help="optionally emit unsigned core/LLVM component candidates")
    p.add_argument("--openssl-version", default="", help="exact upstream OpenSSL 3 version for staged TLS")
    p.add_argument("--openssl-source-sha256", default="", help="verified OpenSSL upstream source archive SHA-256")
    p.add_argument("--openssl-license", type=Path, help="public OpenSSL notice matching the staged provider")
    p.add_argument("--sqlite-provider", type=Path,
                   help="explicit output of build_locked_sqlite.py used to build the SQLite adapter")
    a = p.parse_args()
    if a.catalog_public_key and not re.fullmatch(r"[a-f0-9]{64}", a.catalog_public_key):
        p.error("invalid catalog public key")
    if a.stage_only and a.split_output:
        p.error("--split-output requires a full archive build")
    try:
        commit = source_commit(ROOT, a.source_commit)
    except ValueError as exc:
        p.error(str(exc))
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?", a.version):
        p.error("invalid release version")
    system = platform.system().lower()
    arch = {"arm64": "arm64", "aarch64": "arm64", "x86_64": "amd64"}.get(platform.machine())
    if (system, arch) not in (("darwin", "arm64"), ("linux", "amd64")):
        p.error("release bundles currently target darwin-arm64 and linux-amd64")
    target = f"{system}-{arch}"
    out = a.output.absolute()
    if out.exists():
        p.error(f"will not overwrite {out}")
    llvm = a.llvm_prefix.resolve()
    versions = {name: output(str(llvm / "bin" / name), "--version") for name in LLVM}
    if not all(re.search(r"\bversion 23\.", v) for v in versions.values()):
        p.error("release bundle requires LLVM 23 tools from a single prefix")
    with tempfile.TemporaryDirectory(prefix=".aevix-build-", dir=out.parent) as temp:
        stage = Path(temp) / "root"
        (stage / "bin").mkdir(parents=True)
        native = stage / "libexec" / "aevix"
        llvm_bin = native / "llvm" / "bin"
        for name in CLI:
            args = ["go", "build", "-trimpath"]
            if name == "aevix":
                args.extend(("-ldflags", f"-X main.releaseVersion={a.version}"))
            if name == "aevix-pm":
                ldflags = f"-X main.catalogCompilerVersion={a.version}"
                if a.catalog_public_key:
                    ldflags += f" -X main.officialCatalogKeyHex={a.catalog_public_key}"
                args.extend(("-ldflags", ldflags))
            subprocess.run(args + ["-o", str(stage / "bin" / name), "./cmd/" + name],
                           cwd=ROOT / "tools", env={**os.environ, "CGO_ENABLED": "0"}, check=True)
        entries = [(ROOT / "backend" / "build" / n, native / n, False) for n in NATIVE]
        entries += [(llvm / "bin" / n, llvm_bin / n, False) for n in LLVM]
        lld = "ld64.lld" if system == "darwin" else "ld.lld"
        if (llvm / "bin" / lld).is_file():
            entries.append((llvm / "bin" / lld, llvm_bin / lld, False))
        elif system == "linux":
            p.error("Linux bundle requires ld.lld next to clang")
        elif (llvm / "lib" / "libLTO.dylib").is_file():
            # Apple ld is passed the clang-adjacent LTO library automatically.
            entries.append((llvm / "lib" / "libLTO.dylib",
                            llvm_bin.parent / "lib" / "libLTO.dylib", True))
        libs = relocate(entries, native, llvm, system == "linux")
        if not (stage / "bin" / "aevix").is_file():
            raise RuntimeError("CLI was not built")
        resource = Path(output(str(llvm / "bin" / "clang"), "-print-resource-dir"))
        if not resource.is_dir():
            raise RuntimeError("clang resource directory missing")
        # Runtime libraries and headers belong to the LLVM toolchain, not Apple's SDK.
        shutil.copytree(resource, native / "llvm" / "lib" / "clang" / resource.name)
        shutil.copytree(ROOT / "stdlib", native / "stdlib")
        share = stage / "share" / "aevix"
        copy(ROOT / "examples" / "quick_start.aev", share / "examples" / "quick_start.aev")
        install_metadata = {"schema": 1, "version": a.version, "target": target, "commit": commit}
        try:
            tls = stage_tls_provider(ROOT / "backend" / "build" / "tls", stage,
                                     a.openssl_version, a.openssl_source_sha256, a.openssl_license)
        except (OSError, ValueError) as exc:
            p.error(str(exc))
        if tls is not None:
            install_metadata["tls"] = tls
        try:
            install_metadata["unicode"] = stage_unicode_provider(
                ROOT / "backend" / "vendor" / "utf8proc",
                ROOT / "backend" / "build" / "unicode" / "libaevix-unicode.a", stage)
        except (OSError, ValueError, KeyError) as exc:
            p.error(str(exc))
        try:
            sqlite = stage_sqlite_provider(
                ROOT / "backend" / "build" / "sqlite", a.sqlite_provider,
                ROOT / "packages" / "sqlite" / "src" / "sqlite.aev", stage, target)
        except (OSError, ValueError, KeyError) as exc:
            p.error(str(exc))
        if sqlite is not None:
            install_metadata["sqlite"] = sqlite
        (share / "install.json").write_text(json.dumps(install_metadata, sort_keys=True) + "\n")
        notices = share / "licenses"
        copy(ROOT / "LICENSE", notices / "Aevix.txt")
        for entry in a.license:
            name, eq, path = entry.partition("=")
            if not eq or not re.fullmatch(r"[A-Za-z0-9_.-]+", name) or name in (".", "..", "Aevix.txt"):
                p.error(f"invalid license entry {entry}")
            if (notices / name).exists():
                p.error(f"duplicate license file {name}")
            copy(Path(path), notices / name)
        (share / "bundled-libraries.txt").write_text(
            "\n".join(sorted(lib.name for lib in libs)) + "\n")
        if "LLVM.txt" not in {p.name for p in notices.iterdir()}:
            p.error("supply LLVM notices via --license LLVM.txt=PATH")
        overrides = {}
        for entry in a.license_for:
            name, eq, path = entry.partition("=")
            if (not eq or name in overrides or name not in {library.name for library in libs}
                    or not re.fullmatch(r"[A-Za-z0-9_.-]+", name)):
                p.error(f"invalid or unused dependency notice override {entry}")
            overrides[name] = Path(path)
        for dest_lib, original in sorted(libs.items()):
            if dest_lib.name in overrides:
                copy(overrides[dest_lib.name], notices / (dest_lib.name + ".copyright"))
                continue
            if system != "linux":
                continue
            # Capture the distro copyright files for every packaged ELF library.
            package = ""
            for spelling in dict.fromkeys((str(original), str(original).removeprefix("/usr"))):
                query = subprocess.run(("dpkg-query", "-S", spelling), check=False,
                                       capture_output=True, text=True)
                if query.returncode == 0:
                    package = query.stdout.partition(": ")[0].split(":")[0]
                    break
            if not re.fullmatch(r"[a-z0-9][a-z0-9+.-]+", package):
                raise RuntimeError(f"cannot attribute {original}; supply --license-for {dest_lib.name}=PATH")
            copyright_file = Path("/usr/share/doc") / package / "copyright"
            if not copyright_file.is_file():
                raise RuntimeError(f"missing copyright notice for {package}: {copyright_file}")
            dest = notices / (package + ".copyright")
            if not dest.exists():
                copy(copyright_file, dest)

        if a.stage_only:
            stage.rename(out)
            return
        tmp_archive = Path(temp) / "archive"
        write_archive(tmp_archive, [(path, path.name) for path in sorted(stage.iterdir())])
        archive_digest = digest(tmp_archive)
        if a.split_output is not None:
            emit_split_packages(stage, a.split_output.absolute(), a.version, target, archive_digest)
        # Link rather than overwrite in case a sibling finished while we built.
        os.link(tmp_archive, out)
        with (out.parent / (out.name + ".sha256")).open("x") as sidecar:
            sidecar.write(f"{archive_digest}  {out.name}\n")
        print(out)


if __name__ == "__main__":
    main()
