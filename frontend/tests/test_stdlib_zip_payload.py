"""ZIP Store and Deflate payloads checked against Python zipfile."""
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))


@pytest.mark.skipif(os.name == "nt", reason="POSIX zlib provider")
@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_native_zip_payload(tmp_path, mode, flags):
    sibling = Path(__file__).with_name("test_stdlib_zip.py")
    runpy.run_path(str(sibling))["prepare"](tmp_path / "fixtures")
    valid = tmp_path / "fixtures" / "valid.zip"
    data = bytearray(valid.read_bytes())
    with zipfile.ZipFile(valid) as bundle:
        member = bundle.getinfo("folder/raw.bin")
        start = member.header_offset
        name_size = int.from_bytes(data[start + 26:start + 28], "little")
        extra_size = int.from_bytes(data[start + 28:start + 30], "little")
    data[start + 30 + name_size + extra_size] ^= 1
    (valid.parent / "bad-content.zip").write_bytes(data)
    fixture = Path(__file__).with_name("stdlib_zip") / "payload.aev"
    shutil.copyfile(fixture, tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_zip_payload"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=str(ROOT / "stdlib"), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "zip_probe"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    check = subprocess.run([exe], cwd=tmp_path, capture_output=True, timeout=10)
    assert (check.returncode, check.stdout, check.stderr) == (0, b"zip payload ok\n", b"")
