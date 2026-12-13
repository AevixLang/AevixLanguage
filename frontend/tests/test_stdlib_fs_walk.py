"""Walk/glob acceptance against a Python POSIX oracle and exact typed failures."""
import os
from pathlib import Path
import runpy
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))
VECTORS = Path(__file__).with_name("stdlib_fs_walk")
ORACLE = runpy.run_path(str(VECTORS / "reference.py"))


@pytest.mark.skipif(os.name != "posix", reason="POSIX symlink and directory fixtures")
@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_bounded_walk_and_glob(tmp_path, mode, flags):
    shutil.copyfile(VECTORS / "probe.aev", tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_fs_walk"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    root = tmp_path / "tree"
    root.mkdir()
    (root / "nested").mkdir()
    (root / "nested" / "deep").mkdir()
    (root / "empty").mkdir()
    for name in ("z.txt", "a.txt", "雪.txt", ".dot.txt", "a*b", "a?b", "a[1]b",
                 "nested/item.txt", "nested/deep/report.txt", "nested/deep/other.md"):
        (root / name).write_bytes(b"fixture")
    (root / "alias").symlink_to(root / "nested", target_is_directory=True)
    (root / "broken").symlink_to(root / "absent")
    (root / "nested" / "loop").symlink_to(root, target_is_directory=True)

    env = dict(os.environ, AEVIX_STDLIB=str(ROOT / "stdlib"), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "walk_probe"
    compile_result = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert compile_result.returncode == 0, compile_result.stderr.decode(errors="replace")

    def invoke(*args):
        return subprocess.run([exe, *args], cwd=tmp_path, capture_output=True, timeout=10)

    expected = ORACLE["walk"](root, 32)
    assert "alias" in expected and "nested/loop" in expected
    assert not any(name.startswith(("alias/", "nested/loop/")) for name in expected)
    for depth in (0, 1, 2, 32):
        actual = invoke("walk", "tree", str(depth), "4096")
        assert (actual.returncode, actual.stdout.splitlines(), actual.stderr) == (
            0, [os.fsencode(p) for p in ORACLE["walk"](root, depth)], b"",
        )

    for pattern in ("**", "**/*.txt", "*.txt", "**/**/report.txt", "nested/**",
                    "a\\*b", "a\\?b", "a[1]b", "?.txt", "???.txt", "alias/**/*.txt"):
        match = [os.fsencode(p) for p in expected if ORACLE["matches"](pattern, p)]
        actual = invoke("glob", "tree", pattern, "32", "4096")
        assert (actual.returncode, actual.stdout.splitlines(), actual.stderr) == (0, match, b"")

    def rejected(expected_error, *args):
        actual = invoke(*args)
        assert (actual.returncode, actual.stdout, actual.stderr) == (
            30, expected_error.encode() + b"\n", b"",
        )

    for bad in ("", "tree/", "/tree", "a//b", "a**b", "a/***/b", ".", "a/../b", "a\\", "a\\[", "x"*513):
        rejected("invalid_pattern", "glob", "tree", bad, "1", "99")
    rejected("entry_limit", "walk", "tree", "32", str(len(expected)-1))
    chosen = invoke("walk", "tree", "32", str(len(expected)))
    assert (chosen.returncode, chosen.stdout.splitlines()) == (0, [os.fsencode(p) for p in expected])
    rejected("entry_limit", "glob", "tree", "absent", "32", "1")
    rejected("not_directory", "walk", "tree/alias", "1", "99")
    rejected("invalid_argument", "walk", "tree", "33", "99")
    rejected("invalid_argument", "match", "**", "a/../b")
    rejected("missing", "walk", "missing", "1", "99")
    assert invoke("walk", "tree/empty", "1", "0").returncode == 0

    costly = tmp_path / "costly"
    costly.mkdir()
    for n in range(160):
        (costly / ("a" * 247 + f"{n:03}")).touch()
    rejected("work_limit", "glob", "costly", "*" + "a" * 121 + "Z", "1", "160")
