#if defined(__APPLE__) && !defined(_DARWIN_C_SOURCE)
#define _DARWIN_C_SOURCE 1
#endif
#include "aevix_entropy.h"

#include <errno.h>
#if defined(__linux__) || defined(__APPLE__)
#include <sys/random.h>
#endif

#ifndef AEVIX_ENTROPY_GET
#if defined(__linux__) || defined(__APPLE__)
#define AEVIX_ENTROPY_GET getentropy
#endif
#endif

/* Volatile byte stores keep the compiler from eliminating the wipe. This is
 * not a guarantee about spill copies, arena storage, swap, or crash dumps. */
void aevix_entropy_clear(void *out, size_t count) {
    volatile uint8_t *data = out;
    while (count != 0) {
        *data++ = 0;
        count--;
    }
}

int aevix_entropy_fill(uint8_t *out, int32_t count) {
    if (count < 0) return AEVIX_ENTROPY_INVALID_SIZE;
    if (count > AEVIX_ENTROPY_MAX_BYTES) return AEVIX_ENTROPY_LIMIT;
    if (count == 0) return AEVIX_ENTROPY_OK;
    if (!out) return AEVIX_ENTROPY_INVALID_SIZE;
#ifdef AEVIX_ENTROPY_GET
    for (size_t offset = 0; offset < (size_t)count;) {
        size_t remain = (size_t)count - offset;
        size_t chunk = remain < AEVIX_ENTROPY_OS_CHUNK ? remain : AEVIX_ENTROPY_OS_CHUNK;
        if (AEVIX_ENTROPY_GET(out + offset, chunk) != 0) {
            const int error = errno;
            /* Wipe earlier successful chunks and any bytes touched by the
             * failing syscall; the caller must never use a partial result. */
            aevix_entropy_clear(out, (size_t)count);
            if (error == ENOSYS) return AEVIX_ENTROPY_UNAVAILABLE;
            if (error == EINTR) return AEVIX_ENTROPY_INTERRUPTED;
            return AEVIX_ENTROPY_SYSTEM;
        }
        offset += chunk;
    }
    return AEVIX_ENTROPY_OK;
#else
    aevix_entropy_clear(out, (size_t)count);
    return AEVIX_ENTROPY_UNAVAILABLE;
#endif
}
