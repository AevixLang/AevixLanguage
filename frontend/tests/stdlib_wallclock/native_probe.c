#if defined(__APPLE__) && !defined(_DARWIN_C_SOURCE)
#define _DARWIN_C_SOURCE
#endif
#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif
#include <errno.h>
#include <limits.h>
#include <stdint.h>
#include <stdlib.h>
#include <time.h>

static void *__aevix_alloc(int32_t bytes) {
    static _Thread_local uint8_t arena[13];
    if (bytes < 1 || bytes > (int32_t)sizeof arena) abort();
    return arena;
}

static _Thread_local int test_mode;
static _Thread_local int clock_calls;

void aevix_realtime_test_mode(int mode) { test_mode = mode; clock_calls = 0; }
int aevix_realtime_test_calls(void) { return clock_calls; }

static int test_clock_gettime(clockid_t kind, struct timespec *sample) {
    if (kind != CLOCK_REALTIME) abort();
    ++clock_calls;
    switch (test_mode) {
        case 0: return clock_gettime(kind, sample);
        case 1: sample->tv_sec = (time_t)-1; sample->tv_nsec = 500000000L; return 0;
        case 2: sample->tv_sec = (time_t)INT64_MIN; sample->tv_nsec = 999999999L; return 0;
        case 3: sample->tv_sec = (time_t)INT64_MAX; sample->tv_nsec = 0; return 0;
        case 4: errno = ENOSYS; return -1;
        case 5: errno = EIO; return -1;
        case 6: sample->tv_sec = 1; sample->tv_nsec = 1000000000L; return 0;
        case 7: sample->tv_sec = 1; sample->tv_nsec = -1; return 0;
        default: abort();
    }
}

#define clock_gettime test_clock_gettime
#include "../../../backend/src/aevix_wallclock.inc"
#undef clock_gettime
