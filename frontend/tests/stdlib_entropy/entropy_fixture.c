#include <stddef.h>
static int fixture_entropy(void *, size_t);
#define AEVIX_ENTROPY_GET fixture_entropy
#include "aevix_entropy.c"

#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int calls;
static int fails_on;
static int fail_error;
static size_t supplied;
static int fail_allocation;
static int scratch_allocs;
static int scratch_frees;
static int arena_allocs;
static size_t scratch_size;

static int fixture_entropy(void *destination, size_t size) {
    assert(size > 0 && size <= AEVIX_ENTROPY_OS_CHUNK);
    uint8_t *out = destination;
    ++calls;
    if (calls == fails_on) {
        memset(out, 0xad, size / 2);
        errno = fail_error;
        return -1;
    }
    for (size_t i = 0; i < size; i++) out[i] = (uint8_t)((i + supplied) % 251);
    supplied += size;
    return 0;
}

static void *scratch_alloc(size_t size) {
    ++scratch_allocs;
    assert(size > 0 && size <= AEVIX_ENTROPY_MAX_BYTES);
    scratch_size = size;
    return fail_allocation ? NULL : malloc(size);
}

static void scratch_free(void *ptr) {
    const uint8_t *bytes = ptr;
    for (size_t i = 0; i < scratch_size; i++) assert(bytes[i] == 0);
    ++scratch_frees;
    free(ptr);
}

static void *__aevix_alloc(int32_t size) {
    ++arena_allocs;
    assert(size > 0 && size <= AEVIX_ENTROPY_MAX_BYTES + 1);
    void *p = malloc((size_t)size);
    assert(p);
    return p;
}

#define AEVIX_ENTROPY_ALLOC scratch_alloc
#define AEVIX_ENTROPY_FREE scratch_free
#include "entropy-adapter.inc"

static void reset(void) {
    calls = fails_on = fail_error = 0;
    supplied = 0;
    fail_allocation = 0;
    scratch_allocs = scratch_frees = arena_allocs = 0;
}

static void check_raw(int32_t requested, int status, int32_t expected_size) {
    uint8_t *out = NULL;
    int32_t size = -1;
    __aevix_entropy_bytes_raw(requested, &out, &size);
    assert(out && size == expected_size && out[0] == status && arena_allocs == 1);
    if (status == AEVIX_ENTROPY_OK) {
        for (int32_t i = 1; i < size; i++) assert(out[i] == (uint8_t)((i - 1) % 251));
    }
    free(out);
}

int main(void) {
    uint8_t guarded[600];
    memset(guarded, 0xa5, sizeof(guarded));
    assert(aevix_entropy_fill(NULL, 0) == AEVIX_ENTROPY_OK);
    assert(aevix_entropy_fill(NULL, 1) == AEVIX_ENTROPY_INVALID_SIZE);
    assert(aevix_entropy_fill(guarded + 1, -1) == AEVIX_ENTROPY_INVALID_SIZE);
    assert(aevix_entropy_fill(guarded + 1, AEVIX_ENTROPY_MAX_BYTES + 1) == AEVIX_ENTROPY_LIMIT);
    assert(calls == 0 && guarded[1] == 0xa5);

    fails_on = 2;
    fail_error = EIO;
    assert(aevix_entropy_fill(guarded + 1, 513) == AEVIX_ENTROPY_SYSTEM && calls == 2);
    assert(guarded[0] == 0xa5 && guarded[514] == 0xa5);
    for (size_t i = 1; i <= 513; i++) assert(guarded[i] == 0);

    const int test_sizes[] = {0, 1, 255, 256, 257, 512, 513, AEVIX_ENTROPY_MAX_BYTES};
    for (size_t i = 0; i < sizeof(test_sizes) / sizeof(*test_sizes); i++) {
        const int n = test_sizes[i];
        reset();
        check_raw(n, AEVIX_ENTROPY_OK, n + 1);
        assert(calls == (n + 255) / 256 && supplied == (size_t)n);
        assert(scratch_allocs == (n > 0) && scratch_frees == (n > 0));
    }

    reset();
    check_raw(-1, AEVIX_ENTROPY_INVALID_SIZE, 1);
    assert(!calls && !scratch_allocs && !scratch_frees);
    reset();
    check_raw(INT32_MIN, AEVIX_ENTROPY_INVALID_SIZE, 1);
    reset();
    check_raw(INT32_MAX, AEVIX_ENTROPY_LIMIT, 1);
    assert(!calls && !scratch_allocs && !scratch_frees);
    reset();
    fail_allocation = 1;
    check_raw(257, AEVIX_ENTROPY_MEMORY, 1);
    assert(!calls && scratch_allocs == 1 && !scratch_frees);

    const int errcodes[] = {EIO, EPERM, EINTR, ENOSYS};
    const int expected[] = {AEVIX_ENTROPY_SYSTEM, AEVIX_ENTROPY_SYSTEM,
                            AEVIX_ENTROPY_INTERRUPTED, AEVIX_ENTROPY_UNAVAILABLE};
    for (size_t i = 0; i < sizeof(errcodes) / sizeof(*errcodes); i++) {
        reset();
        fails_on = 2;
        fail_error = errcodes[i];
        check_raw(513, expected[i], 1);
        assert(supplied == 256 && calls == 2 && scratch_allocs == 1 && scratch_frees == 1);
    }
    puts("entropy fixture OK");
    return 0;
}
