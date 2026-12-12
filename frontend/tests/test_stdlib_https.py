"""A native Aevix HTTPS client verifies its configured trust and bounds."""
import os
from pathlib import Path
import runpy
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))


@pytest.mark.skipif(os.name == "nt", reason="POSIX system TLS adapter")
@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_local_https_verified_client(tmp_path, mode, flags):
    fixtures = Path(__file__).with_name("stdlib_https")
    shutil.copyfile(fixtures / "get.aev", tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_https"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=str(ROOT / "stdlib"), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "https_probe"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    check = runpy.run_path(str(fixtures / "check.py"))["check"]
    openssl = shutil.which("openssl")
    assert openssl, "OpenSSL CLI is required to generate isolated test certificates"
    check(exe, openssl)
