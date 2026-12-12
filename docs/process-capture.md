# Run a child process

`std:process.run(executable, arguments, timeout_ms, max_bytes_per_stream)`
runs a program directly. Give it an absolute or relative path with a slash
and a string array of separate arguments. The command does not search
`PATH`, expand wildcards or variables, interpret shell syntax, or forward
stdin. The child inherits the working directory and environment, but no
other open descriptors.

```aev
import "std:process" as process;

let output = process.run("/usr/bin/printf", ["%s", "Hello from Aevix"], 1000, 8192);
if (output.state == process.ProcessState.Exited && output.detail == 0) {
    print output.stdout;
}
```

`ProcessOutput` keeps stdout and stderr separately, with exact bytes. When
`state` is `Exited`, `detail` is the exit code (which can be nonzero);
for `Signaled` it is the signal number. `SpawnFailed` reports a path or
launch error as an OS error number. A child exiting with 127 is not
automatically interpreted as a launch error.

A timeout from 1 to 60,000 milliseconds is required. Each stream has its
own limit, from 0 to 1,048,576 bytes. Reaching more than the limit or timing
out stops the capture and terminates the child process group; output may
be partial. Arguments must not contain NUL bytes. Up to 64 arguments and
256 KiB of argument storage are supported. Output strings live in the
calling arena. This is a synchronous API on the supported Mac/Linux hosts,
not a general background-task runtime.
