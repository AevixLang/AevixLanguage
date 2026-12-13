# Aevix 0.19.0 release scope

- [Changelog](../CHANGELOG.md) · [Reference](language/0.19.0/README.md) · [Migration from 0.18](language/0.19.0/CHANGES.md)
- [Список изменений](ru/CHANGELOG.ru.md) · [Справочник](language/0.19.0/README.ru.md)
- [Native SQLite provider](sqlite-provider-build.md) · [Installation](install.md)

This release keeps LLVM as the default. It includes bounded timed waits and
cooperative cancellation, not general-purpose async/await. The external
SQLite driver is not part of the standard library. The loopback HTTP example
demonstrates bounded independent clients, not a production HTTP server.
