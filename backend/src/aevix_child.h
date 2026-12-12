#ifndef AEVIX_CHILD_H
#define AEVIX_CHILD_H
#include <stdint.h>

struct aevix_child_arg {
    const uint8_t *data;
    int32_t size;
};

enum {
    AEVIX_CHILD_OK = 0, AEVIX_CHILD_EXITED = 1, AEVIX_CHILD_SIGNALED = 2,
    AEVIX_CHILD_TIMED_OUT = 3, AEVIX_CHILD_INVALID = 4, AEVIX_CHILD_SPAWN_FAILED = 5,
    AEVIX_CHILD_IO = 6, AEVIX_CHILD_UNSUPPORTED = 7, AEVIX_CHILD_FULL = 8,
    AEVIX_CHILD_STALE = 9, AEVIX_CHILD_RUNNING = 10, AEVIX_CHILD_LOST = 11,
    AEVIX_CHILD_SLOTS = 32, AEVIX_CHILD_MAX_TIMEOUT = 60000
};

/* On success the output is a process-local opaque token, never a PID. */
int aevix_child_spawn(const uint8_t *executable, int32_t executable_size,
                      const struct aevix_child_arg *args, int32_t argc,
                      int32_t *token, int32_t *detail);
/* Returns retained exit code/signal in detail, or an OS error when applicable. */
int aevix_child_wait(int32_t token, int32_t timeout_ms, int32_t *detail);
/* Consume a completed handle only. Live states are unchanged. */
int aevix_child_release(int32_t token, int32_t *detail);

#endif
