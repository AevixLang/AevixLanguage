# Wait for an existing scalar task with a deadline

**English** · [Русский](ru/stdlib-task-wait.ru.md)

`std:task` is a bounded executor for checked scalar CPU functions. The new
`task.wait_i64_for(pool, job, timeout_ms, ref result): task.WaitStatus` waits
on the synchronous owner thread. The relative timeout is 0–60,000
milliseconds and uses a monotonic clock on macOS and Linux. A zero timeout
polls under the lock without waiting for a worker.

| Status | Consumes job | Writes result |
| --- | --- | --- |
| `Ready` | Yes | Yes |
| `Canceled` | Yes | No |
| `TimedOut` | No | No |
| `InvalidTimeout`, `InvalidHandle`, `Unavailable`, `SystemError` | No | No |

A terminal state observed with the pool lock takes precedence over a racing
deadline. Timeout is not cancellation; the job keeps its existing reservation
and may be collected or canceled afterwards. Cancellation only stops queued
work, and does not interrupt a running worker. Use `close` to drain and join
the pool; timing out does not shorten close or detach work. Only the owner
accesses the output reference. This API introduces neither background access
to arena values nor general async I/O.

The underlying builtin `task_wait_i64_for` returns the existing scalar ABI's
0 (ready), 1 (canceled), 2 (timed out), −1 (invalid timeout), −2 (invalid
handle), −3 (unsupported), or −4 (clock/condition failure). Prefer the typed
standard-library wrapper.
