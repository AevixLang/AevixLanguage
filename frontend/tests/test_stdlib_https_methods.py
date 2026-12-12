"""A native Aevix HTTPS client sends bounded method-specific binary requests."""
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
def test_local_https_methods(tmp_path, mode, flags):
    fixtures = Path(__file__).with_name("stdlib_https_methods")
    shutil.copyfile(fixtures / "request.aev", tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_https_methods"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=str(ROOT / "stdlib"), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "https_methods"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    check = runpy.run_path(str(fixtures / "oracle.py"))["check"]
    openssl = shutil.which("openssl")
    assert openssl, "OpenSSL CLI is required to generate isolated test certificates"
    check(exe, openssl)


@pytest.mark.parametrize(
    "arguments,detail",
    [
        ('0, "https://example.test", "", 100, 8', "expects a method"),
        ('"GET", "https://example.test", "", "", 100, 8', "wrong type"),
        ('2, "https://example.test", "", 42, 100, 8', "wrong type"),
    ],
)
def test_raw_https_args_diagnosed_before_io(tmp_path, arguments, detail):
    source = tmp_path / "main.aev"
    source.write_text(f"let invalid = https_request_raw({arguments});\n", encoding="utf-8")
    result = subprocess.run([CLI, "check", source], capture_output=True, timeout=20)
    assert result.returncode != 0
    assert detail in result.stderr.decode(errors="replace")
