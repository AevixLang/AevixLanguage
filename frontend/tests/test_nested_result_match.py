"""Nested Result/Option patterns retain evaluation and lifetime semantics."""
import os
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = str(Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix")).expanduser().resolve())


def aevix(tmp_path, *args):
    env = dict(os.environ, AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    return subprocess.run([CLI, *args], cwd=tmp_path, env=env, capture_output=True, timeout=90)


def write(tmp_path, filename, content):
    (tmp_path / filename).write_text(content, encoding="utf-8")


@pytest.mark.parametrize("mode, flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_nested_matches_native(tmp_path, mode, flags):
    write(tmp_path, "aevix.toml", '[build]\nentry = "main.aev"\n')
    write(tmp_path, "dep.aev", 'pub func code(): int { return -1; }\n')
    write(tmp_path, "provider.aev", """
import "./dep.aev" as shadow;
pub struct Entry { code: int }
pub enum Problem { Missing, Invalid }
func note(mark: int) { print mark; }
pub func describe(input: Result<Option<Entry>, Problem>): int {
    defer note(90);
    match (input) {
        case Result.Ok(Option.Some(shadow)): {
            defer note(70);
            return shadow.code;
        }
        case Result.Err(problem): {
            return match (problem) { case Problem.Missing => -1, case Problem.Invalid => -2 };
        }
        case Result.Ok(Option.None): { return 0; }
    }
}
pub func display<T>(value: Result<Option<T>, Problem>) {
    match (value) {
        case Result.Ok(Option.Some(item)): { print item; }
        case Result.Ok(Option.None): { print "none"; }
        case Result.Err(_): { print "error"; }
    }
}
""")
    write(tmp_path, "main.aev", """
import "./provider.aev" as samples;
// import "./not_an_import.aev" as Option;
let harmless = "import 'other' as Result;";
func pick_reading(mode: int): Result<Option<samples.Entry>, samples.Problem> {
    print "selector";
    if (mode == 0) {
        let entry = samples.Entry { 42 };
        return Result<Option<samples.Entry>, samples.Problem>.Ok(Option<samples.Entry>.Some(entry));
    }
    if (mode == 1) {
        return Result<Option<samples.Entry>, samples.Problem>.Ok(Option<samples.Entry>.None);
    }
    return Result<Option<samples.Entry>, samples.Problem>.Err(samples.Problem.Invalid);
}
func observed(mark: string, value: int): int {
    print mark;
    return value;
}
func expression(mode: int): int {
    return match (pick_reading(mode)) {
        case Result.Err(_) => observed("err", -2),
        case Result.Ok(Option.Some(entry)) => observed("some", entry.code),
        case Result.Ok(Option.None) => observed("none", 0)
    };
}
print expression(0);
print expression(1);
print expression(2);
print samples.describe(pick_reading(0));
print samples.describe(pick_reading(1));
print samples.describe(pick_reading(2));
samples.display<int>(Result<Option<int>, samples.Problem>.Ok(Option<int>.Some(73)));
samples.display<string>(Result<Option<string>, samples.Problem>.Ok(Option<string>.Some("typed")));
""")
    exe = tmp_path / "nested-match"
    build = aevix(tmp_path, "build", "--mode", mode, *flags, "-o", str(exe))
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    run = subprocess.run([exe], cwd=tmp_path, capture_output=True, timeout=10)
    assert (run.returncode, run.stdout, run.stderr) == (
        0,
        b"selector\nsome\n42\nselector\nnone\n0\nselector\nerr\n-2\n"
        b"selector\n70\n90\n42\nselector\n90\n0\nselector\n90\n-2\n73\ntyped\n",
        b"",
    )


def test_builtin_spelling_as_import_alias_still_matches_scalar(tmp_path):
    write(tmp_path, "result.aev", "pub func Ok(value: int): int { return value + 1; }")
    write(tmp_path, "option.aev", "pub func Some(value: int): int { return value * 2; }")
    write(tmp_path, "main.aev", """
print match (15) { case Result.Ok(Option.Some(7)) => 41, default => -1 };
match (15) {
    case Result.Ok(Option.Some(7)): { print 42; }
    default: { print -1; }
}
import "./result.aev" as Result;
import "./option.aev" as Option;
""")
    result = aevix(tmp_path, "run", "main.aev")
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    assert result.stdout == b"41\n42\n"


@pytest.mark.parametrize(("arms", "diagnostic"), [
    ("case Result.Ok(Option.Some(value)) => value, case Result.Err(_) => -1",
     "missing variant 'None'"),
    ("case Result.Ok(Option.None) => 0, case Result.Err(_) => -1",
     "missing variant 'Some'"),
    ("case Result.Ok(Option.Some(value)) => value, case Result.Ok(Option.None) => 0",
     "missing variant 'Err'"),
    ("case Result.Ok(Option.Some(value)) => value, case Result.Ok(Option.Some(_)) => 1,"
     "case Result.Ok(Option.None) => 0, case Result.Err(_) => -1",
     "duplicate case 'Some'"),
    ("case Result.Ok(Option.Some(value)) => value, case Result.Ok(Option.None) => 0,"
     "case Result.Ok(Option.None) => 1, case Result.Err(_) => -1",
     "duplicate case 'None'"),
    ("case Result.Ok(Option.Some(value)) => value, case Result.Ok(Option.None) => 0,"
     "case Result.Err(_) => -1, case Result.Err(why) => -2",
     "duplicate case 'Err'"),
    ("case Result.Ok(Option.Some(value)) => value, default => 0",
     "instead of default"),
    ("case Result.Ok(Option.Some(value)) => value, case Result.Ok(Option.None) => 0,"
     "case Result.Ok(all) => 1, case Result.Err(_) => -1",
     "not a whole Ok case"),
    ("case Result.Ok(Option.Some(ref value)) => value, case Result.Err(_) => -1",
     "by value"),
    ("case Result.Ok(Option.None()) => 0, case Result.Err(_) => -1",
     "Option.Some(name) or Option.None by value"),
    ("case Result.Ok(Option.Some(value)) => value, case Result.Ok(Option.None) => value,"
     "case Result.Err(_) => -1",
     "undefined variable"),
])
def test_nested_pattern_rejections(tmp_path, arms, diagnostic):
    write(tmp_path, "main.aev",
          "func f(x: Result<Option<int>, int>): int { return match (x) { " + arms + " }; }\n")
    result = aevix(tmp_path, "check", "main.aev")
    assert result.returncode == 1, (result.stdout, result.stderr)
    assert diagnostic.encode().lower() in result.stderr.lower(), result.stderr


def test_nested_binding_does_not_escape_epoch(tmp_path):
    write(tmp_path, "main.aev", """
let escaped = "";
epoch {
    let owned = Result<Option<string>, int>.Ok(Option<string>.Some("prefix:" + arg(0)));
    escaped = match (owned) {
        case Result.Ok(Option.Some(value)) => value,
        case Result.Ok(Option.None) => "",
        case Result.Err(_) => ""
    };
}
""")
    result = aevix(tmp_path, "check", "main.aev")
    assert result.returncode == 1, (result.stdout, result.stderr)
    assert b"value assigned outside its epoch" in result.stderr, result.stderr
