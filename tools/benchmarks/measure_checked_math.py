"""Interleaved native timings. Build binaries before running this harness."""
import argparse
import random
import statistics
import subprocess
import time

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("baseline")
parser.add_argument("candidate")
parser.add_argument("--count", type=int, default=12_000_000)
parser.add_argument("--repeat", type=int, default=7)
args = parser.parse_args()
rng = random.Random(185)

for case in ("add", "mul"):
    times = ([], [])
    expected = None
    for round in range(args.repeat + 1):
        order = [0, 1]
        rng.shuffle(order)
        for side in order:
            started = time.perf_counter()
            result = subprocess.run(
                [(args.baseline, args.candidate)[side], str(args.count), case],
                check=True, capture_output=True, timeout=30,
            )
            elapsed = time.perf_counter() - started
            assert not result.stderr, result.stderr
            if expected is None:
                expected = result.stdout
            assert result.stdout == expected, (case, expected, result)
            if round:
                times[side].append(elapsed)
    old, new = map(statistics.median, times)
    print(f"{case}: median {old:.5f}s → {new:.5f}s, {old/new:.3f}x; output={expected.decode().strip()!r}")
    for label, series in zip(("baseline", "candidate"), times):
        print(f"  {label}: " + " ".join(f"{item:.5f}" for item in series))
