# Aevix 0.19.0 development scope

In development. The current published release is [0.18.0](https://github.com/AevixLang/AevixLanguage/releases/tag/v0.18.0). See the [versioned reference](language/0.18.0/README.md), [Russian reference](language/0.18.0/README.ru.md), and [changelog](../CHANGELOG.md). Add only implemented and tested changes under Unreleased; the scope below is not a changelog.

| Workstream | Acceptance |
| --- | --- |
| Generic contracts | A library's specialized map works from another package with both integer and nominal record keys; explicit equality and hash rules, collision/growth/removal regressions, actionable use-site diagnostics, no mandatory boxing, no breakage for existing collections. |
| Data and JSON | Destructure records and match nested constructors exhaustively. Round-trip nested records and lists through typed JSON; identify a failing field or element path and document null, missing, and unknown-field policies. |
| Typed error context | Preserve the underlying error category while adding local context. Propagation evaluates the operand once and runs existing defer/epoch cleanup. No exceptions or mandatory manual wrapping at every call. |
| Structured tasks | Typed groups, bounded queues, deadlines and cooperative cancellation; no escaping borrowed epoch data. Distinguish cancellation from a timed-out wait; pending work and resources are joined or cleaned up. Network waits do not occupy compute workers. |
| HTTP | Multi-client routing, keep-alive and bounded streaming bodies, disconnect cleanup, deadline and graceful shutdown. A slow client does not stall unrelated clients. |
| SQLite package | Keep SQLite optional and separate. Install a pinned release, bind data as parameters, read typed rows, roll back on failure, and distinguish busy, I/O and constraint errors. |
| Workspace tooling | One-command workspace checks; dependency conflict paths, isolated test directories, and readable output differences. A clean checkout builds from its lock; the offline rebuild neither fetches nor mutates pins. |
| Debugging and SOS | LLDB shows nested records, tagged values and slices. Distinguish waiting from running tasks. SOS explains optimization decisions; measure runtime and memory against equivalent workloads and verify unchanged behavior. |

Release acceptance: a task service backed by SQLite and a bounded parallel CSV importer pass on clean macOS ARM64 and Linux x86-64 installs. Include cancellation, no partial reports, server restarts, load, and 0.18 compatibility. Record signed release artifacts, targeted benchmarks, and a complete EN/RU reference snapshot and migration guide. Keep LLVM as the default. General-purpose traits, full async/await and a Forge cutover are not part of this release.
