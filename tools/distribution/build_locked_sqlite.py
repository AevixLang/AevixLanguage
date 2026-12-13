#!/usr/bin/env python3
"""Build a native static SQLite provider from upstream-pinned amalgamation bytes."""

import argparse
import hashlib
import io
import json
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import sys
import zipfile


HERE = Path(__file__).resolve().parent
LOCK = HERE / "sqlite-source.lock.json"
ARCHIVE_LIMIT = 8 << 20
SOURCE_LIMIT = 16 << 20
HEADER_LIMIT = 2 << 20
SOURCE_KEYS = {
    "schema", "version", "year", "archive", "archive_sha3_256",
    "amalgamation_sha3_256", "source_id",
}


def source_lock(path=LOCK):
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or doc.keys() != SOURCE_KEYS or type(doc["schema"]) is not int or doc["schema"] != 1:
        raise ValueError("invalid SQLite source lock schema")
    version = doc["version"]
    if not isinstance(version, str) or not re.fullmatch(r"[3-9]\.[0-9]{1,2}\.[0-9]{1,2}", version):
        raise ValueError("invalid SQLite version")
    major, minor, patch = (int(field) for field in version.split("."))
    archive = f"sqlite-amalgamation-{major:1d}{minor:02d}{patch:02d}00.zip"
    if doc["archive"] != archive or type(doc["year"]) is not int or not 2000 <= doc["year"] <= 9999:
        raise ValueError("SQLite archive or release year does not match the lock")
    for field in ("archive_sha3_256", "amalgamation_sha3_256"):
        if not isinstance(doc[field], str) or not re.fullmatch(r"[0-9a-f]{64}", doc[field]):
            raise ValueError(f"invalid SQLite {field}")
    source_id = doc["source_id"]
    if not isinstance(source_id, str) or not re.fullmatch(
        rf"{doc['year']}-[0-9]{{2}}-[0-9]{{2}} [0-9]{{2}}:[0-9]{{2}}:[0-9]{{2}} [0-9a-f]{{64}}", source_id
    ):
        raise ValueError("invalid SQLite source ID")
    return doc


def exact_member(archive, name, limit):
    members = [item for item in archive.infolist() if item.filename == name]
    if len(members) != 1:
        raise ValueError(f"expected exactly one SQLite member: {name}")
    member = members[0]
    mode = stat.S_IFMT(member.external_attr >> 16)
    if member.is_dir() or mode not in (0, stat.S_IFREG) or not 1 <= member.file_size <= limit:
        raise ValueError(f"invalid SQLite member: {name}")
    with archive.open(member) as input_file:
        payload = input_file.read(limit + 1)
    if len(payload) > limit or len(payload) != member.file_size:
        raise ValueError(f"SQLite member size changed: {name}")
    return payload


def pinned_sources(path, lock):
    with path.open("rb") as stream:
        raw = stream.read(ARCHIVE_LIMIT + 1)
    if len(raw) > ARCHIVE_LIMIT or hashlib.sha3_256(raw).hexdigest() != lock["archive_sha3_256"]:
        raise ValueError("SQLite archive violates the committed SHA3-256 pin")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        root = Path(lock["archive"]).stem
        c = exact_member(archive, f"{root}/sqlite3.c", SOURCE_LIMIT)
        h = exact_member(archive, f"{root}/sqlite3.h", HEADER_LIMIT)
    if hashlib.sha3_256(c).hexdigest() != lock["amalgamation_sha3_256"]:
        raise ValueError("SQLite amalgamation violates the committed SHA3-256 pin")
    for macro, value in (("SQLITE_VERSION", lock["version"]), ("SQLITE_SOURCE_ID", lock["source_id"])):
        if not re.search(rb'^#define\s+' + macro.encode("ascii") + rb'\s+"' + re.escape(value.encode("ascii"))
                         + rb'"\s*$', h, flags=re.MULTILINE):
            raise ValueError(f"verified SQLite header has an unexpected {macro}")
    return c, h


def build(output, mirror):
    if not output.is_absolute():
        raise ValueError("SQLite output directory must be absolute")
    target = (platform.system(), platform.machine())
    if target not in {("Darwin", "arm64"), ("Linux", "x86_64")}:
        raise ValueError("SQLite builder requires native macOS ARM64 or Linux x86_64")
    lock = source_lock()
    output.mkdir(mode=0o700, exist_ok=False)
    archive = output / lock["archive"]
    if mirror is not None:
        if not mirror.is_file() or mirror.is_symlink() or mirror.stat().st_size > ARCHIVE_LIMIT:
            raise ValueError("local SQLite source archive must be a bounded regular file")
        shutil.copyfile(mirror, archive)
    else:
        address = f"https://sqlite.org/{lock['year']}/{lock['archive']}"
        subprocess.run(["/usr/bin/curl", "--fail", "--silent", "--show-error", "--location",
                        "--proto", "=https", "--proto-redir", "=https", "--connect-timeout", "15",
                        "--max-time", "180", "--max-filesize", str(ARCHIVE_LIMIT),
                        "--output", archive, address], check=True)

    source, header = pinned_sources(archive, lock)
    include = output / "prefix" / "include"
    library = output / "prefix" / "lib"
    include.mkdir(parents=True)
    library.mkdir()
    (include / "sqlite3.h").write_bytes(header)
    (output / "sqlite3.c").write_bytes(source)
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "TZ": "UTC", "ZERO_AR_DATE": "1"}
    cc = "/usr/bin/clang" if target[0] == "Darwin" else "/usr/bin/cc"
    obj = output / "sqlite3.o"
    artifact = library / "libsqlite3.a"
    subprocess.run([cc, "-O2", "-fPIC", "-pthread", "-DSQLITE_OMIT_LOAD_EXTENSION=1",
                    "-DSQLITE_THREADSAFE=1", "-DSQLITE_DQS=0", "-DSQLITE_USE_URI=0",
                    "-c", "sqlite3.c", "-o", str(obj)], cwd=output, env=env, check=True)
    subprocess.run(["/usr/bin/ar", "rcs", artifact, obj], cwd=output, env=env, check=True)
    with artifact.open("rb") as stream:
        if stream.read(8) != b"!<arch>\n":
            raise ValueError("unexpected SQLite provider archive format")
    with artifact.open("rb") as stream:
        static_sha256 = hashlib.file_digest(stream, "sha256").hexdigest()
    proof = dict(lock, target=f"{target[0]}-{target[1]}", static_sha256=static_sha256)
    (output / "provider.json").write_text(json.dumps(proof, indent=2, sort_keys=True) + "\n")
    print(output / "prefix")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--archive", type=Path, help="ordinary local copy of the exact pinned archive")
    args = parser.parse_args()
    try:
        build(args.output, args.archive)
    except (OSError, ValueError, zipfile.BadZipFile, subprocess.CalledProcessError) as error:
        print(f"SQLite provider build failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
