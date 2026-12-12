/* Included after the existing process runtime and child header are visible.
 * Same string-array ABI as process_capture_raw, without pipe/timeout args. */
static void aevix_child_encode(int status, int32_t value, int32_t detail,
                              uint8_t **out, int32_t *out_len) {
    const uint32_t fields[] = { (uint32_t)status, (uint32_t)value, (uint32_t)detail };
    uint8_t *bytes = __aevix_alloc(12);
    for (size_t i = 0; i < 3; i++)
        for (size_t j = 0; j < 4; j++)
            bytes[i * 4 + j] = (uint8_t)(fields[i] >> (j * 8));
    *out = bytes;
    *out_len = 12;
}

void __aevix_process_spawn_blob(const uint8_t *exe, int32_t exe_size,
                                const struct aevix_process_arg *args, int32_t count,
                                uint8_t **out, int32_t *out_len) {
    struct aevix_child_arg owned_args[64];
    int32_t token = 0, detail = 0;
    int status = AEVIX_CHILD_INVALID;
    if (count >= 0 && count <= 64 && (count == 0 || args)) {
        for (int32_t i = 0; i < count; i++) {
            owned_args[i].data = args[i].data;
            owned_args[i].size = args[i].size;
        }
        status = aevix_child_spawn(exe, exe_size, owned_args, count, &token, &detail);
    }
    aevix_child_encode(status, token, detail, out, out_len);
}

void __aevix_process_wait_blob(int32_t token, int32_t timeout_ms, uint8_t **out, int32_t *out_len) {
    int32_t detail = 0;
    int status = aevix_child_wait(token, timeout_ms, &detail);
    aevix_child_encode(status, 0, detail, out, out_len);
}

void __aevix_process_release_blob(int32_t token, uint8_t **out, int32_t *out_len) {
    int32_t detail = 0;
    int status = aevix_child_release(token, &detail);
    aevix_child_encode(status, 0, detail, out, out_len);
}
