"""Opt-in SQLite is linked only when a source module calls its provider."""
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))

@pytest.mark.skipif(os.environ.get("AEVIX_TEST_SQLITE") != "1", reason="optional SQLite provider")
@pytest.mark.parametrize("flags", [
    ["--mode", "debug"], ["--mode", "release"], ["--mode", "release", "--sos"],
])
def test_sqlite_native_roundtrip(tmp_path, flags):
    pkg = ROOT / "packages" / "sqlite"
    shutil.copyfile(pkg / "src" / "sqlite.aev", tmp_path / "sqlite.aev")
    shutil.copyfile(pkg / "examples" / "roundtrip.aev", tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text('[build]\nentry = "main.aev"\n', encoding="utf-8")
    exe = tmp_path / "roundtrip"
    result = subprocess.run([CLI, "build", *flags, "-o", exe], cwd=tmp_path, capture_output=True, timeout=90)
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    db = tmp_path / "note.db"
    run = subprocess.run([exe, db], cwd=tmp_path, capture_output=True, timeout=10)
    assert (run.returncode, run.stdout, run.stderr) == (0, b"true\n", b""), run
    with sqlite3.connect(db) as dbcheck:
        assert dbcheck.execute("SELECT id, memo FROM note").fetchall() == [
            (-(2**63), "A\x00🔩"),
        ]
        assert dbcheck.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
