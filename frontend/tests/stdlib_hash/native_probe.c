/* Standalone loader for Python oracle; canonical runtime uses the actual arena. */
#include <stdint.h>
#include <stdlib.h>

static void *__aevix_alloc(int32_t bytes) {
    static _Thread_local uint8_t arena[33];
    if (bytes < 1 || bytes > (int32_t)sizeof arena) abort();
    return arena;
}

#include "../../../backend/src/aevix_hash.inc"
