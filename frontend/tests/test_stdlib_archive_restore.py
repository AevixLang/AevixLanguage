"""A native TAR restore publishes one new complete directory, or none."""
import os
from pathlib import Path
import runpy
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))


@pytest.mark.skipif(os.name == "nt", reason="POSIX descriptor-relative restore")
@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_archive_restore_no_overwrite(tmp_path, mode, flags):
    prepare = runpy.run_path(str(Path(__file__).with_name("test_stdlib_archive.py")))["prepare"]
    prepare(tmp_path / "fixtures")
    shutil.copyfile(Path(__file__).with_name("stdlib_archive") / "restore.aev", tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_archive_restore"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=str(ROOT / "stdlib"), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    destination = tmp_path / "destination"
    destination.mkdir()
    exe = tmp_path / "restore_probe"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    check = subprocess.run([exe, destination], cwd=tmp_path, capture_output=True, timeout=10)
    assert (check.returncode, check.stdout, check.stderr) == (0, b"archive restore ok\n", b"")
    assert sorted(p.name for p in destination.iterdir()) == ["restored"]
    assert (destination / "restored" / "a" / "file").read_bytes() == b"ab"
    assert (destination / "restored" / "b" / "nested" / "file").read_bytes() == b"c"


@pytest.mark.skipif(os.name == "nt", reason="POSIX descriptor-relative restore")
def test_native_stage_rejects_ambiguous_names_and_closes(tmp_path):
    fixture = Path(__file__).with_name("stdlib_archive") / "native_rooted.c"
    target = tmp_path / "native_rooted"
    destination = tmp_path / "destination"
    destination.mkdir()
    build = subprocess.run(
        [os.environ.get("CC", "cc"), "-Wall", "-Wextra", "-Werror", "-pthread", "-O2",
         "-I", ROOT / "backend" / "src", fixture, "-o", target],
        capture_output=True, timeout=30,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    check = subprocess.run([target, destination], capture_output=True, timeout=20)
    assert (check.returncode, check.stdout, check.stderr) == (
        0, b"PASS atomic rooted output, no overwrite, rejected aliases and cleanup\n", b"",
    )
