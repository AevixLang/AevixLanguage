# std:config

[Русский](ru/stdlib-config.ru.md)

Parse configuration bytes already in memory with `parse(text): Config`. On success, `config.issue.code == ConfigCode.None`. Use `get(config, section, key): Option<Value>` with `""` for top-level values. For example, `get(config, "server", "port")` looks up `port` under `[server]`. Names are case-sensitive. Check `kind` before reading `text`, `integer` or `flag`; missing keys return `None`. Read-only by convention: do not mutate a parsed config's backing array. Parse and use the returned data within the same Aevix allocation epoch.

Supported TOML subset: bare ASCII keys and flat section names (letters, digits, hyphens, underscores); blank lines, LF/CRLF, comments starting with `#` outside strings; UTF-8 literal single-quoted strings and basic double-quoted strings with common single-character escapes; lowercase booleans; signed decimal i64 integers with optional underscore separators. No file reads, includes, environment expansion, interpolation, or code execution.

Not a general TOML reader: no nested/dotted names, quoted keys, arrays, inline tables, multiline strings, Unicode escapes (write the character directly), floats, alternate integer bases or dates. Invalid/unsupported input fails rather than being ignored. Duplicate keys, section headers, and root-value/section conflicts are rejected. Limits: 64 KiB of input, 256 assignments and 64 sections. Errors report a zero-based byte offset in the original UTF-8 input; an offset at EOF is possible. Parsing returns no partial document on failure.
