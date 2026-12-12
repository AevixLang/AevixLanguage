# Typed streaming file and directory handles

The older whole-file APIs and raw integer handles remain supported.
Use the new `std:io` interfaces to prevent accidentally passing a directory
or an output handle to a file input operation.

- `open_file_input` returns `Result<InputFile, FsError>`. Use
  `read_file_chunk` for raw bytes or `read_file_line` for lines, with a
  positive maximum. Both return `ReadOutcome`: data (even an empty line),
  end, or a failure.
- `open_directory_input` returns `Result<InputDirectory, FsError>`.
  `read_directory_entry` reads one entry within the original entry limit.
- `begin_atomic_output` stages output beside a destination. Each
  `write_output_chunk` checks the write; `commit_output` publishes the
  finished file. If writing or committing fails, do not report success.
  An abandoned stage can be discarded without replacing the destination.
  Atomic visibility does not imply power-loss durability.

Each handle is a small nominal record, not resource ownership. Copies point
to the same runtime token. After closing or committing, its previous copies
cannot access newly opened files. `defer close_file_input_on_exit(input)`,
`defer close_directory_input_on_exit(input)` and
`defer discard_output_on_exit(output)` capture the token by value. Prefer an
explicit close when its result matters. After a successful commit, the
deferred discard has nothing to close.
