# Matching a Result with an optional success value

**English** · [Русский](ru/nested-result-match.ru.md)

A result whose success holds an optional quantity has three normal outcomes:
the program got a value, no value was available, or an operation failed.
Match those outcomes in one expression:

```aev
enum ReadError { Unavailable }

func show(reading: Result<Option<int>, ReadError>): int {
    return match (reading) {
        case Result.Ok(Option.Some(value)) => value,
        case Result.Ok(Option.None) => 0,
        case Result.Err(_) => -1
    };
}
```

The same patterns work in a statement `match` with braced arms. List all
three cases exactly once, in any order. When using the nested shorthand,
use `Result.Ok(Option.Some(name))`, `Result.Ok(Option.None)`, and
`Result.Err(name)` (write `_` to discard a payload). A whole `Ok` arm or
`default` cannot be combined with these nested arms. Use two ordinary
matches to handle those cases or other enum shapes.

The selector is evaluated once, only the matching arm runs, and the payload
binding is local to that arm. Its lifetime and ownership do not differ from
two manually nested matches: a string or slice does not outlive its storage,
and a statement arm's `defer` follows its normal lexical cleanup.
A reference marker is not a pattern.

The unqualified shorthand is not recognized in a source file that imports
a module using `Result` or `Option` as its alias. Those names continue to
resolve to the imported module there; rename the alias or use two matches.
