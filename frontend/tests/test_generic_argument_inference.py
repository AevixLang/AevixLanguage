"""Bare generic calls specialize only from concrete argument evidence."""

import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))

SOURCE = '''
import "helpers.aev" as helpers;

func local<T>(value: T): T { return value; }
func forwarding<T>(value: T): T { return local(value); }
let words: string[] = ["Ada", "Linus"];
let large: i64 = 2147483654;
print helpers.first(words), local(large), forwarding("ok");
if (true) {
    let words: int[] = [7, 8];
    print helpers.first(words);
}
print helpers.first(words), local<string>("explicit");
'''


def setup(tmp, text):
    (tmp / "main.aev").write_text(text, encoding="utf-8")
    (tmp / "aevix.toml").write_text('[build]\nentry = "main.aev"\n', encoding="utf-8")


def test_argument_inference_respects_scope_and_imports(tmp_path):
    setup(tmp_path, SOURCE)
    (tmp_path / "helpers.aev").write_text(
        "pub func first<T>(values: T[]): T { return values[0]; }\n",
        encoding="utf-8",
    )
    run = subprocess.run([CLI, "run"], cwd=tmp_path, capture_output=True, timeout=30)
    assert (run.returncode, run.stdout) == (0, b"Ada 2147483654 ok\n7\nAda explicit\n"), run.stderr


def test_conflicting_argument_types_require_explicit_arguments(tmp_path):
    setup(tmp_path, """
func combine<T>(a: T, b: T): T { return a; }
let num: i64 = 3;
let value = combine(2, num);
""")
    run = subprocess.run([CLI, "check"], cwd=tmp_path, capture_output=True, timeout=30)
    assert run.returncode != 0
    assert b"conflicting types int and i64 for T" in run.stderr
    assert b"supply explicit <...>" in run.stderr


def test_no_result_context_inference(tmp_path):
    setup(tmp_path, """
func vacant<T>(): Option<T> { return Option<T>.None; }
let result: Option<int> = vacant();
""")
    run = subprocess.run([CLI, "check"], cwd=tmp_path, capture_output=True, timeout=30)
    assert run.returncode != 0
    assert b"no concrete type for T" in run.stderr


def test_nominal_argument_inference_through_map_and_import(tmp_path):
    setup(tmp_path, '''
import "std:hash_map" as maps;
import "owner.aev" as ids;
let m = maps.new_map<ids.Key,i64>();
let point = ids.Key { 12 };
let count: i64 = 2147483654;
match (maps.map_put(ref m, point, count)) {
    case Result.Ok(written): { assert(written == maps.MapWrite.Inserted); }
    case Result.Err(problem): { exit(10); }
}
match (maps.map_get(m, point)) {
    case Result.Ok(item): {
        match (item) { case Option.Some(value): { print value; } case Option.None: { exit(11); } }
    }
    case Result.Err(problem): { exit(12); }
}
match (maps.map_remove(ref m, point)) {
    case Result.Ok(item): {
        match (item) { case Option.Some(value): { print value; } case Option.None: { exit(13); } }
    }
    case Result.Err(problem): { exit(14); }
}
match (maps.map_len(m)) {
    case Result.Ok(amount): { print amount; }
    case Result.Err(problem): { exit(15); }
}
print ids.first(ids.Box<int,bool> { 7, true });
''')
    (tmp_path / "owner.aev").write_text("""
pub struct Key implements MapKey(hash, equal) { value: int }
func hash(key: Key): i64 { return to_i64(key.value); }
func equal(a: Key, b: Key): bool { return a.value == b.value; }
pub struct Box<T,U> { value: T, ready: U }
pub func first<T>(x: Box<T,bool>): T { return x.value; }
""")
    run = subprocess.run([CLI, "run"], cwd=tmp_path, capture_output=True, timeout=30)
    assert (run.returncode, run.stdout, run.stderr) == (0, b"2147483654\n2147483654\n0\n7\n", b""), run


def test_nominal_argument_inference_refuses_wrong_outer_record(tmp_path):
    setup(tmp_path, '''
struct Box<T> { value: T }
struct Other<T> { value: T }
func take<T>(x: Box<T>): T { return x.value; }
print take(Other<int> { 4 });
''')
    run = subprocess.run([CLI, "check"], cwd=tmp_path, capture_output=True, timeout=30)
    assert run.returncode != 0
    assert b"no concrete type for T" in run.stderr, run.stderr


def test_nominal_argument_inference_refuses_conflicting_evidence(tmp_path):
    setup(tmp_path, '''
struct Box<T> { value: T }
func take<T>(x: Box<T>, value: T): T { return value; }
let n: i64 = 2;
print take(Box<int> { 4 }, n);
''')
    run = subprocess.run([CLI, "check"], cwd=tmp_path, capture_output=True, timeout=30)
    assert run.returncode != 0
    assert b"conflicting types int and i64 for T" in run.stderr, run.stderr
