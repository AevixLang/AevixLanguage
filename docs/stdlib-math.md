# std:math

[Русский](ru/stdlib-math.ru.md)

`int` is signed 32-bit. `float` and `f64` both mean binary64. The existing scalar builtins (`sqrt`, `sin`, `cos`, `tan`, `log`, `exp`, `floor`, `ceil`, `pow`, `abs`, `min`, `max`) are still available without an import. Nothing here enables fast-math.

| API | Contract |
|---|---|
| `pow_int(base, exp)` | Existing unchecked integer API; negative exponent exits with status 1. Exponent zero returns 1, including `0^0`. Use the checked versions when the result may not fit. |
| `checked_pow_int(base, exp)`, `checked_pow_i64(base, exp)` | Integer exponentiation with out-of-range or negative exponent reported as `ok=false`, `value=0`. Exact for representable outputs, including signed minima. The exponent is an `int` in both APIs. |
| `fact(n)` | Existing unchecked integer factorial; `0! = 1`. Negative input exits with status 1. |
| `checked_fact_int(n)`, `checked_fact_i64(n)` | Exact for 0–12 and 0–20 respectively; other values return `ok=false`, `value=0`. |
| `gcd(a,b)`, `lcm(a,b)` | Nonnegative results from signed `int` operands. Narrow overflow keeps the existing runtime error. GCD of two zeros is zero; LCM is zero if either input is zero. |
| `gcd_wide(a,b)`, `lcm_wide(a,b)` | Exact `i64` result for every pair of signed `int` operands, including the minimum value; these do not accept general `i64` arguments. |
| `checked_gcd(a,b)`, `checked_lcm(a,b)` | Non-trapping `int` result; overflow returns `ok=false`, `value=0`. |
| `checked_add_i64(a,b)`, `checked_mul_i64(a,b)` | Existing exact checked APIs, unchanged. |

Power still uses exponentiation by squaring (O(log exp)); it skips the unused final square and handles bases 0 and ±1 directly. GCD uses nonnegative 32-bit unsigned Euclidean remainders without narrowing the final magnitude into a signed integer early. LCM divides first and widens before the multiplication, so the intermediate cannot overflow i64 on two i32 inputs.

## Binary64 helpers

- `fused_multiply_add(x, y, z)` explicitly computes `x*y+z` with a single
  final binary64 rounding. It is not interchangeable with separate multiply
  and add operations and does not enable automatic fusion or fast-math.

- `is_nan_f64`, `is_finite_f64`, `is_infinite_f64` classify NaN, signed infinities and finite values (including both zeros and subnormals). They don't introduce a different comparison policy to the language.
- `hypot_f64(x,y)` scales before squaring to avoid avoidable overflow/underflow. A signed infinity in either operand returns positive infinity even when the other operand is NaN. Otherwise NaN propagates (no NaN payload guarantee). A pair of zeros returns positive zero. The result is not claimed to be correctly rounded for every input; final-range overflow can produce positive infinity.
- `checked_lerp_f64(a,b,t)` accepts finite endpoints and `0 <= t <= 1`. Other inputs return `ok=false`, `value=0.0`. For `t=0` or `t=1` the corresponding endpoint is returned exactly, including the sign of zero. It avoids subtracting opposite-sign values whose difference could exceed range and keeps the result inside the closed interval. No extrapolation or promise of correctly rounded interpolation.

These utilities are not arbitrary precision, a new signed-`i64` GCD/LCM, or a full libm replacement. Do not rely on unchecked power or factorial overflow behavior.
