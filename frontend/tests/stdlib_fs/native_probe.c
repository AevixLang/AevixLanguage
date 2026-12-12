#if defined(__APPLE__) && !defined(_DARWIN_C_SOURCE)
#define _DARWIN_C_SOURCE
#endif
#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif
#include <stdint.h>
#include <stdlib.h>

static void *__aevix_alloc(int32_t bytes) {
    static _Thread_local uint8_t arena[4097];
    if (bytes < 1 || bytes > (int32_t)sizeof arena) abort();
    return arena;
}

#include "../../../backend/src/aevix_fs.inc"
