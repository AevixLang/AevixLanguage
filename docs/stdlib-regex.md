# Aevix bounded byte regex prototype

[Русский](ru/stdlib-regex.ru.md)

The module `std:regex` runs a Thompson NFA without backtracking, external packages, filesystem accesses or platform bindings. It is an experimental **byte-oriented** subset, not PCRE, not POSIX regex, and not a Unicode-aware API.

```aevix
import "std:regex" as regex;

let accepted = regex.regex_full_match("^(ab|cd)+$", "abcd");
let found = regex.regex_contains("ab+c", "before abbc after");
```

| Feature | Behavior |
|---|---|
| Literals | ASCII bytes (including a raw NUL); use `\xHH` for any byte |
| Escapes | `\n`, `\r`, `\t`, `\xHH`, and escaped syntax characters |
| Dot | Any single byte except LF |
| Group/alternation | `(...)` groups without capture; `a|b` branches |
| Quantifiers | One `?`, `*` or `+` per atom/group, stronger than concatenation; alternation binds weakest |
| Anchors | `^` and `$` mean absolute start/end; `$` does not match before a trailing LF |
| Empty pattern | Full matches only an empty subject; contains always matches within the input cap |

There are no captures, replacements, character classes, ranges, bounded repeat syntax, flags, lookaround, backreferences, Unicode classes, lazy quantifiers or implicit text normalization. Empty groups and branches, repeated quantifiers, and quantification of bare anchors are rejected. Express UTF-8 bytes with escapes when necessary: `\xD0\xB0` means those two exact bytes, not a Unicode scalar pattern. Group them before quantification when needed.

Both functions return `Result<bool, RegexIssue>`; `Ok(false)` is a valid no-match. Errors carry a zero-based byte offset into the pattern; the subject limit instead reports the first disallowed subject offset. Errors include unsupported syntax, malformed escapes and limits. Pattern cap is 256 bytes, subject cap 16 KiB, group nesting cap 32; within those limits the engine allocates at most 514 state slots. The working arrays are scoped to one epoch and only a scalar result or scalar-field error escapes.

Compilation is O(pattern bytes); execution is O((subject bytes + 1) × NFA states) and uses O(NFA states + nesting) memory. For each position every NFA state is added to the closure queue at most once. Consecutive search origins are merged into one machine pass instead of scanning again from each byte. This bound holds even for ambiguous nested repetitions. A bounded input and a typed error are part of the API, not just tuning settings.

To regenerate independent Python-reference fixtures and run a single native fixture, give an absolute path to the compatible Aevix 0.18 command: `bash verify.sh /path/to/aevix`. The prototype does not declare this subset as the final regex API; broader syntax needs its own compatibility and resource review.
