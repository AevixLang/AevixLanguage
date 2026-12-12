"""The explicit stream reader shares one byte/EOF/error contract."""

import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))


@pytest.mark.parametrize("case", ["reader", "writer"])
@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_stdlib_stream(tmp_path, case, mode, flags):
    shutil.copyfile(Path(__file__).with_name("stdlib_stream") / f"{case}.aev", tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_stream"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    fixture = tmp_path / "bytes with spaces.bin"
    expected = b"end\nend\nempty\n" if case == "reader" else b"copy ok\n"
    if case == "reader":
        fixture.write_bytes(b"A\x00B")
    env = dict(os.environ, AEVIX_STDLIB=str(ROOT / "stdlib"), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "stream_check"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    check = subprocess.run([exe, fixture], cwd=tmp_path, capture_output=True, timeout=20)
    assert (check.returncode, check.stdout, check.stderr) == (0, expected, b"")
    assert fixture.read_bytes() == b"A\x00B"
