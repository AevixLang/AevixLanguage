"""Verify installed Aevix filesystem behavior with isolated real POSIX fixtures."""
import os
from pathlib import Path
import shutil
import stat
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))
VECTORS = Path(__file__).with_name("stdlib_fs") / "vectors.aev"


@pytest.mark.skipif(os.name != "posix", reason="POSIX filesystem fixture")
@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_filesystem_metadata_and_scratch(tmp_path, mode, flags):
    shutil.copyfile(VECTORS, tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_fs"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    parent = tmp_path / "parent"
    parent.mkdir()
    target = tmp_path / "payload"
    target.write_bytes(b"one\x00two")
    target.chmod(0o640)
    (tmp_path / "link").symlink_to(target)
    (tmp_path / "broken").symlink_to(tmp_path / "absent")
    (tmp_path / "loop").symlink_to(tmp_path / "loop")
    (tmp_path / "linked_parent").symlink_to(parent, target_is_directory=True)

    env = dict(os.environ, AEVIX_STDLIB=str(ROOT / "stdlib"), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "fs_probe"
    compile_result = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert compile_result.returncode == 0, compile_result.stderr.decode(errors="replace")
    check = subprocess.run([exe], cwd=tmp_path, capture_output=True, timeout=10)
    assert (check.returncode, check.stderr) == (0, b"")
    paths = list(parent.iterdir())
    assert len(paths) == 1
    created = paths[0]
    assert check.stdout == (str(created.relative_to(tmp_path)) + "\n").encode()
    assert stat.S_IMODE(created.stat().st_mode) & 0o077 == 0
    assert (created / "data").read_bytes() == b"preserve"
    assert (tmp_path / "linked_parent").is_symlink()
