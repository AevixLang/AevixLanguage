"""A real Aevix terminal session, with choices and persistent state."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))


@pytest.mark.skipif(os.name == "nt", reason="POSIX pty")
def test_play_save_reject_corrupt_save_and_quit(tmp_path):
    import pty
    import select
    import termios

    project = tmp_path / "dungeon"
    shutil.copytree(ROOT / "examples/aevix-dungeon", project)
    tests = subprocess.run([CLI, "test"], cwd=project, capture_output=True, timeout=30)
    assert tests.returncode == 0, tests.stderr.decode(errors="replace")
    compiled = subprocess.run([CLI, "build", "-o", "dungeon"], cwd=project, capture_output=True, timeout=30)
    assert compiled.returncode == 0, compiled.stderr.decode(errors="replace")
    master, slave = pty.openpty()
    before = termios.tcgetattr(slave)
    run = subprocess.Popen([project / "dungeon"], cwd=project, stdin=slave, stdout=slave, stderr=slave)
    captured = b""

    def receive(text):
        nonlocal captured
        until = time.monotonic() + 5
        while text not in captured and time.monotonic() < until:
            if select.select([master], [], [], .1)[0]:
                captured += os.read(master, 8192)
        assert text in captured, (text, captured)
        captured = captured.split(text, 1)[1]

    try:
        receive(b"Room 1 HP 12 Enemy 6 Potions 1\r\n")
        os.write(master, b"a")
        receive(b"Room 1 HP 10 Enemy 3 Potions 1\r\n")
        os.write(master, b"a\x1b[C")
        receive(b"Room 2 HP 10 Enemy 9 Potions 1\r\n")

        os.write(master, b"s")
        receive(b"Saved.\r\n")
        saved = project / "dungeon-save.json"
        previous = saved.read_bytes()
        assert b'"room":2' in previous and b'"hp":10' in previous
        os.write(master, b"al")
        receive(b"Room 2 HP 8 Enemy 6 Potions 1\r\n")
        receive(b"Loaded.\r\nRoom 2 HP 10 Enemy 9 Potions 1\r\n")
        assert saved.read_bytes() == previous

        saved.write_bytes(b'{"version":1,"room":2,"hp":999}')
        corrupt = saved.read_bytes()
        os.write(master, b"l")
        receive(b"Save rejected. State unchanged.\r\nRoom 2 HP 10 Enemy 9 Potions 1\r\n")
        assert saved.read_bytes() == corrupt
        os.write(master, b"q")
        assert run.wait(timeout=5) == 0
        after = termios.tcgetattr(slave)
        transient = getattr(termios, "PENDIN", 0x20000000 if sys.platform == "darwin" else 0)
        after[3] &= ~transient
        before[3] &= ~transient
        assert after == before
    finally:
        if run.poll() is None:
            run.kill()
            run.wait(timeout=5)
        os.close(slave)
        os.close(master)
