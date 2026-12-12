#ifndef AEVIX_ENTROPY_H
#define AEVIX_ENTROPY_H
#include <stddef.h>
#include <stdint.h>

enum {
    AEVIX_ENTROPY_OK = 0,
    AEVIX_ENTROPY_INVALID_SIZE = 1,
    AEVIX_ENTROPY_LIMIT = 2,
    AEVIX_ENTROPY_UNAVAILABLE = 3,
    AEVIX_ENTROPY_INTERRUPTED = 4,
    AEVIX_ENTROPY_SYSTEM = 5,
    AEVIX_ENTROPY_MEMORY = 6,
    AEVIX_ENTROPY_MAX_BYTES = 65536,
    AEVIX_ENTROPY_OS_CHUNK = 256
};

/* Internal native API; out must point to count writable bytes. On a
 * valid-size, nonempty request, errors leave all count bytes zero. */
int aevix_entropy_fill(uint8_t *out, int32_t count);
void aevix_entropy_clear(void *out, size_t count);
#endif
