# Hash-map acceptance fixtures

* `record_value.aev` is part of the quick native Python suite. That suite
  supplies an independent `owner.aev` with the nominal key and checks
  optimized and unoptimized execution.
* `near_capacity.aev` is a separate stress gate; do not run it in parallel
  with native compiler suites. It reaches the actual limit, checks rejection
  without mutation, replacement at the limit, a wrapped probe through
  the occupied prefix, zero versus absent, backward-shift deletion,
  reuse of a freed slot, and clear/reinsert.

With the candidate Aevix on PATH and from the repository root, run the
stress gate in each release environment:

```sh
work=$(mktemp -d)
source=frontend/tests/stdlib_hash_map/near_capacity.aev
aevix build "$source" --mode debug -o "$work/map-debug"
"$work/map-debug"
aevix build "$source" --mode release -o "$work/map-release"
"$work/map-release"
aevix build "$source" --mode release --sos -o "$work/map-sos"
"$work/map-sos"
```

All three binaries must exit zero with exactly `map-near-capacity-ok`
and a newline. Source is a single explicit file; the candidate needs the
matching `std:hash_map` installed.
