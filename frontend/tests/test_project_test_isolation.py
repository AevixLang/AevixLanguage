"""Opt-in runtime isolation keeps project imports and stdout fixtures rooted."""
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
CLI = str(Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix")).expanduser().resolve())


def test_project_test_isolated_and_legacy_directories(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    temp = tmp_path / "temp"
    temp.mkdir()
    env = dict(os.environ, TMPDIR=str(temp), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    (project / "aevix.toml").write_text(
        '[test]\nfiles = ["first.aev", "second.aev"]\n[test.stdout]\n'
        '"first.aev" = "gold.txt"\n"second.aev" = "gold.txt"\n',
        encoding="utf-8",
    )
    (project / "shared.aev").write_text(
        'func check_relative_file(): string {\n'
        '    let handle = file_open("marker");\n'
        '    if (handle <= 0) { return "empty"; }\n'
        '    file_close(handle);\n'
        '    return "occupied";\n'
        '}\n',
        encoding="utf-8",
    )
    for name in ("first.aev", "second.aev"):
        (project / name).write_text(
            'import "./shared.aev";\nprint check_relative_file();\n'
            'write("marker", "runtime");\n',
            encoding="utf-8",
        )
    expected = project / "gold.txt"
    marker = project / "marker"
    marker.write_bytes(b"project")
    expected.write_bytes(b"empty\n")
    for args, after in ((("--isolate",), b"project"), ((), b"runtime")):
        if not args:
            expected.write_bytes(b"occupied\n")
        result = subprocess.run(
            [CLI, "test", "--format", "json", *args],
            cwd=project, env=env, capture_output=True, timeout=90,
        )
        assert result.returncode == 0, (result.stdout, result.stderr)
        assert json.loads(result.stdout) == {
            "schema": 1, "passed": 2, "failed": 0,
            "tests": [
                {"file": "first.aev", "status": "passed"},
                {"file": "second.aev", "status": "passed"},
            ],
        }
        assert marker.read_bytes() == after
        assert not list(temp.glob("aevix-project-test-*"))
