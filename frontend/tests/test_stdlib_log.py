"""Native Aevix fixtures, checked against an independent byte-exact oracle."""
from pathlib import Path
import os
import shutil
import subprocess

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CLI = str(Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix")).expanduser().resolve())
STDLIB = str((ROOT / "stdlib").resolve())


def format_field(field):
    escapes = {9: b"\\t", 10: b"\\n", 13: b"\\r", 34: b'\\"', 92: b"\\\\"}
    return b'"' + b"".join(
        escapes.get(b, bytes([b]) if 32 <= b <= 126 else f"\\x{b:02X}".encode("ascii"))
        for b in field
    ) + b'"'


def line(level, source, message):
    return level + b" source=" + format_field(source) + b" msg=" + format_field(message)


def build(tmp_path, filename, mode, flags):
    shutil.copyfile(HERE / "stdlib_log" / filename, tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_log"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=STDLIB, AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "log_check"
    result = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", str(exe)], cwd=tmp_path, env=env,
        capture_output=True, timeout=90,
    )
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    return exe


@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_records(tmp_path, mode, flags):
    exe = build(tmp_path, "records.aev", mode, flags)
    result = subprocess.run([exe], capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert result.stdout == line(b"INFO", b"formatter", b"does not write")
    expected = [
        line(b"INFO", b"service", b"started"),
        line(b"TRACE", b"", b""),
        line(b"DEBUG", b'source\r\nquote"', bytes(range(256))),
        line(b"WARN", b"scheduler", b"late"),
        line(b"ERROR", b"worker", b"stopped"),
        line(b"INFO", b"", bytes(4096)),
    ]
    assert result.stderr == b"\n".join(expected) + b"\n"
    assert result.stderr.count(b"\n") == len(expected)
    assert all(b == 10 or 32 <= b <= 126 for b in result.stderr)


@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_stderr_failure(tmp_path, mode, flags):
    exe = build(tmp_path, "stderr_failure.aev", mode, flags)
    read_only = tmp_path / "read_only"
    read_only.write_bytes(b"untouched")
    with read_only.open("rb") as sink:
        result = subprocess.run([exe], stdout=subprocess.PIPE, stderr=sink, timeout=10)
    assert result.returncode == 0
    assert result.stdout == b"write-failed\n"
    assert read_only.read_bytes() == b"untouched"
