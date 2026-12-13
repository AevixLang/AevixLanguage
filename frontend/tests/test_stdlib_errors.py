"""Typed error context preserves cause, success, and ordinary cleanup."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CLI = str(Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix")).expanduser().resolve())


def aevix(tmp_path, *args):
    env = dict(os.environ, AEVIX_STDLIB=str(ROOT / "stdlib"), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    return subprocess.run([CLI, *args], cwd=tmp_path, env=env, capture_output=True, timeout=90)


@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_context_native(tmp_path, mode, flags):
    shutil.copyfile(HERE / "stdlib_errors/context.aev", tmp_path / "main.aev")
    (tmp_path / "aevix.toml").write_text('[build]\nentry = "main.aev"\n', encoding="utf-8")
    exe = tmp_path / "context"
    build = aevix(tmp_path, "build", "--mode", mode, *flags, "-o", str(exe))
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    run = subprocess.run([exe], cwd=tmp_path, capture_output=True, timeout=10)
    assert (run.returncode, run.stdout, run.stderr) == (
        0,
        b"read\ncontext\n7\n9\n42\nread\ncontext\n7\n9\nloading save.json\nmissing\n"
        b"read\ncontext\n7\n9\nloading save.json\nunreadable\n73\n10000000001\n"
        b"Directory\ninspecting missing-entry\nMissing\n",
        b"",
    )


@pytest.mark.parametrize(("code", "diagnostic"), [
    ("""
enum A { Same }
enum B { Same }
func wrong(): Result<int, errors.ContextError<A>> {
    let n = errors.with_context<int, B>(Result<int, B>.Err(B.Same), "context")?;
    return Result<int, errors.ContextError<A>>.Ok(n);
}
""", "must propagate exactly"),
    ("""
enum Cause { Missing }
func escape(path: string): Result<int, errors.ContextError<Cause>> {
    epoch {
        let n = errors.with_context<int, Cause>(Result<int, Cause>.Err(Cause.Missing), "load " + path)?;
        print n;
    }
    return Result<int, errors.ContextError<Cause>>.Ok(1);
}
""", "cannot return an error that may reference epoch storage"),
    ("""
struct Cause { code: int }
func unsupported(): Result<int, errors.ContextError<Cause>> {
    return errors.with_context<int, Cause>(Result<int, Cause>.Err(Cause { 1 }), "context");
}
""", "unsupported enum payload type"),
    ("""
func unsupported(): Result<int, Option<int>> {
    return Result<int, Option<int>>.Ok(1);
}
""", "only Option as the success value of Result may be nested"),
    ("""
func unsupported(): Result<errors.ContextError<int>, int> {
    return Result<errors.ContextError<int>, int>.Err(1);
}
""", "nested generic type arguments are not supported"),
])
def test_context_rejected(tmp_path, code, diagnostic):
    (tmp_path / "main.aev").write_text('import "std:errors" as errors;\n' + code, encoding="utf-8")
    result = aevix(tmp_path, "check", "main.aev")
    assert result.returncode == 1, (result.stdout, result.stderr)
    assert diagnostic.encode() in result.stderr, result.stderr
