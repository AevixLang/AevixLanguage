"""Historical TZif reader: binary fixtures and expected results are offline."""
import os
from pathlib import Path
import runpy
import shutil
import struct
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))
VECTORS = Path(__file__).with_name("stdlib_tzif")
CASES = runpy.run_path(str(VECTORS / "fixtures.py"))["cases"]


@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_tzif_parsing_and_historical_search(tmp_path, mode, flags):
    shutil.copyfile(VECTORS / "probe.aev", tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_tzif"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=str(ROOT / "stdlib"), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "tzif_probe"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")

    for name, data, cases in CASES():
        (tmp_path / "fixture.tzif").write_bytes(data)
        for seconds, expected in cases:
            (tmp_path / "query").write_bytes(struct.pack(">q", seconds))
            process = subprocess.run(
                [exe, "fixture.tzif", "query"], cwd=tmp_path, capture_output=True, timeout=10,
            )
            if isinstance(expected, str):
                wanted = (30, (expected + "\n").encode(), b"")
            else:
                offset, daylight, designation = expected
                wanted = (0, f"{offset}\n{str(daylight).lower()}\n{designation}\n".encode(), b"")
            assert (process.returncode, process.stdout, process.stderr) == wanted, (name, seconds)
