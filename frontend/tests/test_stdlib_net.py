"""The typed Aevix API exchanges exact bytes on both local TCP families."""

import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))


@pytest.mark.skipif(os.name == "nt", reason="POSIX TCP")
@pytest.mark.parametrize("source,expected", [
    ("loopback.aev", b"IPv4 3\nIPv6 3\n"),
    ("readiness.aev", b"tcp readiness ok\n"),
])
@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_stdlib_tcp_loopback(tmp_path, mode, flags, source, expected):
    shutil.copyfile(Path(__file__).with_name("stdlib_net") / source, tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_net"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=str(ROOT / "stdlib"), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "net_check"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    check = subprocess.run([exe], cwd=tmp_path, capture_output=True, timeout=10)
    assert (check.returncode, check.stdout, check.stderr) == (0, expected, b"")


def test_tcp_builtin_arity_and_types(tmp_path):
    p = tmp_path / "invalid.aev"
    p.write_text('print net_tcp_close_raw(1);\nprint net_tcp_send_raw(1, 2, 60);\n'
                 'print net_tcp_wait_ready_raw(1, 0);\nprint net_tcp_wait_ready_raw("x");\n', encoding="utf-8")
    checked = subprocess.run([CLI, "check", p], capture_output=True, timeout=30)
    assert checked.returncode != 0
    assert b"net_tcp_close_raw() expects 2 argument(s)" in checked.stderr
    assert b"net_tcp_send_raw() received an argument of the wrong type" in checked.stderr
    assert b"net_tcp_wait_ready_raw() received an argument of the wrong type" in checked.stderr
    assert b"net_tcp_wait_ready_raw() expects 2 argument(s)" in checked.stderr


@pytest.mark.skipif(os.name == "nt", reason="POSIX TCP")
def test_independent_native_tcp_owners(tmp_path):
    fixture = Path(__file__).with_name("stdlib_net") / "owners.c"
    target = tmp_path / "tcp_owners"
    cc = os.environ.get("CC", "cc")
    native = ROOT / "backend" / "src"
    build = subprocess.run(
        [cc, "-Wall", "-Wextra", "-Werror", "-pthread", "-O2",
         "-I", native, fixture, "-o", target],
        capture_output=True, timeout=30,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    check = subprocess.run([target], capture_output=True, timeout=20)
    assert (check.returncode, check.stdout, check.stderr) == (
        0, b"PASS 800 loopback sessions with 8 independent socket owners\n", b"",
    )


@pytest.mark.skipif(os.name == "nt", reason="POSIX TCP")
def test_native_readiness_snapshot(tmp_path):
    fixture = Path(__file__).with_name("stdlib_net") / "readiness.c"
    target = tmp_path / "tcp_readiness"
    cc = os.environ.get("CC", "cc")
    native = ROOT / "backend" / "src"
    build = subprocess.run(
        [cc, "-std=c17", "-Wall", "-Wextra", "-Werror", "-pthread", "-O2",
         "-I", native, fixture, "-o", target],
        capture_output=True, timeout=30,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    check = subprocess.run([target], capture_output=True, timeout=10)
    assert (check.returncode, check.stdout, check.stderr) == (
        0, b"PASS bounded readiness: ordered zero-poll, readable EOF, EINTR deadline, guarded reuse and independent owner\n", b"",
    )
