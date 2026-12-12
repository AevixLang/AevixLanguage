# Checked integer arithmetic

`std:math` provides `checked_add_i64(a, b)` and `checked_mul_i64(a, b)`.
Their result has `ok` and `value` fields. If the mathematical result is outside
the signed 64-bit range, `ok` is false and `value` is zero. These functions do
not terminate the process on overflow. They do not change the behavior of
ordinary addition, multiplication, or checked integer division.

```aevix
import "std:math" as math;
let total: i64 = 9223372036854775807;
let step: i64 = 1;
let sum = math.checked_add_i64(total, step);
if (!sum.ok) {
    stderr_line("total is outside i64");
    exit(2);
}
print sum.value;
```

On the native LLVM backend the checked operations use the compiler's signed
overflow intrinsics. No division is used to check multiplication. The result
contract stays the same: overflow returns false and zero.

For floating-point math, `std:math.fused_multiply_add(x, y, z)` explicitly
computes `x*y+z` with one final rounding. It can produce a different (more
accurate) value than separate multiplication and addition near cancellation.
Ordinary expressions are not implicitly rewritten to use it; this does not
enable fast-math.

## Reproducing the native benchmark

Build [checked_math.aev](../tools/benchmarks/checked_math.aev) twice in release
mode, with the baseline and candidate toolchains or standard libraries. Then
pass the two executable paths to
[measure_checked_math.py](../tools/benchmarks/measure_checked_math.py).
The script excludes compilation, warms both binaries, interleaves their
runs, and verifies that the output checksums and successful-operation
counts agree. Run on a quiet machine. Results are specific to the workload,
backend, flags and host; they are not estimates for other math functions.
