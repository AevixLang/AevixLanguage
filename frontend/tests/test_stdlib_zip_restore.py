"""Install ZIP files via the real Aevix API and verify the resulting tree."""
import os
from pathlib import Path
import runpy
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))
FIXTURES = Path(__file__).with_name("stdlib_zip")


@pytest.mark.skipif(os.name == "nt", reason="POSIX descriptor-relative atomic publication and zlib")
@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_restore_zip(tmp_path, mode, flags):
    shutil.copyfile(FIXTURES / "restore.aev", tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_zip_restore"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=str(ROOT / "stdlib"), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "zip_restore"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    runpy.run_path(str(FIXTURES / "check_restore.py"))["check"](exe, tmp_path)
