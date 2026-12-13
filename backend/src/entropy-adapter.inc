/* Arena adapter: one status byte, payload only on success. */
#ifndef AEVIX_ENTROPY_ALLOC
#define AEVIX_ENTROPY_ALLOC malloc
#endif
#ifndef AEVIX_ENTROPY_FREE
#define AEVIX_ENTROPY_FREE free
#endif

void __aevix_entropy_bytes_raw(int32_t count, uint8_t **out, int32_t *out_len) {
    uint8_t *scratch = NULL;
    int status = AEVIX_ENTROPY_OK;
    if (count < 0) {
        status = AEVIX_ENTROPY_INVALID_SIZE;
    } else if (count > AEVIX_ENTROPY_MAX_BYTES) {
        status = AEVIX_ENTROPY_LIMIT;
    } else if (count > 0) {
        scratch = AEVIX_ENTROPY_ALLOC((size_t)count);
        status = scratch ? aevix_entropy_fill(scratch, count) : AEVIX_ENTROPY_MEMORY;
    }
    int32_t length = status == AEVIX_ENTROPY_OK ? count + 1 : 1;
    uint8_t *data = __aevix_alloc(length);
    data[0] = (uint8_t)status;
    if (status == AEVIX_ENTROPY_OK && count > 0) {
        memcpy(data + 1, scratch, (size_t)count);
        aevix_entropy_clear(scratch, (size_t)count);
    }
    if (scratch) AEVIX_ENTROPY_FREE(scratch);
    *out = data;
    *out_len = length;
}
