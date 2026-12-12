"""Split-phase std:process and unchanged capture against local child programs."""
import os
from pathlib import Path
import platform
import shlex
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))
STDLIB = Path(os.environ.get("AEVIX_STDLIB", ROOT / "stdlib"))
FIXTURES = Path(__file__).with_name("stdlib_process_child")
CC = shlex.split(os.environ.get("CC", "cc"))


def supports_safe_spawn():
    if platform.system() == "Darwin":
        return True
    if platform.system() == "Linux":
        try:
            name, version = os.confstr("CS_GNU_LIBC_VERSION").split()
            return name == "glibc" and tuple(map(int, version.split(".")[:2])) >= (2, 34)
        except (AttributeError, OSError, TypeError, ValueError):
            return False
    return False


pytestmark = pytest.mark.skipif(not supports_safe_spawn(), reason="requires descriptor-safe POSIX spawn")


def test_managed_process_c_fixture(tmp_path):
    fixture = tmp_path / "child-fixture"
    subprocess.run(
        [*CC, "-std=c11", "-O1", "-Wall", "-Wextra", "-Werror", "-pedantic", "-pthread",
         "-I", ROOT / "backend" / "src", FIXTURES / "fixture.c", "-o", fixture],
        check=True, timeout=30,
    )
    proc = subprocess.run([fixture], cwd=tmp_path, capture_output=True, timeout=15)
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, b"managed child fixture OK\n", b"")


@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_managed_process_native(tmp_path, mode, flags):
    helper = tmp_path / "child-helper"
    subprocess.run(
        [*CC, "-std=c11", "-O1", "-Wall", "-Wextra", "-Werror", "-pedantic",
         FIXTURES / "child.c", "-o", helper], check=True, timeout=30,
    )
    shutil.copyfile(FIXTURES / "native.aev", tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text('[build]\nentry = "main.aev"\n', encoding="utf-8")
    env = dict(os.environ, AEVIX_STDLIB=str(STDLIB), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    executable = tmp_path / "process-test"
    built = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", executable],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert built.returncode == 0, (built.stdout, built.stderr)
    run = subprocess.run([executable], cwd=tmp_path, capture_output=True, timeout=15)
    assert (run.returncode, run.stdout, run.stderr) == (0, b"managed process ok\n", b"")
