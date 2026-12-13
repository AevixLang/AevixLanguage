# Typed error context

**English** · [Русский](ru/stdlib-errors.ru.md)

Use `std:errors` at a boundary where a caller needs to know which operation
failed, not only why it failed. It does not turn a recoverable error into
an exception or require intercepting every intermediate call.

```aev
import "std:errors" as errors;
enum ReadError { Missing, Invalid }

func parse_count(raw: string): Result<int, ReadError> {
    if (raw == "") { return Result<int, ReadError>.Err(ReadError.Missing); }
    if (raw != "42") { return Result<int, ReadError>.Err(ReadError.Invalid); }
    return Result<int, ReadError>.Ok(42);
}

func load(raw: string): Result<int, errors.ContextError<ReadError>> {
    let value = errors.with_context<int, ReadError>(parse_count(raw), "read count")?;
    return Result<int, errors.ContextError<ReadError>>.Ok(value);
}
```

`with_context<T, E>` takes an already evaluated `Result<T, E>` and context
string. It returns the original success value unchanged; the error branch
carries both the extra `context: string` and the original `cause: E` in a
value of type `ContextError<E>`. Match on the returned Result, then match
the cause as its ordinary type. The caller decides what to report; the
helper does not log or format the error. Both arguments are evaluated once
under ordinary call rules; keep expensive context construction explicit
on the error branch when it must not run on success.

Write explicit `<T, E>` at the call site. The current tagged record payload
rules allow primitive numeric, bool or string causes and enums without
data, not tagged enums, other records, arrays or slices. Arbitrary nested
generics and recursive context wrappers are not part of this facility.
The context and a string cause retain normal arena lifetimes, not
independent ownership. Do not return an error carrying epoch-owned data
after that epoch exits. The usual precise error-type rule for `?`, active
`defer` cleanup and ordinary epoch checks all still apply.
