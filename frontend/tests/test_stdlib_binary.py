"""Compare native std:binary against Python integer byte vectors."""
import os
from pathlib import Path
import random
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))
STDLIB = ROOT / "stdlib"


def encode_varuint(number):
    data = bytearray()
    while number >= 128:
        data.append((number & 127) | 128)
        number >>= 7
    data.append(number)
    return bytes(data)


def expected_bytes(expression, raw):
    return [f"encoded = {expression}; assert(len(encoded) == {len(raw)});"] + [
        f"assert(byte_at(encoded, {i}) == {byte});" for i, byte in enumerate(raw)
    ]


def python_vectors():
    rng = random.Random(180)
    code = ['import "std:binary" as b;', 'let encoded = "";']
    for width in (2, 4, 8):
        bits = 8 * width
        for number in [0, 1, (1 << bits) - 1] + [rng.getrandbits(bits) for _ in range(4)]:
            code.append(f"let n{bits}_{number}: u{bits} = {number};")
            for order, flag in (("little", "Little"), ("big", "Big")):
                args = f"n{bits}_{number}, b.ByteOrder.{flag}"
                code.extend(expected_bytes(f"b.write_u{bits}({args})", number.to_bytes(width, order)))
    for i, number in enumerate([0, (1 << 64) - 1] + [2**k for k in range(7, 64, 7)] + [rng.getrandbits(64) for _ in range(8)]):
        code.append(f"let v{i}: u64 = {number};")
        raw = encode_varuint(number)
        code.extend(expected_bytes(f"b.write_varuint(v{i})", raw))
        code.append(
            f'match (b.read_varuint(encoded + "!", 0)) {{ '
            f"case Result.Ok(r): {{ assert(r.value == v{i}); assert(r.next == {len(raw)}); }} "
            "case Result.Err(issue): { exit(20); } }"
        )
    code.append('print "vectors ok";')
    return "\n".join(code) + "\n"


@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
@pytest.mark.parametrize("scenario", ["boundaries", "vectors"])
def test_stdlib_binary(tmp_path, mode, flags, scenario):
    if scenario == "boundaries":
        source = (Path(__file__).with_name("stdlib_binary") / "boundaries.aev").read_text(encoding="utf-8")
        expected = b"binary ok\n"
    else:
        source = python_vectors()
        expected = b"vectors ok\n"
    (tmp_path / "main.aev").write_text(source, encoding="utf-8")
    (tmp_path / "aevix.toml").write_text('[package]\nname = "stdlib_binary"\nversion = "1.0.0"\n', encoding="utf-8")
    env = dict(os.environ, AEVIX_STDLIB=str(STDLIB), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "check"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    check = subprocess.run([exe], cwd=tmp_path, capture_output=True, timeout=20)
    assert (check.returncode, check.stdout, check.stderr) == (0, expected, b"")
