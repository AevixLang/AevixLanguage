"""Exact integer and binary64 oracles for the additive std:math surface."""
import decimal
import math
import os
from pathlib import Path
import random
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))
STDLIB = Path(os.environ.get("AEVIX_STDLIB", ROOT / "stdlib"))
INT32_MIN, INT32_MAX = -(1 << 31), (1 << 31) - 1
INT64_MIN, INT64_MAX = -(1 << 63), (1 << 63) - 1

F64 = r'''
let op = arg(0);
let a = to_float(arg(1));
let b = to_float(arg(2));
if (op == "classes") {
    assert(m.is_nan_f64(a) == (arg(3) == "nan"));
    assert(m.is_infinite_f64(a) == (arg(3) == "inf"));
    assert(m.is_finite_f64(a) == (arg(3) == "finite"));
}
if (op == "hypot") {
    let n = m.hypot_f64(a, b);
    let kind = arg(3);
    if (kind == "nan") { assert(m.is_nan_f64(n)); }
    if (kind == "inf") {
        assert(m.is_infinite_f64(n) && n > 0.0);
    }
    if (kind == "finite") {
        assert(n > 0.0 && n >= to_float(arg(4)) && n <= to_float(arg(5)));
    }
    if (kind == "positive-zero") {
        assert(n == 0.0 && 1.0 / n > 0.0);
    }
}
if (op == "lerp") {
    let t = to_float(arg(3));
    let n = m.checked_lerp_f64(a, b, t);
    let kind = arg(4);
    if (kind == "invalid") { assert(!n.ok && n.value == 0.0); }
    if (kind == "finite") {
        assert(n.ok && n.value >= to_float(arg(5)) && n.value <= to_float(arg(6)));
        assert((a <= n.value && n.value <= b) || (b <= n.value && n.value <= a));
    }
    if (kind == "negative-zero") {
        assert(n.ok && n.value == 0.0 && 1.0 / n.value < 0.0);
    }
}
print "math ok";
'''


def source():
    statements = ['import "std:math" as m;', 'if (arg(0) == "integer") {']
    ordinal = 0

    def checked(call, expected, bits):
        nonlocal ordinal
        ordinal += 1
        limit = (1 << (bits - 1))
        ok = -limit <= expected < limit
        width = "i64" if bits == 64 else "int"
        token = f"result_{ordinal}"
        statements.extend([
            f"let {token} = {call};",
            f"let expected_{ordinal}: {width} = {expected if ok else 0};",
            f'if ({"!" if ok else ""}{token}.ok || {token}.value != expected_{ordinal}) '
            f'{{ print {ordinal}; exit(2); }}',
        ])

    rng = random.Random(180)
    pairs = [(0, 0), (0, INT32_MIN), (INT32_MIN, INT32_MIN),
             (INT32_MIN, -1), (-1, INT32_MIN), (1, INT32_MAX),
             (-6, -8), (6, -8), (INT32_MAX, INT32_MAX-1)]
    pairs += [(rng.randint(INT32_MIN, INT32_MAX), rng.randint(INT32_MIN, INT32_MAX)) for _ in range(16)]
    for i, (a, b) in enumerate(pairs):
        for function in ("gcd", "lcm"):
            expected = getattr(math, function)(a, b)
            statements += [
                f"let exact_{function}_{i}: i64 = {expected};",
                f"assert(m.{function}_wide({a}, {b}) == exact_{function}_{i});",
            ]
            checked(f"m.checked_{function}({a}, {b})", expected, 32)

    for i, (base, exp) in enumerate([
        (0, 0), (0, INT32_MAX), (1, INT32_MAX), (-1, INT32_MAX), (-1, INT32_MAX-1),
        (2, 30), (2, 31), (-2, 31), (-2, 32), (2, 62), (2, 63), (-2, 63), (-2, 64),
        (INT32_MIN, 1), (INT32_MAX, 1), (INT64_MIN, 1), (INT64_MIN, 2),
        (INT64_MAX, 0), (INT64_MAX, 1), (2, -1), (0, -1),
    ] + [(rng.randint(-10, 10), rng.randint(0, 33)) for _ in range(12)]):
        # Never construct a huge Python integer for exponent INT_MAX.
        expected = pow(base, exp) if exp >= 0 else INT64_MAX + 1
        statements.append(f"let wide_base_{i}: i64 = {base};")
        checked(f"m.checked_pow_i64(wide_base_{i}, {exp})", expected, 64)
        if INT32_MIN <= base <= INT32_MAX:
            checked(f"m.checked_pow_int({base}, {exp})", expected, 32)
            if INT32_MIN <= expected <= INT32_MAX:
                statements.append(f"assert(m.pow_int({base}, {exp}) == {expected});")

    for n in (-1, 0, 1, 2, 10, 12, 13, 19, 20, 21, INT32_MAX):
        expected = math.factorial(n) if 0 <= n <= 20 else INT64_MAX + 1
        checked(f"m.checked_fact_int({n})", expected, 32)
        checked(f"m.checked_fact_i64({n})", expected, 64)
    statements.append('}')
    return "\n".join(statements) + "\n" + F64


