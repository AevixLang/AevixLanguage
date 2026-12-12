# std:entropy

[Русский](ru/stdlib-entropy.ru.md)

`bytes(count): Result<string, EntropyError>` reads system-provided secure random bytes into a binary-safe Aevix string. The library treats the result as bytes, not text: NUL and non-UTF-8 are allowed. The caller must handle errors. `max_bytes()` returns the per-call limit (65,536). A request for zero bytes returns an empty success without touching the OS or allocating scratch storage. `std:random` is unchanged and remains the separate deterministic seeded API, not a fallback.

| Error | Condition |
|---|---|
| `InvalidSize` | Negative request |
| `Limit` | Request exceeds the per-call limit |
| `Unavailable` | Kernel entropy API absent or unsupported |
| `Interrupted` | OS surfaced an interruption; the complete request may be retried if the application wants to |
| `System` | Any other OS error |
| `Memory` | Bounded temporary buffer could not be allocated |

Backends on macOS and Linux call `getentropy` in at most 256-byte pieces. Linux requires libc support for the API (glibc 2.25+ for the glibc build), and the underlying kernel must provide it. Early Linux startup can block while the kernel initializes its random pool; there is no deadline or cancellation promise. There is no PRNG or file-based fallback.

On a failed chunk the temporary buffer is cleared and no partial bytes are returned. The temporary buffer is also cleared on the successful path after copying into the Aevix arena. Normal arena allocation failure follows the process-wide runtime behavior, not `Memory`. The current ABI envelope and returned string use normal arena storage; neither is locked memory or automatically wiped after use. This API generates randomness; it is not a secure-memory or key-storage API.

References: [Apple XNU system-call declaration](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/kern/syscalls.master), [Linux man-pages getentropy](https://man7.org/linux/man-pages/man3/getentropy.3.html).
