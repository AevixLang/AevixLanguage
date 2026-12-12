"""Aevix names coexist with POSIX socket calls and keep their own behavior."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))


@pytest.mark.skipif(os.name == "nt", reason="POSIX loopback TCP")
@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_native_symbol_isolation(tmp_path, mode, flags):
    shutil.copyfile(Path(__file__).with_name("stdlib_net") / "native_names.aev", tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "native_name_isolation"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=str(ROOT / "stdlib"), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "names_probe"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    check = subprocess.run([exe], cwd=tmp_path, capture_output=True, timeout=10)
    assert (check.returncode, check.stdout, check.stderr) == (
        0, b"native symbol isolation ok\n", b"",
    )
