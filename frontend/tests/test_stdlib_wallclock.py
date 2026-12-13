"""Independent datetime cross-check of UTC wall clock and fixed projections."""
import datetime as dt
import os
from pathlib import Path
import subprocess
import time

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))
FIXTURE = Path(__file__).with_name("stdlib_wallclock") / "probe.aev"

UTC = dt.timezone.utc
EPOCH = dt.datetime(1970, 1, 1, tzinfo=UTC)
NANOS = 1_000_000_000


def build_source():
    cases = (
        (dt.datetime(1969, 12, 31, 23, 59, 59, tzinfo=UTC), 500_000_000, 30),
        (dt.datetime(1970, 1, 1, tzinfo=UTC), 1, -30),
        (dt.datetime(2000, 2, 29, 23, 30, tzinfo=UTC), 86, 345),
        (dt.datetime(1900, 3, 1, 0, 15, tzinfo=UTC), 0, -30),
        (dt.datetime(2099, 12, 31, 23, 59, tzinfo=UTC), 999_999_999, 1439),
        (dt.datetime(2024, 3, 1, tzinfo=UTC), 123_456_789, -1439),
        (dt.datetime(1, 1, 1, tzinfo=UTC), 0, 0),
        (dt.datetime(9999, 12, 31, 23, 59, 59, tzinfo=UTC), 999_999_999, 0),
    )
    lines = [FIXTURE.read_text(encoding="utf-8")]
    for utc, nano, offset in cases:
        delta = utc - EPOCH
        civil = utc.astimezone(dt.timezone(dt.timedelta(minutes=offset)))
        components = (civil.year, civil.month, civil.day, civil.hour,
                      civil.minute, civil.second, nano, offset)
        numerals = ", ".join(map(str, components))
        lines.append(
            f"check_offset(clock.Instant {{ to_i64({delta.days}) * to_i64(86400) + "
            f"to_i64({delta.seconds}), {nano} }}, {offset}, clock.FixedDateTime {{ {numerals} }});"
        )
    lines += ["""
match (clock.now_utc()) {
    case Result.Ok(value): { print value.seconds, value.nanoseconds; }
    case Result.Err(problem): { exit(20); }
}
"""]
    return "\n".join(lines)


@pytest.mark.skipif(os.name != "posix", reason="POSIX CLOCK_REALTIME test")
@pytest.mark.parametrize("mode,flags", [("debug", ()), ("release", ()), ("release", ("--sos",))])
def test_wallclock_and_fixed_offsets(tmp_path, mode, flags):
    (tmp_path / "main.aev").write_text(build_source(), encoding="utf-8")
    (tmp_path / "aevix.toml").write_text(
        '[package]\nname = "stdlib_wallclock"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    env = dict(os.environ, AEVIX_STDLIB=str(ROOT / "stdlib"), AEVIX_OBJECT_CACHE="0")
    env.pop("AEVIX_SOS", None)
    exe = tmp_path / "wallclock_probe"
    build = subprocess.run(
        [CLI, "build", "--mode", mode, *flags, "-o", exe],
        cwd=tmp_path, env=env, capture_output=True, timeout=90,
    )
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    before = time.time_ns()
    run = subprocess.run([exe], cwd=tmp_path, capture_output=True, timeout=10)
    after = time.time_ns()
    assert (run.returncode, run.stderr) == (0, b"")
    seconds, nanos = map(int, run.stdout.split())
    assert 0 <= nanos < NANOS
    observed = seconds * NANOS + nanos
    assert min(before, after) - 10 * NANOS <= observed <= max(before, after) + 10 * NANOS
