#include "aevix_unicode_adapter.h"
#include <stdlib.h>
#include <string.h>
#include "../vendor/utf8proc/prefix.h"
#include "../vendor/utf8proc/utf8proc.h"

static struct aevix_unicode_provider_result result(int code, size_t length, size_t offset) {
    return (struct aevix_unicode_provider_result){code, length, offset};
}

const char *aevix_unicode_provider_unicode_version(void) { return utf8proc_unicode_version(); }
const char *aevix_unicode_provider_provider_version(void) { return utf8proc_version(); }

static size_t first_invalid_utf8(const uint8_t *s, size_t n) {
    size_t i = 0;
    while (i < n) {
        utf8proc_int32_t scalar;
        utf8proc_ssize_t k = utf8proc_iterate(s + i, (utf8proc_ssize_t)(n - i), &scalar);
        if (k <= 0) return i;
        i += (size_t)k;
    }
    return SIZE_MAX;
}

static struct aevix_unicode_provider_result provider_error(utf8proc_ssize_t code, const uint8_t *src, size_t bytes) {
    if (code == UTF8PROC_ERROR_INVALIDUTF8) {
        size_t at = first_invalid_utf8(src, bytes);
        if (at != SIZE_MAX) return result(AXU_MALFORMED, 0, at);
    }
    if (code == UTF8PROC_ERROR_NOMEM) return result(AXU_NO_MEMORY, 0, SIZE_MAX);
    return result(AXU_PROVIDER, 0, SIZE_MAX);
}

struct aevix_unicode_provider_result aevix_unicode_provider_transform(int op, const uint8_t *src, size_t bytes,
                                uint8_t *dst, size_t capacity) {
    utf8proc_option_t flags;
    switch (op) {
        case AXU_NFC: flags = UTF8PROC_STABLE | UTF8PROC_COMPOSE; break;
        case AXU_NFD: flags = UTF8PROC_STABLE | UTF8PROC_DECOMPOSE; break;
        case AXU_NFKC: flags = UTF8PROC_STABLE | UTF8PROC_COMPOSE | UTF8PROC_COMPAT; break;
        case AXU_NFKD: flags = UTF8PROC_STABLE | UTF8PROC_DECOMPOSE | UTF8PROC_COMPAT; break;
        case AXU_CASEFOLD: flags = UTF8PROC_CASEFOLD; break; /* Not NFC/NFKC. */
        default: return result(AXU_ARGUMENT, 0, SIZE_MAX);
    }
    if ((!src && bytes) || (!dst && capacity)) return result(AXU_ARGUMENT, 0, SIZE_MAX);
    if (bytes > AXU_MAX_INPUT) return result(AXU_INPUT_LIMIT, 0, AXU_MAX_INPUT);
    if (!bytes) return result(AXU_OK, 0, SIZE_MAX);

    /* A NULL-buffer first pass validates input and counts code points, without
       allocating or sorting. Reject oversized work before second pass. */
    utf8proc_ssize_t count = utf8proc_decompose(src, (utf8proc_ssize_t)bytes, NULL, 0, flags);
    if (count < 0) return provider_error(count, src, bytes);
    if (count > AXU_MAX_SCALARS) return result(AXU_OUTPUT_LIMIT, 0, SIZE_MAX);
    if (!count) return result(AXU_OK, 0, SIZE_MAX);

    /* One extra int32 slot covers reencode's trailing byte. As both bounds
       are small constants, arithmetic here cannot overflow. */
    utf8proc_int32_t *work = malloc(((size_t)count + 1) * sizeof(*work));
    if (!work) return result(AXU_NO_MEMORY, 0, SIZE_MAX);
    utf8proc_ssize_t got = utf8proc_decompose(src, (utf8proc_ssize_t)bytes, work, count, flags);
    if (got < 0 || got != count) {
        free(work);
        return (got < 0) ? provider_error(got, src, bytes) : result(AXU_PROVIDER, 0, SIZE_MAX);
    }
    utf8proc_ssize_t output = utf8proc_reencode(work, got, flags);
    if (output < 0) {
        free(work);
        return provider_error(output, src, bytes);
    }
    size_t length = (size_t)output;
    int status = AXU_OK;
    if (length > AXU_MAX_OUTPUT) status = AXU_OUTPUT_LIMIT;
    else if (length > capacity) status = AXU_NEED_BUFFER;
    else if (length) memcpy(dst, work, length);
    free(work);
    return result(status, status == AXU_OUTPUT_LIMIT ? 0 : length, SIZE_MAX);
}
