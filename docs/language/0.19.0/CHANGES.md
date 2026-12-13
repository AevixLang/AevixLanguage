# Aevix 0.19.0 changes from 0.18.0

**English** · [Русский](CHANGES.ru.md)

[Reference](README.md) · [Previous edition](../0.18.0/README.md)

Development edition. Aevix 0.18.0 remains the published version.

- **Generic maps:** Existing `List<T>` and `StringMap<T>` are unchanged. Use
  `std:hash_map` when you need integer or nominal record keys, and supply exact
  specialized arguments at the call site when inference has insufficient evidence.
- **Results:** A nested `Result.Ok(Option.Some(value))` / `Result.Ok(Option.None)`
  split can be written as two arms in one match statement. Keep the error arm
  and preserve ordinary lifetime rules. A standalone `write(...)?;` now
  runs the call and propagates an error while unwinding active defers.
- **Data:** The Go CLI generates strict JSON codecs for a bounded set of public
  record types. It is not a general reflection or serialization facility.
- **Tasks:** A typed wait distinguishes timeout from cancellation. Existing
  queued-only cancellation stays compatible. Cooperative cancellation is opt-in
  and does not provide general-purpose OS threads or async/await.
- **HTTP:** Parse one frame without consuming caller-owned data; opt into
  persistent TCP read/write or use socket readiness for independent peers.
  This does not turn the old single-exchange API into a TLS reactor.
- **Tools:** Check workspace entries without building, isolate test working
  directories, and use bounded byte differences in the human-readable report.
  Build and install rules retain existing lock and compiler-pin behavior.

[Recoverable errors](result-option.md) · [Generics](generics.md) ·
[Library contracts](stdlib.md) · [Tooling](tooling.md)
