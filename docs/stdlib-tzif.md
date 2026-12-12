# Historical TZif data

**English** · [Русский](ru/stdlib-tzif.ru.md)

`std:tzif` reads bounded binary TZif v2/v3 data and resolves historical
UTC offsets without using the local timezone. The input is bytes, not a
zone name. There is no filesystem access, lookup by name, or host timezone
detection. Obtain the data from a trusted source; TZif does not authenticate
the bytes it carries. See [RFC 9636](https://www.rfc-editor.org/rfc/rfc9636.html).

```aevix
import "std:tzif" as tzif;

func show_offset(bytes: string, seconds: i64) {
    let zone = tzif.parse(bytes);
    if (zone.status != tzif.Error.Ok) { exit(1); }
    match (tzif.lookup(zone, seconds)) {
        case Result.Ok(local): { print local.utc_offset_seconds, local.designation; }
        case Result.Err(problem): { exit(2); }
    }
}
```

- `parse(bytes)` returns a `Zone` whose `status` is typed. Preserve a
  successful Zone unmodified. Its bytes share the usual arena lifetime.
  The parser structurally skips the compatibility 32-bit block and
  validates the authoritative wide block. Leap-second tables and v1/v4
  are explicitly unsupported.
- `lookup(zone, seconds)` uses signed i64 Unix seconds and binary search.
  On success, `Offset` contains signed seconds **east of UTC**, an
  `is_dst` indicator and a display designation. Seconds preserve
  historical offsets that are not whole minutes. A designation is not
  a time zone ID and should not be used to identify one.
- Before the first transition the reader uses type 0. At an interior
  transition its new type takes effect immediately. A type labeled
  `-00` specifically returns `UnknownLocalTime`.
- At the **last transition instant and thereafter**, the reader accepts
  only a verified constant POSIX footer. If the last type does not agree
  with that footer's offset, designation and non-DST flag, the file is
  malformed. A missing footer or unsupported rule returns
  `OutsideTable` without extrapolating. With no transitions, a verified
  constant footer applies to all seconds; with an empty footer, type 0
  applies except for `-00`.

A supported footer is exactly one standard-time designation and offset:
an ASCII letter name or a name in angle brackets (ASCII letters, digits,
plus/minus), each 3–64 bytes, followed by `[+-]h[h][:mm[:ss]]`. Hours
are limited to 0–24, minutes and seconds to 0–59. POSIX specifies the
amount added to local time to obtain UTC, so the API reverses that sign.
Thus `UTC0` yields zero and `<+03>-3` yields +10,800 seconds east of UTC.
Any leftover bytes, including an abbreviation or rule for DST, make the
footer unsupported rather than allowing a partial parse. Historical
queries still use the validated transition table.

Limits: 256 KiB for input, 8192 transitions, 256 type records, 4096 bytes
of designations, and a 1024-byte footer body. This profile restricts
referenced designations to printable ASCII and up to 64 bytes, and
offsets to −89,999 through +93,599 seconds. Malformed bounds, unsorted
transitions, invalid indices, and invalid flags are rejected. This is a
historical reader with constant zones, not full IANA timezone support; no
future daylight-saving rule evaluation, local-to-UTC ambiguous/gap resolution, zone database updates
or trust policy is included.
