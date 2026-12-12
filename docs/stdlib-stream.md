# Common byte reads (development)

**English** · [Русский](ru/stdlib-stream.ru.md)

`std:stream` presents memory and file input through one bounded chunk
contract. It does not introduce tasks, async I/O or a background thread.

- `stream.from_memory(bytes)` creates a reader at byte zero. A copied
  memory reader gets its own cursor and sees the same immutable bytes.
- `stream.borrow_file(file.token)` adapts an already owned
  `std:io.InputFile`. A copy shares the underlying file position; a
  reader does not duplicate or close the handle. Close the owning file
  separately and do not use the reader after close.
- `stream.read(ref reader, limit)` accepts 1–65,536 bytes per read.
  `Data(bytes)` preserves raw bytes including NUL and line separators.
  A short chunk is not an end marker. `End` is separate from
  `Failed(InvalidArgument | Limit | Io)`. An invalid limit does not
  consume input. I/O failure makes no promise of rollback.
- Data returned by a read belongs to the current arena scope. Consume
  it inside an epoch to bound temporary memory; copy any portion that
  must outlive the epoch into older storage.
- [Native contract test](../frontend/tests/stdlib_stream/reader.aev).

Sockets and buffered writers are planned; this module does not claim
those capabilities yet.
