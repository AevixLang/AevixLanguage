"""Check bounded USTAR inspection against Python tarfile fixtures."""
import io
import os
from pathlib import Path
import shutil
import subprocess
import tarfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))


def write_fixtures(root):
    root.mkdir()

    def create(label, entries):
        with tarfile.open(root / (label + ".tar"), "w", format=tarfile.USTAR_FORMAT) as pack:
            for name, kind, data in entries:
                entry = tarfile.TarInfo(name)
                entry.type = kind
                if kind == tarfile.SYMTYPE:
                    entry.linkname = "outside"
                else:
                    entry.size = len(data)
                pack.addfile(entry, io.BytesIO(data))

    create("valid", [("sub", tarfile.DIRTYPE, b""), ("sub/value", tarfile.REGTYPE, b"A\x00\xffz"),
                     ("x" * 90 + "/" + "y" * 90, tarfile.REGTYPE, b"")])
    create("dotdot", [("else/../outer", tarfile.REGTYPE, b"")])
    create("absolute", [("/absolute", tarfile.REGTYPE, b"")])
    create("link", [("internal", tarfile.SYMTYPE, b"")])
    data = (root / "valid.tar").read_bytes()
    bad = bytearray(data)
    bad[0] ^= 1
    (root / "bad_checksum.tar").write_bytes(bad)
    (root / "truncated.tar").write_bytes(data[:513])
    (root / "single_zero.tar").write_bytes(bytes(512))
    (root / "bad_trailer.tar").write_bytes(bytes(512) + bytes([1]) + bytes(511))


@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_bounded_ustar(tmp_path, mode, flags):
    write_fixtures(tmp_path / "fixtures")
    shutil.copyfile(Path(__file__).with_name("stdlib_tar") / "inspect.aev", tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_tar"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=str(ROOT / "stdlib"), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "tar_probe"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    check = subprocess.run([exe], cwd=tmp_path, capture_output=True, timeout=10)
    assert (check.returncode, check.stdout, check.stderr) == (0, b"tar ok\n", b"")
