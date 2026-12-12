"""CSV records are independent of stream chunking and total input length."""

import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))


@pytest.mark.parametrize("fixture,mode,flags", [
    ("boundaries", "debug", ()),
    ("boundaries", "release", ()),
    ("boundaries", "release", ("--sos",)),
    ("large_file", "release", ()),
])
def test_stdlib_csv_stream(tmp_path, fixture, mode, flags):
    shutil.copyfile(Path(__file__).with_name("stdlib_csv_stream") / f"{fixture}.aev", tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_csv_stream"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=str(ROOT / "stdlib"), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    if fixture == "large_file":
        data = tmp_path / "large.csv"
        data.write_bytes(b"1234567890,abcdef\r\n" * 70_000)
        assert data.stat().st_size > 1024 * 1024
        args, want = [data], b"70000\n"
    else:
        args, want = [], b"EOF\n" * 27
    exe = tmp_path / "csv_stream_check"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    check = subprocess.run([exe, *args], cwd=tmp_path, capture_output=True, timeout=30)
    assert (check.returncode, check.stdout, check.stderr) == (0, want, b"")
