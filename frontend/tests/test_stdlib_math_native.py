"""Check math lowering through the normal native compiler pipeline."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))
FIXTURES = Path(__file__).with_name("stdlib_math_native")


@pytest.mark.parametrize("fixture,result", [("fma", b"fused math ok\n"), ("remainder", b"nested remainder ok\n")])
@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_native_math(tmp_path, mode, flags, fixture, result):
    shutil.copyfile(FIXTURES / (fixture + ".aev"), tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_math_native"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=str(ROOT / "stdlib"), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "math_native"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    check = subprocess.run([exe], cwd=tmp_path, capture_output=True, timeout=10)
    assert (check.returncode, check.stdout, check.stderr) == (0, result, b"")


@pytest.mark.parametrize("source,message", [
    ("print math_sadd_overflow_raw(1, 2);", "requires i64 arguments"),
    ("print math_smul_overflow_raw(to_i64(1));", "expects two i64 arguments"),
    ("print math_fma_raw(1, 2.0, 3.0);", "requires floating-point arguments"),
    ("print to_i64(9223372036854775808);", "integer literal out of range for i64"),
    ("print to_u64(-1);", "integer literal out of range for u64"),
])
def test_intrinsic_type_validation(tmp_path, source, message):
    path = tmp_path / "invalid.aev"
    path.write_text(source, encoding="utf-8")
    check = subprocess.run([CLI, "check", path], capture_output=True, text=True, timeout=30)
    assert check.returncode != 0
    assert message in check.stderr
