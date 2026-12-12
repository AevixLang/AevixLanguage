# Aevix 0.18.0 release scope

No new syntax, mandatory GC, global
scheduler, Forge switch or implied compatibility with other standard libraries.

- [Release reference](language/0.18.0/README.md) and [migration](language/0.18.0/CHANGES.md).
- [Справочник](language/0.18.0/README.ru.md) и [изменения](language/0.18.0/CHANGES.ru.md).
- [Coverage and remaining work](stdlib-roadmap.md), [changelog](../CHANGELOG.md)
  and [installation](install.md).

Release acceptance: exact versioned source and API inventory, full native
compiler tests, and clean signed full/split install acceptance on macOS ARM64
and Linux x86-64, including a TLS consumer, verified dependency fetch and real
application workflows. Update release claims only when the exact candidate
closes those gates. Coverage ideas, including additional math, are not listed
as shipped here without matching source, documentation and tests.
