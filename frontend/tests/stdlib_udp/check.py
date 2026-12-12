"""Loopback Aevix UDP verification; no Internet or external listener."""
from pathlib import Path
import subprocess
import sys


def check(program):
    run = subprocess.run([program], capture_output=True, timeout=15)
    assert (run.returncode, run.stdout, run.stderr) == (0, b"udp loopback ok\n", b""), run


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
