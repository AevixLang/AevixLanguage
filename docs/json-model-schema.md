# JSON model schema extraction

This is an internal frontend mode for generating typed JSON codecs at
development/build time. It does not add a public `aevix` command, run
model files, or change the compiler's ordinary AST schema.

```sh
aevix-frontend --json-model-schema model.aev
```

The input is one regular file of public, non-generic `struct` declarations
in normal Aevix syntax. An import, expression, function, enum, private
declaration, or generic record is rejected at the declaration boundary.
The frontend uses its existing lexer and struct parser before import
resolution and specialization, so it can check publication and generic
flags that the ordinary AST does not serialize. It does not typecheck the
record graph in this mode.

Example input:

```aev
pub struct Order { amount: i64, valid: bool }
pub struct Batch { orders: Order[] }
```

Example standard output (formatted here for readability):

```json
{
  "schema": 1,
  "records": [
    {
      "name": "Order",
      "line": 1,
      "byte_column": 5,
      "fields": [
        {"name": "amount", "type": "i64"},
        {"name": "valid", "type": "bool"}
      ]
    },
    {
      "name": "Batch",
      "line": 2,
      "byte_column": 5,
      "fields": [
        {"name": "orders", "type": "Order[]"}
      ]
    }
  ]
}
```

Records and fields are emitted in source order. The position is one-based
at the `struct` keyword, with a byte column. Type spelling uses the frontend's
syntax representation (for example `Order[]` or `qualified.Type`), not an
ABI name or a guarantee the generator supports it. The wire is one compact
JSON object and a newline; it contains no file path or target metadata.
Input is capped at 256 KiB, with up to 32 records and 32 fields per
record, name length up to 32 bytes, and type spellings up to 128 bytes.
Duplicate records and fields, empty models/records, and NUL bytes are
rejected. Valid output fits below 256 KiB. Failed validation emits no
schema bytes; wrong mode arguments exit 2, other errors exit 1.

## Go consumer boundary

The next step is a generator compiled into the Go CLI, not an installer or
runtime Python dependency. Invoke the matching native frontend with a
deadline and a bounded stdout/stderr reader, validate the wire version,
and decode one object with no trailing data. Keep generator-only shape
rules separate from extraction: acyclic same-file records, supported
primitive values and one-dimensional lists; reject unsupported or
recursive types with record/field context. Keep an embedded Aevix runtime
template and generate a single self-contained model+codec module so the
client imports each nominal type only once.

Before exposing a CLI, cover malformed/trailing/oversized schema messages,
stable output and output-file failures, unknown or recursive model types,
both platform toolchains, escaped duplicate keys, missing/null/type/range
errors with paths, nested slices, and epoch ownership. The Python prototype
is an oracle for those tests, not part of the production command.
