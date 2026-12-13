# Reproducible pseudorandom numbers (development)

**English** · [Русский](ru/stdlib-random.ru.md)

`std:random.seeded(seed: i64)` creates independent explicit state.
The same seed and same calls produce the same sequence. Copying a
generator copies its state, so the two copies repeat until used differently.

`next_integer(ref state)` returns a value from 1 through 2,147,483,646.
`between(ref state, low, high_exclusive)` samples the bounded interval
without a final modulo bias for this generator's period. The interval
must contain at least one and at most 2,147,483,646 possible values.
Both methods return typed errors for invalid state; an invalid interval
does not advance the state.

This is a non-cryptographic Lehmer generator for simulations, games and
test fixtures. Never use it to create keys, secrets, nonces or tokens.
