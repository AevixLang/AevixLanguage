"""Native conformance against independent Python fixtures."""
import os
from pathlib import Path
import shutil
import subprocess
import io
import tarfile
import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))


def prepare(p):
    p.mkdir()

    def create(label, entries):
        with tarfile.open(p / (label + ".tar"), "w", format=tarfile.USTAR_FORMAT) as pack:
            for name, data in entries:
                entry = tarfile.TarInfo(name)
                if data is None:
                    entry.type = tarfile.DIRTYPE
                else:
                    entry.size = len(data)
                pack.addfile(entry, None if data is None else io.BytesIO(data))

    create("valid", [("a/file", b"ab"), ("a", None), ("b/nested/file", b"c")])
    create("duplicate", [("a/file", b"ab"), ("a/file", b"c")])
    create("file_first", [("a", b"ab"), ("a/file", b"c")])
    create("child_first", [("a/file", b"ab"), ("a", b"c")])

@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_native_archive(tmp_path, mode, flags):
    prepare(tmp_path / "fixtures")
    shutil.copyfile(Path(__file__).with_name("stdlib_archive") / "vectors.aev", tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_archive"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=str(ROOT / "stdlib"), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "probe"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    check = subprocess.run([exe], cwd=tmp_path, capture_output=True, timeout=10)
    assert (check.returncode, check.stdout, check.stderr) == (0, b"archive plan ok\n", b"")
