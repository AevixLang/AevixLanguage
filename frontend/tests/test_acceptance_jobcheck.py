"""Build and use the shipped two-package workspace with no remote dependencies."""

import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix")).resolve()


def test_jobcheck_from_locked_workspace(tmp_path):
    project = tmp_path / "workspace with spaces"
    shutil.copytree(
        ROOT / "examples/jobcheck",
        project,
        ignore=shutil.ignore_patterns(".aevix", ".aevix-cache", ".build"),
    )

    def run(*args, cwd=project, status=0):
        proc = subprocess.run([CLI, *args], cwd=cwd, capture_output=True, timeout=90)
        assert proc.returncode == status, (args, proc.returncode, proc.stdout, proc.stderr)
        return proc

    lock = project / "cli/aevix.lock"
    original_lock = lock.read_bytes()
    run("workspace", "sync", "--locked", "--offline")
    run("workspace", "build")
    run("workspace", "test")
    assert lock.read_bytes() == original_lock

    cli = project / "cli"
    program = cli / ".aevix/release/program"

    def run_program(timeout_ms, code, *args):
        return subprocess.run(
            [program, str(timeout_ms), Path(sys.executable).resolve(), "-c", code, *args],
            cwd=cli, capture_output=True, timeout=15,
        )

    payload = "literal ; * $(no-shell)"
    result = run_program(3000, "import sys; sys.stdout.write(sys.argv[1])", payload)
    assert (result.returncode, result.stdout, result.stderr) == (0, payload.encode(), b"")
    result = run_program(100, "import time; time.sleep(3)")
    assert (result.returncode, result.stdout, result.stderr) == (124, b"", b"jobcheck: timed out\n")


def test_workspace_check_all_members_and_report_failure(tmp_path):
    project = tmp_path / "workspace"
    project.mkdir()
    (project / "aevix.workspace.toml").write_text(
        '[workspace]\nmembers = ["broken", "ok"]\n', encoding="utf-8"
    )
    for name in ("broken", "ok"):
        member = project / name
        member.mkdir()
        (member / "aevix.toml").write_text(
            f'[package]\nname = "{name}"\nversion = "1.0.0"\n[build]\nentry = "main.aev"\n',
            encoding="utf-8",
        )
    (project / "broken/main.aev").write_text("print missing_name;\n", encoding="utf-8")
    (project / "ok/main.aev").write_text("print 42;\n", encoding="utf-8")
    args = [CLI, "workspace", "check"]
    proc = subprocess.run(args, cwd=project, capture_output=True, timeout=30)
    assert proc.returncode == 1, (proc.stdout, proc.stderr)
    assert proc.stdout.splitlines()[0] == b"==> broken"
    assert b"==> ok" in proc.stdout
    assert b"undefined variable" in proc.stderr
    assert b"broken/main.aev:1:7" in proc.stderr
    assert b"1 of 2 workspace members failed" in proc.stderr

    proc = subprocess.run(
        [*args, "--member", "ok"], cwd=project / "broken", capture_output=True, timeout=30
    )
    assert proc.returncode == 0, (proc.stdout, proc.stderr)
    assert proc.stdout.startswith(b"==> ok\n")
    assert b"==> broken" not in proc.stdout
    assert not list(project.rglob("aevix.lock"))
    assert not list(project.rglob(".aevix"))
