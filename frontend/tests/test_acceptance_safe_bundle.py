"""Independently verify the Aevix ZIP CLI with Python zipfile/hashlib."""
from pathlib import Path
import hashlib
import io
import os
import shutil
import subprocess
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "examples" / "aevix-safe-bundle"
CLI = str(Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix")).expanduser().resolve())
STDLIB = str((ROOT / "stdlib").resolve())


@pytest.fixture(scope="module", params=[("debug", ()), ("release", ()), ("release", ("--sos",))])
def bundle(tmp_path_factory, request):
    mode, flags = request.param
    project = tmp_path_factory.mktemp("aevix_bundle")
    for filename in ("main.aev", "aevix.toml"):
        shutil.copyfile(HERE / filename, project / filename)
    env = dict(os.environ, AEVIX_STDLIB=STDLIB, AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = project / "safe-bundle"
    proc = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", str(exe)], cwd=project, env=env,
        capture_output=True, timeout=90,
    )
    assert proc.returncode == 0, proc.stderr.decode(errors="replace")
    return exe


def command(bundle, path, *args):
    return subprocess.run([bundle, *args], cwd=path, capture_output=True, timeout=15)


def test_round_trip_two_files(bundle, tmp_path):
    payload = bytes(range(256)) * 31 + b"\x00\n\xff\r"
    origin = tmp_path / "source.bin"
    note = tmp_path / "empty.txt"
    origin.write_bytes(payload)
    note.write_bytes(b"")
    pack = command(bundle, tmp_path, "pack", "payload.bin", origin, "empty.txt", note)
    assert pack.returncode == 0, pack.stderr
    digest = hashlib.sha256(pack.stdout).hexdigest()
    assert pack.stderr == digest.encode("ascii") + b"\n"
    with zipfile.ZipFile(io.BytesIO(pack.stdout)) as reference:
        assert reference.namelist() == ["payload.bin", "empty.txt"]
        assert reference.read("payload.bin") == payload
        assert reference.read("empty.txt") == b""
    zipped = tmp_path / "bundle.zip"
    zipped.write_bytes(pack.stdout)

    restore = command(bundle, tmp_path, "restore", digest, zipped, tmp_path, "restored")
    assert restore.returncode == 0, restore.stderr
    assert restore.stdout == f"restored 2 members, {len(payload)} bytes\n".encode()
    assert restore.stderr == b""
    result = tmp_path / "restored"
    assert (result / "payload.bin").read_bytes() == payload
    assert (result / "empty.txt").read_bytes() == b""

    (result / "payload.bin").write_bytes(b"do not replace")
    before = set(p.name for p in tmp_path.iterdir())
    refused = command(bundle, tmp_path, "restore", digest, zipped, tmp_path, "restored")
    assert refused.returncode == 5
    assert refused.stdout == b""
    assert refused.stderr == b"destination already exists; nothing replaced\n"
    assert (result / "payload.bin").read_bytes() == b"do not replace"
    assert set(p.name for p in tmp_path.iterdir()) == before

    zipped.write_bytes(pack.stdout[:-1] + bytes([pack.stdout[-1] ^ 1]))
    refused = command(bundle, tmp_path, "restore", digest, zipped, tmp_path, "tampered")
    assert refused.returncode == 4
    assert refused.stdout == b""
    assert refused.stderr == b"SHA-256 mismatch; nothing restored\n"
    assert not (tmp_path / "tampered").exists()
    assert set(p.name for p in tmp_path.iterdir()) == before


def test_invalid_arguments_and_bounds(bundle, tmp_path):
    source = tmp_path / "input.bin"
    source.write_bytes(b"one")
    for arguments in (
        ("pack", "../escape", source),
        ("pack", "x/y", source),
        ("pack", "x", source, "x", source),
        ("restore", "zz" * 32, source, tmp_path, "valid"),
        ("restore", "00" * 32, source, tmp_path, ".."),
    ):
        result = command(bundle, tmp_path, *arguments)
        assert result.returncode == 2, result.stderr
        assert result.stdout == b""
    source.write_bytes(bytes(1024 * 1024 + 1))
    result = command(bundle, tmp_path, "pack", "large.bin", source)
    assert result.returncode == 3, result.stderr
    assert result.stdout == b""
    assert result.stderr == b"cannot read input 1 within byte limit\n"


def test_even_matching_sha_does_not_allow_unsafe_paths(bundle, tmp_path):
    disk = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(disk, "w", compression=zipfile.ZIP_STORED) as zipped:
        zipped.writestr("../escaped", b"wrong")
    digest = hashlib.sha256(disk.read_bytes()).hexdigest()
    result = command(bundle, tmp_path, "restore", digest, disk, tmp_path, "target")
    assert result.returncode == 3
    assert result.stdout == b""
    assert result.stderr.startswith(b"ZIP rejected or restore failed at archive byte ")
    assert not (tmp_path / "target").exists()
    assert not (tmp_path / "escaped").exists()
    assert list(tmp_path.iterdir()) == [disk]
