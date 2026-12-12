# CSV (development)

**English** · [Русский](ru/stdlib-csv.ru.md)

Import `std:csv` explicitly. It is not part of the unqualified `std:`
umbrella. This is the bounded in-memory codec, not the streaming interface.

```aev
import "std:csv" as csv;

let next = 0;
match (csv.read_record("name,score\r\nRin,12\r\n", ref next)) {
    case Result.Ok(row): {
        match (row) {
            case Option.Some(fields): { print fields[0], fields[1]; }
            case Option.None: { print "EOF"; }
        }
    }
    case Result.Err(problem): { print "CSV error at byte", problem.position; }
}
```

- `read_record(source, ref offset)` uses a zero-based byte offset. Start
  at zero and pass the new offset back with the same source. Successful
  reads advance it; EOF and errors do not. It does not check whether an
  arbitrary offset is aligned to a record.
- `write_record(fields)` outputs exactly one CRLF-terminated row. It
  quotes commas, CR/LF and quotes, and doubles embedded quotes.
- LF, CRLF and a final row without a terminator are valid. A bare CR
  outside quotes is invalid. A blank line is one empty field and empty
  input has no rows. Embedded newlines and arbitrary bytes are preserved.
- Input and each encoded output row are capped at 1 MiB. A record has
  1–1,024 fields; an attempt to write an empty field slice is an error.
- Match on `CsvIssue.code`. Its `position` is a byte offset for reading
  and a zero-based field index for writing. An unclosed quote points at
  the end of input. The reader does not interpret headers.
- Results have the lifetime of the arena that produced them. CSV
  escaping is not spreadsheet formula sanitization.

[Streaming CSV](stdlib-csv-stream.md) reads records from a bounded source.
