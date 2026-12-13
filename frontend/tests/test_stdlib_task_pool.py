"""Checks using the actual Aevix compiler rather than a C worker stand-in."""
from pathlib import Path
import os
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))

SOURCE = '''
import "std:task" as task;

func score(seed: i64): i64 {
    let v: i64 = seed * to_i64(3);
    return v + to_i64(2);
}
func process(): i64 {
    let p = task.open(2, 2);
    defer task.close_on_exit(p);
    let a = task_submit_i64(p, score, to_i64(7));
    let b = task_submit_i64(p, score, to_i64(9));
    print p > 0, a > p, b > a, task_submit_i64(p, score, to_i64(1));
    let v: i64 = to_i64(-1);
    print task.take_i64(p, b, ref v), v;
    print task.take_i64(p, b, ref v), v;
    let c = task_submit_i64(p, score, to_i64(5));
    print c > b;
    task.take_i64(p, a, ref v);
    return v;
}
print process();
let p = task.open(1, 2);
print p > 0, task.close(p), task.close(p);
'''

@pytest.mark.skipif(os.name == "nt", reason="POSIX native executor")
@pytest.mark.parametrize("sos", [False, True])
def test_pool_compiled_workers(tmp_path, sos):
    (tmp_path / "main.aev").write_text(SOURCE)
    (tmp_path / "aevix.toml").write_text('[build]\nentry = "main.aev"\n')
    exe = tmp_path / "run"
    p = subprocess.run([CLI, "build", "-o", exe, *(["--sos"] if sos else [])],
                       cwd=tmp_path, capture_output=True, timeout=60)
    assert p.returncode == 0, p.stderr.decode(errors="replace")
    for _ in range(10):
        p = subprocess.run([exe], capture_output=True, timeout=10)
        assert (p.returncode, p.stdout, p.stderr) == (
            0, b"true true true 0\n0 29\n-2 29\ntrue\n23\ntrue true false\n", b"")

@pytest.mark.skipif(sys.platform not in {"darwin", "linux"}, reason="monotonic timed wait")
@pytest.mark.parametrize("sos", [False, True])
def test_pool_timed_wait_compiled_worker(tmp_path, sos):
    source = """
import "std:task" as task;

func score(seed: i64): i64 { return seed + to_i64(2); }

let p = task.open(1, 1);
let id = task_submit_i64(p, score, to_i64(40));
let value: i64 = to_i64(-1);
let bad = task.wait_i64_for(p, id, -1, ref value);
print bad == task.WaitStatus.InvalidTimeout, value;
let done = task.wait_i64_for(p, id, 60000, ref value);
print done == task.WaitStatus.Ready, value;
let stale = task.wait_i64_for(p, id, 0, ref value);
print stale == task.WaitStatus.InvalidHandle, value;
print task.close(p);
"""
    (tmp_path / "main.aev").write_text(source)
    (tmp_path / "aevix.toml").write_text('[build]\nentry = "main.aev"\n')
    exe = tmp_path / "run"
    p = subprocess.run([CLI, "build", "-o", exe, *(["--sos"] if sos else [])],
                       cwd=tmp_path, capture_output=True, timeout=60)
    assert p.returncode == 0, p.stderr.decode(errors="replace")
    p = subprocess.run([exe], capture_output=True, timeout=10)
    assert (p.returncode, p.stdout, p.stderr) == (
        0, b"true -1\ntrue 42\ntrue 42\ntrue\n", b"")


@pytest.mark.parametrize("statement, diagnostic", [
    ("task_submit_i64(1, evil, to_i64(1));", "eligible local scalar"),
    ("task_submit_i64(ref slot, safe, to_i64(2));", "explicit ref positions"),
    ("task_take_i64(1, 1, ref slot);", "scalar task signature"),
    ("task_take_i64(1, 1, value);", "explicit ref positions"),
    ("task_wait_i64_for(1, 1, to_i64(0), ref value);", "scalar task signature"),
    ("task_wait_i64_for(1, 1, 0, ref slot);", "scalar task signature"),
    ("task_wait_i64_for(1, 1, 0, value);", "explicit ref positions"),
    ("task_pool_open(to_i64(2), 4);", "scalar task signature"),
])
def test_pool_rejects_bad_boundaries(tmp_path, statement, diagnostic):
    source = tmp_path / "negative.aev"
    source.write_text(f'''
func evil(x: i64): i64 {{ print x; return x; }}
func safe(x: i64): i64 {{ return x; }}
let slot: int = 0;
let value: i64 = to_i64(0);
{statement}
''')
    p = subprocess.run([CLI, "check", source], capture_output=True, text=True, timeout=25)
    assert p.returncode != 0 and diagnostic in p.stderr, p


@pytest.mark.skipif(os.name == "nt", reason="POSIX native executor")
def test_pool_native_state_machine(tmp_path):
    """Cover deterministic overlap, queue cancellation, stale IDs and startup failure."""
    source = ROOT / "frontend" / "tests" / "fixtures" / "task_pool_contract.c"
    exe = tmp_path / "pool-state-machine"
    subprocess.run(
        ["cc", "-std=c17", "-O2", "-Wall", "-Wextra", "-Werror", "-pthread",
         "-I", ROOT / "backend" / "src", source, "-o", exe],
        timeout=30, check=True,
    )
    subprocess.run([exe], timeout=15, check=True)


