/* Opt-in native Unicode ABI. Returned byte slices are owned by the active arena. */
#include "aevix_unicode_adapter.h"
#include <stdlib.h>
#include <string.h>

extern void *__aevix_alloc(int32_t bytes);

/* Wire: status byte, 2-byte little-endian error offset (ffff = absent),
 * then exact non-terminated UTF-8 bytes when status is successful. */
void __aevix_unicode_transform_raw(const uint8_t *input, int32_t bytes, int32_t op,
                                   uint8_t **out, int32_t *out_len) {
    const uint8_t *payload = NULL;
    uint8_t *work = NULL;
    struct aevix_unicode_provider_result res = {AXU_ARGUMENT, 0, SIZE_MAX};
    if (op == 5 && bytes == 0) {
        const char *version = aevix_unicode_provider_unicode_version();
        payload = (const uint8_t *)version;
        res = (struct aevix_unicode_provider_result){AXU_OK, strlen(version), SIZE_MAX};
    } else if (bytes >= 0) {
        if (op < AXU_NFC || op > AXU_CASEFOLD || bytes <= 0 || bytes > AXU_MAX_INPUT) {
            /* The provider handles argument validation/caps without allocation. */
            res = aevix_unicode_provider_transform(op, input, (size_t)bytes, NULL, 0);
        } else {
            work = malloc(AXU_MAX_OUTPUT);
            if (work) {
                res = aevix_unicode_provider_transform(op, input, (size_t)bytes, work, AXU_MAX_OUTPUT);
                payload = work;
            } else {
                res = (struct aevix_unicode_provider_result){AXU_NO_MEMORY, 0, SIZE_MAX};
            }
        }
    }
    const size_t size = res.code == AXU_OK ? res.length : 0;
    uint8_t *blob = __aevix_alloc((int32_t)size + 3);
    const uint16_t offset = res.offset == SIZE_MAX ? UINT16_MAX : (uint16_t)res.offset;
    blob[0] = (uint8_t)res.code;
    blob[1] = (uint8_t)offset;
    blob[2] = (uint8_t)(offset >> 8);
    if (size) memcpy(blob + 3, payload, size);
    free(work);
    *out = blob;
    *out_len = (int32_t)size + 3;
}
