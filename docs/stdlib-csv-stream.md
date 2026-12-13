# Streaming CSV records (development)

**English** · [Русский](ru/stdlib-csv-stream.ru.md)

Import `std:csv_stream` for repeated bounded reads from memory or from
an externally owned file. The CSV grammar is the same as
[the in-memory codec](stdlib-csv.md). Quoted newlines and CRLF may be split
across read chunks. The underlying [byte stream](stdlib-stream.md) does
not add threading or nonblocking I/O.

- `from_memory(bytes, chunk_bytes, record_bytes)` creates a reader at
  the start of the supplied bytes. `borrow_file(file.token, chunk_bytes,
  record_bytes)` starts at the file's current read position; the caller
  still owns and closes the file. Do not copy a live CSV reader or read
  the same handle elsewhere while it is in use: the reader buffers bytes.
- Chunk size: 1–65,536 bytes. Encoded record size, including a terminating
  LF or CRLF when present: 1–1,048,576 bytes. Only one chunk buffer and
  one raw record buffer are retained between calls. Total input is not
  limited to a single record's bound. An invalid constructor limit is
  reported by the first call to `next` without consuming input.
- `next(ref reader)` returns `Ok(Some(fields))`, `Ok(None)` at end, or a
  typed `StreamCsvIssue`. Its position is zero-based and relative to the
  beginning of the reader, even if a file was already partway consumed.
  A read or parse failure stops that reader; subsequent calls report
  `Stopped` rather than attempting to resynchronize.
- Process each returned row in an `epoch` to reclaim output storage
  between records. Construct the reader, and any borrowed input, in an
  outer scope. Field bytes are not normalized. This module reads rows;
  use `std:csv.write_record` and an explicit file sink to write them.

[Chunk-boundary tests](../frontend/tests/stdlib_csv_stream/boundaries.aev) ·
[Large-file example](../frontend/tests/stdlib_csv_stream/large_file.aev)
