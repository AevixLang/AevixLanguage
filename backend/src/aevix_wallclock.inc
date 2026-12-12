/* POSIX wall clock. One CLOCK_REALTIME sample; never substitutes monotonic
 * time, performs local-zone conversion, or clamps clock adjustments. */
#include <stdint.h>
#if defined(__APPLE__) || defined(__linux__)
#include <errno.h>
#include <time.h>
#endif

enum aevix_realtime_status {
    AEVIX_REALTIME_OK, AEVIX_REALTIME_UNAVAILABLE, AEVIX_REALTIME_SYSTEM, AEVIX_REALTIME_READING
};

#if defined(__APPLE__) || defined(__linux__)
/* The supported Darwin/Linux ABIs have signed time_t with at most 64 bits. */
_Static_assert(sizeof(time_t) <= sizeof(int64_t) && (time_t)-1 < (time_t)0,
               "CLOCK_REALTIME requires a signed time_t fitting int64_t");

static enum aevix_realtime_status aevix_read_realtime(int64_t *seconds, uint32_t *nanos) {
    struct timespec sample;
    if (clock_gettime(CLOCK_REALTIME, &sample) != 0) {
        if (errno == ENOSYS || errno == ENOTSUP) return AEVIX_REALTIME_UNAVAILABLE;
        return AEVIX_REALTIME_SYSTEM;
    }
    if (sample.tv_nsec < 0 || sample.tv_nsec >= 1000000000L) return AEVIX_REALTIME_READING;
    *seconds = (int64_t)sample.tv_sec;
    *nanos = (uint32_t)sample.tv_nsec;
    return AEVIX_REALTIME_OK;
}
#endif

/* Status byte plus 8+4 big-endian payload bytes on success. */
void __aevix_time_realtime_raw(uint8_t **out_ptr, int32_t *out_len) {
    if (!out_ptr || !out_len) return;
    enum aevix_realtime_status status = AEVIX_REALTIME_UNAVAILABLE;
    int64_t seconds = 0;
    uint32_t nanos = 0;
#if defined(__APPLE__) || defined(__linux__)
    status = aevix_read_realtime(&seconds, &nanos);
#endif
    int32_t length = status == AEVIX_REALTIME_OK ? 13 : 1;
    uint8_t *wire = __aevix_alloc(length);
    wire[0] = (uint8_t)status;
    if (status == AEVIX_REALTIME_OK) {
        /* C's signed-to-unsigned conversion is modulo 2^64. */
        const uint64_t bits = (uint64_t)seconds;
        for (unsigned i = 0; i < 8; ++i) wire[1 + i] = (uint8_t)(bits >> ((7u - i) * 8u));
        for (unsigned i = 0; i < 4; ++i) wire[9 + i] = (uint8_t)(nanos >> ((3u - i) * 8u));
    }
    *out_ptr = wire;
    *out_len = length;
}
