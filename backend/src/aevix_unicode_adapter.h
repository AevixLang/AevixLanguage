#ifndef AEVIX_UNICODE_ADAPTER_H
#define AEVIX_UNICODE_ADAPTER_H
#include <stddef.h>
#include <stdint.h>

enum aevix_unicode_provider_operation { AXU_NFC, AXU_NFD, AXU_NFKC, AXU_NFKD, AXU_CASEFOLD };
enum aevix_unicode_provider_status { AXU_OK, AXU_ARGUMENT, AXU_INPUT_LIMIT, AXU_OUTPUT_LIMIT,
                  AXU_MALFORMED, AXU_NEED_BUFFER, AXU_NO_MEMORY, AXU_PROVIDER };
enum { AXU_MAX_INPUT = 4096, AXU_MAX_OUTPUT = 16384, AXU_MAX_SCALARS = 16384 };
struct aevix_unicode_provider_result { int code; size_t length; size_t offset; };

/* Input and output use exact byte lengths, no required trailing NUL.
 * With dst=NULL and capacity=0, compute output size; for nonempty results
 * AXU_NEED_BUFFER reports the size. Errors never modify dst. offset is
 * meaningful only for malformed input and input limits; otherwise SIZE_MAX.
 * dst may alias src. NULL src is valid only when bytes=0. */
struct aevix_unicode_provider_result aevix_unicode_provider_transform(int op, const uint8_t *src, size_t bytes,
                                uint8_t *dst, size_t capacity);
const char *aevix_unicode_provider_unicode_version(void);
const char *aevix_unicode_provider_provider_version(void);
#endif
