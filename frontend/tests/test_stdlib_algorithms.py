"""Native std:algorithms against independent Python collection/search oracles."""
from bisect import bisect_left, bisect_right
from collections import deque
import heapq
import os
from pathlib import Path
import random
import subprocess

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))
STDLIB = Path(os.environ.get("AEVIX_STDLIB", ROOT / "stdlib"))


def oracle_program():
    out = [(HERE / "stdlib_algorithms" / "checks.aev").read_text(encoding="utf-8")]
    rng = random.Random(180)
    q = deque()
    for _ in range(100):
        state = rng.randrange(6)
        value = rng.randrange(-8, 9)
        if state < 2:
            func = ("deque_push_front", "deque_push_back")[state]
            expected = "Full" if len(q) == 7 else "Added"
            if expected == "Added":
                (q.appendleft, q.append)[state](value)
            out.append(f"assert(a.{func}<int>(ref q, {value}) == a.PutStatus.{expected});")
        elif state < 4:
            func = ("deque_pop_front", "deque_pop_back")[state - 2]
            expected = (q.popleft, q.pop)[state - 2]() if q else None
            if expected is None:
                out.append(f"none(a.{func}<int>(ref q));")
            else:
                out.append(f"some(a.{func}<int>(ref q), {expected});")
        else:
            func = ("deque_front", "deque_back")[state - 4]
            expected = q[0 if state == 4 else -1] if q else None
            out.append(f"none(a.{func}<int>(q));" if expected is None else
                       f"some(a.{func}<int>(q), {expected});")
        out.append(f"assert(a.deque_len<int>(q) == {len(q)});")

    heap = []
    for _ in range(100):
        state = rng.randrange(3)
        if state < 2:
            value = rng.randrange(-9, 10)
            status = "Full" if len(heap) == 9 else "Added"
            if status == "Added":
                heapq.heappush(heap, value)
            out.append(f"assert(a.heap_push<int>(ref h, {value}) == a.PutStatus.{status});")
        else:
            out.append(f"some(a.heap_pop<int>(ref h), {heapq.heappop(heap)});" if heap else
                       "none(a.heap_pop<int>(ref h));")
        out.append(f"assert(a.heap_len<int>(h) == {len(heap)});")
        out.append(f"some(a.heap_peek<int>(h), {heap[0]});" if heap else
                   "none(a.heap_peek<int>(h));")
    for value in sorted(heap):
        out.append(f"some(a.heap_pop<int>(ref h), {value});")
    out.append("none(a.heap_pop<int>(ref h));")

    numbers = [rng.randrange(-9, 10) for _ in range(64)] + [2147483647, -2147483647]
    ordered = sorted(numbers)
    out.append("let values = new int[66];")
    for i, value in enumerate(numbers):
        out.append(f"values[{i}] = {value};")
    out.append("assert(a.sort_in_place<int>(values));")
    for i, value in enumerate(ordered):
        out.append(f"assert(values[{i}] == {value});")
    for key in list(range(-11, 12)) + [-2147483647, 2147483647]:
        lower = bisect_left(ordered, key)
        upper = bisect_right(ordered, key)
        out.append(f"assert(a.lower_bound<int>(values, {key}) == {lower});")
        out.append(f"assert(a.upper_bound<int>(values, {key}) == {upper});")
        out.append(f"some(a.binary_find<int>(values, {key}), {lower});" if lower < upper else
                   f"none(a.binary_find<int>(values, {key}));")
    out.append('print "algorithms ok";')
    return "\n".join(out) + "\n"


@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_native_algorithms(tmp_path, mode, flags):
    (tmp_path / "main.aev").write_text(oracle_program(), encoding="utf-8")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_algorithms"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=str(STDLIB), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    executable = tmp_path / "probe"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", executable],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    check = subprocess.run([executable], cwd=tmp_path, capture_output=True, timeout=10)
    assert (check.returncode, check.stdout, check.stderr) == (0, b"algorithms ok\n", b"")
