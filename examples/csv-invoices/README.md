# Streaming invoice report

Input has a `quantity,unit_cents` header and two decimal integer fields per
record. Quantities range from 1 to 9,999, unit prices from 0 to 9,999,999.
Quoted fields and CRLF use the same CSV rules as `std:csv_stream`.
The output contains the one-based data row and the exact subtotal in cents.

```sh
aevix run -- sales.csv report.csv
aevix run -- sales.csv report.csv 4 30000 4096
```

The optional arguments are worker count (1–4), a time budget (milliseconds),
and the input chunk size. The default is synchronous (one worker) with
4 KiB input and output buffers; cheap row arithmetic need not become faster
when handed to threads. With two to four workers, up to 64 scalar tasks are
in flight and results are written in source order. Workers do not own file
handles or borrow parser-epoch data.

The output is staged on the same filesystem and published only after the
whole input validates. On error or deadline, pending work is canceled and
joined before the stage is discarded. The budget is checked between parser
operations and at waits; it is not a hard interruption of a blocked file
operation. Use different paths for the input and output, and a trusted
directory for output.
