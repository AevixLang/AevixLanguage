"""Opt-in SQLite is linked only when a source module calls its provider."""
import os
from pathlib import Path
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
    package = Path(os.environ["AEVIX_TEST_SQLITE_PACKAGE"]).resolve(strict=True)
    source = (package / "examples" / "roundtrip.aev").read_text(encoding="utf-8")
    assert source.startswith('import "../sqlite.aev"')
    (tmp_path / "main.aev").write_text(
        source.replace('"../sqlite.aev"', '"aevix_sqlite:sqlite"', 1), encoding="utf-8"
    )
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "sqlite_integration"\nversion = "1.0.0"\n'
        '[build]\nentry = "main.aev"\n', encoding="utf-8",
    )
    extra = []
    for command in (["pkg", "add", "aevix_sqlite", "--path", package],
                    ["pkg", "install", "--locked", "--offline"]):
        result = subprocess.run([CLI, *extra, *command], cwd=tmp_path, capture_output=True, timeout=30)
        assert result.returncode == 0, result.stderr.decode(errors="replace")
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
