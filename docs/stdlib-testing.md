# std:testing

`aevix test` already discovers test programs listed in the manifest, compiles
them, runs each in a process with a timeout, checks configured stdout/exit
expectations, and can report JSON. This module covers the missing in-program
piece: several non-aborting assertions, exact byte comparisons, and a summary
that maps to the existing test process's exit status. It does not discover
files, register callbacks, mock functions, or replace a normal `assert`.

```aevix
import "std:testing" as tests;
let tally = tests.test_tally();
tests.test_check_bytes(ref tally, "greeting", "Hello", "Hello");
tests.test_check(ref tally, "math", 2 + 2 == 4);
exit(tests.test_finish(ref tally));
```

All assertion functions return a boolean and update the explicitly supplied
tally. Passing checks are quiet. A failing byte comparison reports the first
different byte (zero-based offset and numeric values), or the differing
lengths if one is an exact prefix. This compares bytes, not normalized
Unicode, and works with embedded zero. It does not log the full payload, but
labels and reported mismatch bytes are still visible. Avoid using secrets.

`test_check_ok<T,E>` and `test_check_err<T,E>` check which tagged
`Result<T,E>` variant was returned. They do not compare or render arbitrary
payloads. For specific typed errors or compound success values, match the
result, compare the relevant fields, then pass the boolean to `test_check`.
See the offline typed-error fixture for an enum example.

`test_status` reads status without output. `test_finish` writes one summary
and returns 0 (all checks passed, also valid for an empty tally), 1 (one or
more checks failed), or 2 (a diagnostic could not be written). It never exits
the process on its own. Call it once at the end and pass its result to
`exit` (or return it from the test program). Tally copies are independent;
passing the same tally to multiple threads is not supported. Diagnostics use
`std:log` escaping, truncate each label to 160 raw bytes plus an ellipsis,
and write only to stderr.
