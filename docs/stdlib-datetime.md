# UTC timestamps

**English** · [Русский](ru/stdlib-datetime.ru.md)

`std:datetime` converts between Gregorian UTC dates, Unix timestamps and
a strict RFC 3339 subset. It does **not** read the system wall clock.
`std:time` is separate and provides monotonic clocks for measuring durations.

```aevix
import "std:datetime" as clock;

match (clock.parse_rfc3339("2024-03-01T00:15:00.125+05:30")) {
    case Result.Ok(instant): {
        match (clock.format_rfc3339(instant)) {
            case Result.Ok(text): { print text; }
            case Result.Err(problem): { exit(2); }
        }
    }
    case Result.Err(problem): { exit(1); }
}
// 2024-02-29T18:45:00.125Z
```

- `Instant { seconds: i64, nanoseconds: int }` uses signed Unix seconds and
  a nonnegative fractional remainder from 0 to 999,999,999. For example,
  `(-1, 500000000)` is half a second before the epoch.
- `UtcDateTime` stores year, month, day, hour, minute, second and nanoseconds.
  `from_utc(value)` converts it to an instant, and `to_utc(instant)` does
  the inverse. Both use the proleptic Gregorian calendar for years 1–9999.
- `parse_rfc3339(text)` requires an uppercase `T`, seconds and an explicit
  uppercase `Z` or signed `±HH:MM` offset. The optional fraction has one
  to nine decimal digits. There is no whitespace trimming or precision loss.
- `format_rfc3339(instant)` emits uppercase UTC with `Z`, dropping the
  original offset. It omits a zero fraction and removes trailing zero digits
  from any nonzero fraction.

Every operation returns a `Result<…, TimeError>`. Errors distinguish malformed
format, invalid dates, invalid clock values or nanoseconds, invalid/unsupported
offsets and instants that normalize outside years 1–9999. The Unix range is
−62,135,596,800 through 253,402,300,799 seconds, inclusive (with supported
fractional remainders for both). The range is checked before narrowing values.

This profile rejects leap seconds, year 0000, lowercase separators, offset
`-00:00` (RFC 3339's unknown local offset), and fractions longer than nine
digits. Fixed offsets do not consult any timezone database, daylight-saving
rules or local environment. When you need civil-date calculations without a
time or offset, use [`std:calendar`](stdlib-calendar.md).
