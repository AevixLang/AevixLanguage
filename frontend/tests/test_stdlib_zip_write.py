"""Write native ZIP and verify both entries and byte layout independently."""
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))
FIXTURES = Path(__file__).with_name("stdlib_zip")


@pytest.mark.skipif(os.name == "nt", reason="POSIX zlib provider used for the read-back")
@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_write_zip(tmp_path, mode, flags):
    shutil.copyfile(FIXTURES / "write.aev", tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_zip_write"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=str(ROOT / "stdlib"), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "zip_write"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    check = subprocess.run([exe, "example.zip", "empty.zip"], cwd=tmp_path, capture_output=True, timeout=15)
    assert (check.returncode, check.stdout, check.stderr) == (0, b"zip writer ok\n", b"")
    tests = runpy.run_path(str(FIXTURES / "check_write.py"))
    for name, entries, digest in (
        ("example.zip", tests["SAMPLES"], "1d09993e26a4d0af7401ebecad48c13c85de8bbb4b5c18927199ffd507062bc3"),
        ("empty.zip", (), "8739c76e681f900923b900c9df0ef75cf421d39cabb54650c4b9ad19b6a76d85"),
    ):
        data = (tmp_path / name).read_bytes()
        tests["verify_zip"](data, entries)
        assert hashlib.sha256(data).hexdigest() == digest
