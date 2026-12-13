"""A Result can distinguish present, missing and erroneous data."""

import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))

MODULE = '''
pub struct Item { count: int, title: string }
pub enum ParseError { Broken }
pub func parse(mode: int): Result<Option<Item>,ParseError> {
    if (mode == 0) { return Result<Option<Item>,ParseError>.Ok(Option<Item>.None); }
    if (mode < 0) { return Result<Option<Item>,ParseError>.Err(ParseError.Broken); }
    return Result<Option<Item>,ParseError>.Ok(Option<Item>.Some(Item { 42, "aevix" }));
}
'''

SOURCE = '''
import "source.aev" as data;

func cleanup(i: int) { print "cleanup", i; }
func show(mode: int): Result<int,data.ParseError> {
    defer cleanup(mode);
    let value = data.parse(mode)?;
    return Result<int,data.ParseError>.Ok(match (value) {
        case Option.Some(item) => item.count,
        case Option.None => 0
    });
}
func show_result(mode: int) {
    match (show(mode)) {
        case Result.Ok(value): { print value; }
        case Result.Err(problem): { print "broken"; }
    }
}
show_result(1);
show_result(0);
show_result(-1);
'''


def setup(tmp, source):
    (tmp / "main.aev").write_text(source, encoding="utf-8")
    (tmp / "aevix.toml").write_text('[build]\nentry = "main.aev"\n', encoding="utf-8")


def test_nested_optional_result_across_import_and_cleanup(tmp_path):
    setup(tmp_path, SOURCE)
    (tmp_path / "source.aev").write_text(MODULE, encoding="utf-8")
    result = subprocess.run([CLI, "run"], cwd=tmp_path, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    assert result.stdout == b"cleanup 1\n42\ncleanup 0\n0\ncleanup -1\nbroken\n"


def test_nested_optional_result_checks_epoch_escape(tmp_path):
    setup(tmp_path, '''
func bad(): Result<Option<string>,int> {
    epoch {
        return Result<Option<string>,int>.Ok(Option<string>.Some("x" + "y"));
    }
}
''')
    result = subprocess.run([CLI, "check"], cwd=tmp_path, capture_output=True, timeout=30)
    assert result.returncode != 0
    assert b"cannot return arena-allocated value from epoch" in result.stderr


def test_nested_result_in_option_remains_unsupported(tmp_path):
    setup(tmp_path, '''
func unsupported(): Option<Result<int,int>> {
    return Option<Result<int,int>>.None;
}
''')
    result = subprocess.run([CLI, "check"], cwd=tmp_path, capture_output=True, timeout=30)
    assert result.returncode != 0
    assert b"only Option as the success value of Result may be nested" in result.stderr