@pytest.mark.skipif(sys.platform not in {"darwin", "linux"}, reason="native task condition clock")
def test_pool_native_cooperative_cancellation(tmp_path):
    source = ROOT / "frontend" / "tests" / "fixtures" / "task_cooperative_contract.c"
    exe = tmp_path / "pool-cancellation"
    subprocess.run(
        ["cc", "-std=c17", "-O2", "-Wall", "-Wextra", "-Werror", "-pthread",
         "-I", ROOT / "backend" / "src", source, "-o", exe],
        timeout=30, check=True,
    )
    subprocess.run([exe], timeout=15, check=True)


@pytest.mark.parametrize("extra", [
    ["--mode", "debug"], ["--mode", "release"], ["--mode", "release", "--sos"],
])
def test_native_cooperative_callback(tmp_path, extra):
    source = """
import "std:task" as task;
func worker(n: i64): i64 {
    if (task_cancel_pending()) { return to_i64(-1); }
    return n + to_i64(2);
}
print task_cancel_pending();
let p = task.open(1, 1);
defer task.close_on_exit(p);
let first = task_submit_cooperative_i64(p, worker, to_i64(40));
let out: i64 = to_i64(-99);
let firstDone = task.wait_i64_for(p, first, 60000, ref out);
print firstDone == task.WaitStatus.Ready, out;
let next = task_submit_cooperative_i64(p, worker, to_i64(50));
let cancel = task.request_cancel(p, next);
out = to_i64(-99);
let done = task.wait_i64_for(p, next, 60000, ref out);
if (cancel == task.CancelStatus.TooLate) {
    print done == task.WaitStatus.Ready && out == to_i64(52);
} else {
    print done == task.WaitStatus.Canceled && out == to_i64(-99);
}
print task.request_cancel(p, next) == task.CancelStatus.InvalidHandle;
"""
    (tmp_path / "main.aev").write_text(source)
    (tmp_path / "aevix.toml").write_text('[build]\nentry = "main.aev"\n')
    exe = tmp_path / "run"
    p = subprocess.run([CLI, "build", *extra, "-o", exe], cwd=tmp_path, capture_output=True, timeout=60)
    assert p.returncode == 0, p.stderr.decode(errors="replace")
    for _ in range(10):
        p = subprocess.run([exe], capture_output=True, timeout=10)
        assert (p.returncode, p.stdout, p.stderr) == (0, b"false\ntrue 42\ntrue\ntrue\n", b"")


@pytest.mark.parametrize(("body", "call", "message"), [
    ("if (task_cancel_pending()) { return to_i64(0); } return n;", "task_submit_i64(1, worker, to_i64(2));", "eligible local scalar"),
    ("print n; return n;", "task_submit_cooperative_i64(1, worker, to_i64(2));", "eligible local scalar"),
    ("while (!task_cancel_pending()) {} return n;", "task_submit_cooperative_i64(1, worker, to_i64(2));", "eligible local scalar"),
    ("return n;", "task_cancel_pending(1);", "takes no arguments"),
])
def test_cooperative_scalar_boundary(tmp_path, body, call, message):
    source = tmp_path / "boundary.aev"
    source.write_text(f"func worker(n: i64): i64 {{ {body} }}\n{call}\n")
    p = subprocess.run([CLI, "check", source], capture_output=True, text=True, timeout=25)
    assert p.returncode != 0 and message in p.stderr, p


@pytest.mark.parametrize("flags", [
    ["--mode", "debug"], ["--mode", "release"], ["--mode", "release", "--sos"],
])
def test_private_worker_tracks_module_mangling(tmp_path, flags):
    # The same private source name in two modules must not cross-bind.
    module = """
import "std:task" as task;
func worker(n: i64): i64 { return n + to_i64(DELTA); }
func cooperative(n: i64): i64 {
    if (task_cancel_pending()) { return to_i64(0); }
    return n + to_i64(DELTA);
}
pub func run(n: i64): i64 {
    let p = task.open(2, 2);
    defer task.close_on_exit(p);
    let first = task_submit_i64(p, worker, n);
    let second = task_submit_cooperative_i64(p, cooperative, n);
    let left: i64 = 0;
    let right: i64 = 0;
    let a = task.wait_i64_for(p, first, 5000, ref left);
    let b = task.wait_i64_for(p, second, 5000, ref right);
    assert(a == task.WaitStatus.Ready);
    assert(b == task.WaitStatus.Ready);
    return left + right;
}
pub func pair(n: i64): i64 {
    let left: i64 = 0;
    let right: i64 = 0;
    assert(task_pair_i64(worker, n, n, ref left, ref right) == 0);
    return left + right;
}
"""
    (tmp_path / "left.aev").write_text(module.replace("DELTA", "1"))
    (tmp_path / "right.aev").write_text(module.replace("DELTA", "10"))
    (tmp_path / "main.aev").write_text("""
import "./left.aev" as l;
import "./right.aev" as r;
print l.run(to_i64(2)), r.run(to_i64(2)), l.pair(to_i64(2)), r.pair(to_i64(2));
""")
    (tmp_path / "aevix.toml").write_text('[build]\nentry = "main.aev"\n')
    exe = tmp_path / "private-worker"
    built = subprocess.run([CLI, "build", *flags, "-o", exe], cwd=tmp_path,
                           capture_output=True, timeout=90)
    assert built.returncode == 0, built.stderr.decode(errors="replace")
    checked = subprocess.run([exe], cwd=tmp_path, capture_output=True, timeout=12)
    assert (checked.returncode, checked.stdout, checked.stderr) == (0, b"6 24 6 24\n", b"")
