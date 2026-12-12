"""Aevix fixture oracle: byte boundaries, typed branch, exit codes, stderr separation."""
from pathlib import Path
import os
import shutil
import subprocess

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CLI = str(Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix")).expanduser().resolve())
STDLIB = str((ROOT / "stdlib").resolve())


def build(tmp_path, name, mode, flags):
    shutil.copyfile(HERE / "stdlib_testing" / name, tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_testing"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=STDLIB, AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "testing_check"
    result = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", str(exe)], cwd=tmp_path, env=env,
        capture_output=True, timeout=90,
    )
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    return exe


@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_failure_tally(tmp_path, mode, flags):
    exe = build(tmp_path, "checks.aev", mode, flags)
    result = subprocess.run([exe], capture_output=True, timeout=10)
    assert result.returncode == 1, (result.stdout, result.stderr)
    assert result.stdout == b"test-data\n"
    assert result.stderr.splitlines() == [
        b'ERROR source="reader unsuccessful" msg="expected Ok, got Err"',
        b'ERROR source="unexpected success" msg="expected Err, got Ok"',
        b'ERROR source="spoof\\nERROR\\t" msg="condition is false"',
        b'ERROR source="different byte" msg="byte 1: expected 254, got 255 (lengths 2/2)"',
        b'ERROR source="prefix" msg="length: expected 1, got 2; matching prefix 1"',
        b'INFO source="test summary" msg="passed=1 failed=0"',
        b'ERROR source="test summary" msg="passed=4 failed=5"',
    ]


@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_success_and_stderr_failure(tmp_path, mode, flags):
    exe = build(tmp_path, "clean.aev", mode, flags)
    result = subprocess.run([exe], capture_output=True, timeout=10)
    assert (result.returncode, result.stdout, result.stderr) == (
        0, b"", b'INFO source="test summary" msg="passed=1 failed=0"\n',
    )
    read_only = tmp_path / "read_only"
    read_only.write_bytes(b"untouched")
    with read_only.open("rb") as sink:
        result = subprocess.run([exe], stdout=subprocess.PIPE, stderr=sink, timeout=10)
    assert (result.returncode, result.stdout) == (2, b"")
    assert read_only.read_bytes() == b"untouched"
