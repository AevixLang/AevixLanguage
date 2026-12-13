"""Prove durable request identity and rollback in the native Aevix example."""
import os
from pathlib import Path
import sqlite3
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))
TOOLCHAIN = Path(os.environ.get("AEVIX_RESERVATION_TEST_ROOT", ROOT))


@pytest.mark.skipif(os.environ.get("AEVIX_TEST_SQLITE") != "1", reason="optional SQLite provider")
@pytest.mark.parametrize("flags", [
    ["--mode", "debug"], ["--mode", "release"], ["--mode", "release", "--sos"],
])
def test_reservation_replay_and_atomic_rollback(tmp_path, flags):
    package = Path(os.environ["AEVIX_TEST_SQLITE_PACKAGE"]).resolve(strict=True)
    source = (package / "examples" / "reservation.aev").read_text(encoding="utf-8")
    assert source.startswith('import "../sqlite.aev"')
    (tmp_path / "main.aev").write_text(
        source.replace('"../sqlite.aev"', '"aevix_sqlite:sqlite"', 1), encoding="utf-8"
    )
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "sqlite_integration"\nversion = "1.0.0"\n'
        '[build]\nentry = "main.aev"\n', encoding="utf-8",
    )
    extra = ["-root", TOOLCHAIN]
    for command in (["pkg", "add", "aevix_sqlite", "--path", package],
                    ["pkg", "install", "--locked", "--offline"]):
        result = subprocess.run([CLI, *extra, *command], cwd=tmp_path, capture_output=True, timeout=30)
        assert result.returncode == 0, result.stderr.decode(errors="replace")
    executable = tmp_path / "reservation"
    build = subprocess.run(
        [CLI, "-root", TOOLCHAIN, "build", *flags, "-o", executable],
        cwd=tmp_path, env=dict(os.environ, AEVIX_OBJECT_CACHE="0"),
        capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    state = tmp_path / "inventory.sqlite"

    def run(status, text, cmd, *args):
        process = subprocess.run([executable, cmd, state, *args], cwd=tmp_path,
                                 capture_output=True, timeout=8)
        assert (process.returncode, process.stdout, process.stderr) == (status, text, b""), process

    run(0, b"initialized\n", "init")
    # Discard the first receipt. Retrying in another process returns exactly
    # the original outcome even after a later request changes the balance.
    with open(os.devnull, "wb") as lost_receipt:
        commit = subprocess.run([executable, "reserve", state, "first", "3"], cwd=tmp_path,
                                stdout=lost_receipt, stderr=subprocess.PIPE, timeout=8)
    assert (commit.returncode, commit.stderr) == (0, b"")
    run(0, b"accepted 5\n", "reserve", "second", "2")
    run(0, b"accepted 7\n", "reserve", "first", "3")
    run(2, b"conflict\n", "reserve", "first", "4")
    run(2, b"insufficient\n", "reserve", "too-many", "6")
    run(2, b"invalid\n", "reserve", "bad/id", "1")
    run(2, b"invalid\n", "reserve", "bad-count", "0")

    with sqlite3.connect(state) as external:
        external.execute("BEGIN IMMEDIATE")
        run(1, b"Busy\n", "reserve", "after-busy", "2")
        external.rollback()
        # Abort the second write, after the stock UPDATE ran. Both must roll back.
        external.execute("""
            CREATE TRIGGER reject_receipt BEFORE INSERT ON reservation
            WHEN NEW.id = 'fault' BEGIN SELECT RAISE(ABORT, 'fixture'); END
        """)
        external.commit()
        run(1, b"Constraint\n", "reserve", "fault", "1")
        assert external.execute("SELECT stock FROM inventory").fetchone() == (5,)
        assert external.execute("SELECT id FROM reservation ORDER BY id").fetchall() == [
            ("first",), ("second",),
        ]
    run(0, b"accepted 3\n", "reserve", "after-busy", "2")
    run(0, b"initialized\n", "init")
    with sqlite3.connect(state) as external:
        assert external.execute("SELECT stock FROM inventory").fetchone() == (3,)
        assert external.execute(
            "SELECT id, quantity, stock_after FROM reservation ORDER BY id"
        ).fetchall() == [("after-busy", 2, 3), ("first", 3, 7), ("second", 2, 5)]
        assert external.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
