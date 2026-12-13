# Gregorian calendar dates (development)

**English** · [Русский](ru/stdlib-calendar.ru.md)

Import `std:calendar` for civil dates in the proleptic Gregorian
calendar. `Date { year, month, day }` supports years 0001–9999.
It contains no time of day, UTC offset or time-zone information.

- `parse_date` accepts exactly ten ASCII characters, `YYYY-MM-DD`,
  with no trailing space. It distinguishes an invalid spelling from
  a day that does not exist. `format_date` emits the same form.
- `to_epoch_day` and `from_epoch_day` use a signed count of civil
  days, with 1970-01-01 as zero. They do not measure seconds or
  assume anything about local midnight.
- `add_days` moves in that calendar and returns `Range` rather than
  clamping an out-of-range date. February has 29 days in years
  divisible by 4, except century years not divisible by 400.
- `valid`, `is_leap_year` and `days_in_month` support validation.
  For an unsupported year or month, `days_in_month` returns zero.

This is not a time-zone database or wall-clock API. Use `std:time`
for monotonic durations and sleep.
