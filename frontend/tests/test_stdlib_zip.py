"""Native conformance against independent Python fixtures."""
import os
from pathlib import Path
import shutil
import subprocess
import stat
import zipfile
import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))


def prepare(p):
    p.mkdir()
    with zipfile.ZipFile(p / "valid.zip", "w") as archive:
        archive.writestr("folder/", b"")
        archive.writestr("folder/raw.bin", b"A\x00\xffz")
        archive.writestr("fixture.txt", b"abc" * 400, compress_type=zipfile.ZIP_DEFLATED)
        archive.comment = b"test comment"
    with zipfile.ZipFile(p / "empty.zip", "w"):
        pass
    with zipfile.ZipFile(p / "path.zip", "w") as archive:
        archive.writestr("folder/../other", b"a")
    with zipfile.ZipFile(p / "link.zip", "w") as archive:
        entry = zipfile.ZipInfo("link")
        entry.create_system = 3
        entry.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(entry, b"elsewhere")
    data = (p / "valid.zip").read_bytes()
    (p / "short.zip").write_bytes(data[:-1])
    mismatch = bytearray(data)
    mismatch[8] = 8
    (p / "mismatch.zip").write_bytes(mismatch)

@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_native_zip(tmp_path, mode, flags):
    prepare(tmp_path / "fixtures")
    shutil.copyfile(Path(__file__).with_name("stdlib_zip") / "vectors.aev", tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_zip"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=str(ROOT / "stdlib"), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "probe"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    check = subprocess.run([exe], cwd=tmp_path, capture_output=True, timeout=10)
    assert (check.returncode, check.stdout, check.stderr) == (0, b"zip ok\n", b"")