def bounds(value, ulps=4):
    lo = hi = value
    for _ in range(ulps):
        lo = math.nextafter(lo, -math.inf)
        hi = math.nextafter(hi, math.inf)
    return [repr(lo), repr(hi)]


def float_cases():
    largest = float.fromhex("0x1.fffffffffffffp+1023")
    tiny = float.fromhex("0x0.0000000000001p-1022")
    for number, kind in [
        (math.nan, "nan"), (-math.inf, "inf"), (math.inf, "inf"), (-0.0, "finite"),
        (largest, "finite"), (-largest, "finite"), (tiny, "finite"), (0.25, "finite"),
    ]:
        yield ["classes", repr(number), "0", kind]
    for a, b in [
        (3.0, 4.0), (-3.0, -4.0), (-0.0, -0.0),
        (1e300, 1e300), (largest, largest), (tiny, tiny), (1.0, tiny),
        (1e-300, -1e-300), (math.inf, math.nan), (-math.inf, math.nan),
        (math.nan, math.inf), (math.nan, 2.0), (1e200, -1e200), (1e308, 1e307),
    ]:
        value = math.hypot(a, b)
        prefix = ["hypot", repr(a), repr(b)]
        if math.isnan(value):
            yield prefix + ["nan"]
        elif math.isinf(value):
            yield prefix + ["inf"]
        elif value == 0.0:
            yield prefix + ["positive-zero"]
        else:
            yield prefix + ["finite", *bounds(value)]
    for a, b, t in [
        (0.0, 10.0, 0.25), (10.0, 0.0, 0.25), (-largest, largest, 0.5),
        (largest, largest / 2, 0.27), (-largest, -largest / 2, 0.99),
        (1e300, 1e300, 0.3), (0.0, tiny, 1.0), (-0.0, 3.0, 0.0),
        (3.0, -0.0, 1.0), (math.inf, 1.0, 0.0), (1.0, math.nan, 0.5),
        (1.0, 2.0, math.nan), (1.0, 2.0, math.inf), (1.0, 2.0, -0.1), (1.0, 2.0, 1.1),
    ]:
        prefix = ["lerp", repr(a), repr(b), repr(t)]
        if not math.isfinite(a) or not math.isfinite(b) or not 0 <= t <= 1:
            yield prefix + ["invalid"]
        elif (t == 0 and math.copysign(1, a) < 0 and a == 0) or (t == 1 and math.copysign(1, b) < 0 and b == 0):
            yield prefix + ["negative-zero"]
        else:
            with decimal.localcontext() as ctx:
                ctx.prec = 1100
                x, y, pos = [decimal.Decimal.from_float(v) for v in (a, b, t)]
                value = float((1 - pos) * x + pos * y)
            yield prefix + ["finite", *bounds(value)]


@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_native_math_oracles(tmp_path, mode, flags):
    (tmp_path / "main.aev").write_text(source(), encoding="utf-8")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "math_oracles"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=str(STDLIB), AEVIX_OBJECT_CACHE="0", LC_ALL="C")
    env.pop("AEVIX_SOS", None)
    executable = tmp_path / ("oracle.exe" if os.name == "nt" else "oracle")
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", executable],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, (build.stdout, build.stderr)
    for args in [["integer"], *float_cases()]:
        run = subprocess.run([executable, *args], cwd=tmp_path, env=env, capture_output=True, timeout=10)
        assert (run.returncode, run.stdout, run.stderr) == (0, b"math ok\n", b""), args
