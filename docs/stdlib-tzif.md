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
- At the **last transition instant and thereafter**, this implementation
  returns `OutsideTable`: RFC 9636 requires a POSIX tail for that range,
  and this version does not evaluate it. A nonempty tail is recognized
  but never interpreted. With no transitions and an empty tail, type 0
  is valid for all seconds unless marked `-00`. With no transitions and
  a nonempty tail, every query returns `OutsideTable`.

Limits: 256 KiB for input, 8192 transitions, 256 type records, 4096 bytes
of designations, and a 1024-byte footer body. This profile restricts
referenced designations to printable ASCII and up to 64 bytes, and
offsets to −89,999 through +93,599 seconds. Malformed bounds, unsorted
transitions, invalid indices, and invalid flags are rejected. This is a
historical reader, not full IANA timezone support; no future rule
evaluation, local-to-UTC ambiguous/gap resolution, zone database updates
or trust policy is included.
