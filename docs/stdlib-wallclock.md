# UTC wall clock and fixed offsets

**English** · [Русский](ru/stdlib-wallclock.ru.md)

`std:datetime.now_utc()` makes one POSIX wall-clock observation and returns
`Result<Instant, ClockError>`. On macOS ARM64 and Linux x86-64 it calls
`clock_gettime(CLOCK_REALTIME)`. It reads neither a timezone nor the
network and never synthesizes a timestamp on failure.

```aevix
import "std:datetime" as clock;

match (clock.now_utc()) {
    case Result.Ok(instant): {
        match (clock.format_rfc3339(instant)) {
            case Result.Ok(text): { print text; }
            case Result.Err(problem): { exit(2); }
        }
    }
    case Result.Err(problem): { exit(1); }
}
```

`Instant.seconds` is a signed i64 count of Unix seconds;
`Instant.nanoseconds` is the nonnegative fractional remainder below one
second. For example, `(-1, 500000000)` is half a second before the Unix
epoch. Nanosecond units are not a guarantee of clock precision. A clock
value can lie outside the civil year range 1–9999, in which case formatting
returns a range error. Leap seconds are not represented separately.

`ClockError` distinguishes a missing provider or clock (`Unavailable`),
an OS failure (`System`), and an invalid sample (`InvalidReading`).
The OS can adjust realtime backward or forward. Use
`std:time.monotonic_ns()` for elapsed time, retries and deadlines.

## Structured fixed offsets

RFC 3339 parsing already handles explicit numeric offsets. The structured
API avoids first formatting the original fields as text:

- `to_fixed_offset(instant, offset_minutes)` returns a `FixedDateTime`
  with Gregorian year, month, day, hour, minute, second, nanoseconds and
  the supplied offset.
- `from_fixed_offset(value)` converts those fields back to an
  `Instant`. Both sides validate dates, nanoseconds and the year range
  1–9999; an offset that crosses the range returns a typed error.
- An offset is minutes east of UTC, from −1439 to +1439. For instance,
  `+330` represents `+05:30`. A fixed offset does not change with date
  or region; the caller must pass it explicitly.

There are no IANA zone names, daylight-saving rules, local timezone
discovery or implicit timezone defaults here. See the [future IANA
plan](timezone-iana-plan.md).
