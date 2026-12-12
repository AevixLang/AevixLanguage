"""Subprocesses run directly and return bounded, separate byte streams."""

import os
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))
pytestmark = pytest.mark.skipif(os.name == "nt", reason="POSIX subprocess runtime")

SOURCE = '''
import "std:process" as process;
let direct = process.run("/usr/bin/printf", ["%s", "literal ; $value *"], 2000, 100);
assert(direct.state == process.ProcessState.Exited);
assert(direct.detail == 0 && direct.stderr == "");
print direct.stdout;
let timeout = process.run("/bin/sleep", ["4"], 70, 32);
assert(timeout.state == process.ProcessState.TimedOut);
let limited = process.run("/usr/bin/printf", ["abcdef"], 2000, 3);
assert(limited.state == process.ProcessState.OutputLimit);
print limited.stdout;
let missing = process.run("/dev/null/not-an-executable", [], 2000, 32);
assert(missing.state == process.ProcessState.SpawnFailed && missing.detail != 0);
let invalid = process.run("printf", [], 2000, 32);
assert(invalid.state == process.ProcessState.InvalidArgument);
let child_error = process.run("/bin/ls", ["/dev/null/not-an-entry"], 2000, 512);
assert(child_error.state == process.ProcessState.Exited && child_error.detail != 0);
assert(child_error.stdout == "" && len(child_error.stderr) > 0);
print "done";
'''


def test_process_api_literal_argv_deadline_and_bounds(tmp_path):
    (tmp_path / "main.aev").write_text(SOURCE, encoding="utf-8")
    (tmp_path / "aevix.toml").write_text('[build]\nentry = "main.aev"\n', encoding="utf-8")
    run = subprocess.run([CLI, "run"], cwd=tmp_path, capture_output=True, timeout=30)
    assert run.returncode == 0, (run.stdout, run.stderr)
    assert run.stdout == b"literal ; $value *\nabc\ndone\n"
