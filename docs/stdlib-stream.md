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

## Bounded writes and copy

- `to_stdout()` and `borrow_atomic_file(output.token)` create a sink.
  Write with `write_chunk(sink, bytes)`, at most 65,536 bytes at a time.
  The atomic-output owner still decides whether to commit or discard.
- `copy(ref source, sink, chunk_bytes, maximum)` uses scratch epochs
  to avoid retaining old chunks. The maximum is in bytes and is checked
  before writing an over-limit chunk. A successful result is the number
  written. To detect input bigger than the maximum, it can read one
  additional byte without writing it. A failure reports the count in
  completed output chunks; a low-level I/O failure need not undo partially
  written bytes. Use an atomic output if the destination must stay unchanged.
- [Write and rollback test](../frontend/tests/stdlib_stream/writer.aev).

Sockets remain planned.

## Borrow TCP streams

`borrow_tcp_input(token, timeout_ms)` and
`borrow_tcp_output(token, timeout_ms)` adapt a connection opened by
`std:net`. They do not create or close sockets. Use separate borrowed
read and write views as needed, and keep the original close ownership.

A read returns the available bytes, a clean EOF, or a typed error.
A write retries partial sends until the chunk is written or the
operation's timeout expires. A failed write may have sent a prefix;
close the connection rather than retrying the original whole chunk.
The timeout is per read or complete chunk write, not per `copy`.
Use a separate application deadline if a whole transfer has a budget.
