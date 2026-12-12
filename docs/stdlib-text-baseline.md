# Bounded text and UTF-8 scalar utilities

**English** · [Русский](ru/stdlib-text-baseline.ru.md)

Ordinary strings are byte sequences. The new `std:text` APIs take and
produce exact bytes, including NUL and non-UTF-8 values. They are
literal, not regular-expression operations. Existing helpers,
including ASCII-only case comparison, are unchanged.

- `split_literal(input, delimiter, max_splits)` preserves leading,
  interior and trailing empty fields. It performs at most that many
  left-to-right non-overlapping splits and returns the unsplit tail as
  the final field. Zero splits or empty input returns one field.
  An empty delimiter is an error. Accepts 0 through 65,535 splits.
- `replace_literal(input, needle, replacement, maximum)` replaces at
  most that many non-overlapping matches, without searching inserted
  bytes. Zero replacements is a successful no-op. An empty needle
  is an error; an empty replacement removes the matches. Accepts
  0 through 1,048,576 substitutions.
- `join_bounded(parts, separator)` joins up to 65,536 parts, inserts
  the separator only between fields and accepts an empty separator.
  No parts means an empty result.

Split and replace cap each input at 1 MiB. Join caps the separator
at 1 MiB and, like replace, rejects outputs above 1 MiB before
allocating an output buffer. Match scanning uses KMP with one prefix
table to avoid allocation or repeated substring comparisons during
matching. Allocations live in the current arena; no-op operations
may return the unchanged input. Errors never return partial results.

## Opt-in Unicode scalar operations

Ordinary byte indices and ASCII-only operations do not change.
`std:utf8.utf8_slice(text, first, end)` uses zero-based half-open
Unicode scalar indices. It validates the whole input, even outside
the requested range. `utf8_reverse_scalars(text)` preserves each
encoded scalar's bytes while reversing scalar order. Neither
function does normalization or groups grapheme clusters: a combining
mark or a zero-width joiner is a separate scalar.

Both transforms accept at most 1 MiB. `Utf8Issue.position` is the
first invalid byte offset for malformed UTF-8, the transform cap
for oversized input, or the offending scalar index for an invalid
range. No replacement characters or partial output are produced.
