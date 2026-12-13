"""A native Aevix HTTP socket server exchanges requests with Python."""

import os
from pathlib import Path
import runpy
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))


@pytest.mark.skipif(os.name == "nt", reason="POSIX loopback TCP")
@pytest.mark.parametrize("fixture,harness", [
    ("exchange.aev", "check_http_io.py"),
    ("persistent_reader.aev", "check_persistent_reader.py"),
    ("persistent_exchange.aev", "check_persistent_exchange.py"),
])
@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_local_http_exchange(tmp_path, mode, flags, fixture, harness):
    fixtures = Path(__file__).with_name("stdlib_http")
    shutil.copyfile(fixtures / fixture, tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_http_exchange"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=str(ROOT / "stdlib"), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "http_probe"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    check = runpy.run_path(str(fixtures / harness))["check"]
    check(exe)
