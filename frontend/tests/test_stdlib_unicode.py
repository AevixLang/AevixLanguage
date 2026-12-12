"""Aevix ABI tests; the versioned Unicode corpus is an external offline test."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))
FIXTURE = Path(__file__).with_name("stdlib_unicode") / "main.aev"


@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_stdlib_unicode(tmp_path, mode, flags):
    shutil.copyfile(FIXTURE, tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_unicode"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    if "AEVIX_TEST_USE_INSTALLED_STDLIB" not in env:
        env["AEVIX_STDLIB"] = str(ROOT / "stdlib")
    else:
        env.pop("AEVIX_STDLIB", None)
    exe = tmp_path / "stdlib_unicode"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe], cwd=tmp_path, env=env,
        capture_output=True, timeout=90,
    )
    assert build.returncode == 0, (build.stdout + build.stderr).decode(errors="replace")
    check = subprocess.run([exe], cwd=tmp_path, capture_output=True, timeout=15)
    assert (check.returncode, check.stdout, check.stderr) == (0, b"unicode integration ok\n", b"")
