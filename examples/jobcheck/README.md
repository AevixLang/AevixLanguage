# Jobcheck: a two-package Aevix workspace

Run a local program and preserve its stdout, with a deadline and an output
limit. There is no shell interpretation. The CLI depends on `job_policy`,
an independent Aevix library locked to the sibling project. Both packages
can be built or tested independently.

```sh
cd examples/jobcheck
aevix workspace sync --locked --offline
aevix workspace test
cd cli
aevix run -- 1000 /usr/bin/printf '%s\n' 'literal ; *'
aevix run -- 100 /bin/sleep 3   # exits 124
```

The example targets macOS and Linux. It uses system programs only as test
fixtures; replace the executable path and its arguments to run another
local program. Both example packages are entirely Aevix.
