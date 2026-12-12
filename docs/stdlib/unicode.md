# Unicode normalization and case folding

[Русский](unicode.ru.md)

**Recommendation:** use [utf8proc 2.11.3](https://github.com/JuliaStrings/utf8proc/releases/tag/v2.11.3), Unicode 17.0.0, as a selectively linked static provider for `std:unicode`. This solves normalization and default full case folding without writing Unicode tables or fetching data at program runtime. The local ICU 79.1 data archive alone is about 32 MiB; ICU is valuable for localization, collation, segmentation and broader internationalization, but a full system ICU dependency is unnecessary here. If Aevix later bundles ICU, do not switch providers unless byte-exact conformance and version behavior are verified.

## Contract

- Aevix functions: `normalize(input: string, form: NormalizationForm): Result<string, UnicodeIssue>`, `casefold(input: string): Result<string, UnicodeIssue>`, and `unicode_data_version(): string`. These functions are explicit; importing other standard libraries does not alter string semantics.
- NFC/NFD use canonical equivalence; NFKC/NFKD also apply compatibility mappings (e.g. `ﬃ` → `ffi`). For ordinary canonical storage, normally choose NFC; compatibility normalization loses distinctions.
- `casefold` applies full, default, locale-independent case folding. It maps `Straße` to `strasse`, both small sigmas to `σ`, and `İ` to `i` plus combining dot. It performs no normalization, no accent removal, no default-ignorable stripping, no identifier safety checks, and no Turkish locale casing. Lowercase, casefold, NFKC and NFKC_Casefold are different operations.
- Input is strict UTF-8. Embedded NUL is data. Invalid UTF-8 is rejected at the start of the first invalid sequence, with zero-based input byte position; no U+FFFD substitution. A successful result contains exact bytes with no required terminator. All errors leave the caller buffer unmodified. Short buffer is a separate native status carrying required size.
- Limits per operation: 4,096 input bytes, 16,384 intermediate scalars and 16,384 output bytes. At most 81,924 bytes of bounded temporary heap storage (excluding arena/caller allocations); no exposure of intermediate arrays. The provider can reorder long combining runs quadratically, so do not claim linear performance or increase caps without profiling worst-case reordered input. Do not normalize arbitrary chunks independently; composition and reordering can cross chunk boundaries. For a stable general-purpose release, measure worst-case latency and decide whether to retain a bounded one-shot API or add a maintained streaming backend.

## Release policy

1. Pin provider version, Unicode version, source archive SHA-256, license notices and upstream revision in the release build. Compile the provider into `libaevix-unicode.a` in the signed versioned toolchain core, outside the shared LLVM component. Link it only when requested by generated code. For installed toolchains the CLI checks the archive SHA-256 before linking. Never use a host provider, even if the packaged archive was removed.
2. Keep the chosen Unicode data fixed across routine patches. Announce intentional data upgrades in a minor release and its versioned docs; if a security fix requires an exceptional upgrade, announce the changed output explicitly. CI should also reject any provider/data version mismatch. Do not imply that casing and newer assigned code points are version-free.
3. Ship provider MIT and Unicode data notices with distributions. Verify the archive at dependency ingestion; build/install/run and tests should work with network off after the reviewed inputs are staged. Preserve existing ASCII helpers and scalar/byte APIs. No implicit normalization of identifiers, file paths, hashes or serialized payloads.
4. The C buffer API is internal. Returned Aevix strings obey the same arena lifetime rules as other standard-library strings.

## Verification

For conformance, Aevix CI can run the exact offline corpus against the built native archive. Public source files:
- [Provider archive](https://codeload.github.com/JuliaStrings/utf8proc/tar.gz/refs/tags/v2.11.3)
- [NormalizationTest.txt](https://www.unicode.org/Public/17.0.0/ucd/NormalizationTest.txt)
- [CaseFolding.txt](https://www.unicode.org/Public/17.0.0/ucd/CaseFolding.txt)
- [Unicode normalization standard, UAX #15](https://www.unicode.org/reports/tr15/)

Official Unicode conformance includes 20,034 normalization rows and 1,585 default full case mappings. The library does not implement locale-sensitive casing, collation, segmentation or identifiers.
