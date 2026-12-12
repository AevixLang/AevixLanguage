"""Check byte text operations against Python, and UTF-8 scalar boundaries."""
import os
from pathlib import Path
import runpy
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))


@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_text_and_utf8_baseline(tmp_path, mode, flags):
    generate = runpy.run_path(str(Path(__file__).with_name("stdlib_text_baseline") / "generate.py"))["generate"]
    (tmp_path / "main.aev").write_text(generate(), encoding="utf-8")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_text_baseline"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=str(ROOT / "stdlib"), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "text_baseline"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    check = subprocess.run([exe], cwd=tmp_path, capture_output=True, timeout=15)
    assert (check.returncode, check.stdout, check.stderr) == (0, b"text baseline ok\n", b"")
