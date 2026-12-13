/* One-shot integrity primitives. Only maintained native providers implement
 * SHA-256, HMAC-SHA256 and CRC-32; there is no handwritten fallback. */
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#if defined(__APPLE__) || defined(__linux__)
#include <dlfcn.h>
#include <pthread.h>
#endif
#if defined(__APPLE__) && defined(__has_include)
#  if __has_include(<CommonCrypto/CommonDigest.h>) && __has_include(<CommonCrypto/CommonHMAC.h>)
#    include <CommonCrypto/CommonDigest.h>
#    include <CommonCrypto/CommonHMAC.h>
#    define AEVIX_HAVE_COMMON_CRYPTO 1
#  endif
#endif

enum aevix_hash_operation { HASH_SHA256, HASH_CRC32, HASH_HMAC_SHA256 };
enum aevix_hash_status { HASH_OK, HASH_INVALID, HASH_LIMIT, HASH_UNAVAILABLE, HASH_PROVIDER };
enum { HASH_DATA_MAX = 16 * 1024 * 1024, HASH_KEY_MAX = 4096, HASH_DIGEST_SIZE = 32 };

#if defined(__APPLE__) || defined(__linux__)
/* zlib's public crc32(uLong, const Bytef *, uInt) ABI: zlib.h not required. */
static unsigned long (*aevix_hash_zlib_crc)(unsigned long, const unsigned char *, unsigned int);
static pthread_once_t aevix_hash_zlib_once = PTHREAD_ONCE_INIT;

static void aevix_hash_load_zlib(void) {
#  if defined(__APPLE__)
    const char *name = "/usr/lib/libz.1.dylib";
#  else
    const char *name = "libz.so.1";
#  endif
    void *handle = dlopen(name, RTLD_LOCAL | RTLD_NOW);
    if (!handle) return;
    aevix_hash_zlib_crc = (__typeof__(aevix_hash_zlib_crc))dlsym(handle, "crc32");
    if (!aevix_hash_zlib_crc) dlclose(handle);
}
#endif

#if defined(__linux__)
/* OpenSSL 3 public one-shot ABI. These opaque struct tags match the public
 * headers; both context and params are always NULL. No OpenSSL build headers
 * or linker dependency, and no ABI fallback to earlier libcrypto majors. */
struct ossl_lib_ctx_st;
struct ossl_param_st;
typedef int (*aevix_hash_q_digest_fn)(struct ossl_lib_ctx_st *, const char *,
        const char *, const void *, size_t, unsigned char *, size_t *);
typedef unsigned char *(*aevix_hash_q_mac_fn)(struct ossl_lib_ctx_st *, const char *,
        const char *, const char *, const struct ossl_param_st *, const void *,
        size_t, const unsigned char *, size_t, unsigned char *, size_t, size_t *);

static aevix_hash_q_digest_fn aevix_hash_q_digest;
static aevix_hash_q_mac_fn aevix_hash_q_mac;
static pthread_once_t aevix_hash_crypto_once = PTHREAD_ONCE_INIT;

static void aevix_hash_load_crypto(void) {
    void *handle = dlopen("libcrypto.so.3", RTLD_LOCAL | RTLD_NOW);
    if (!handle) return;
    aevix_hash_q_digest = (aevix_hash_q_digest_fn)dlsym(handle, "EVP_Q_digest");
    aevix_hash_q_mac = (aevix_hash_q_mac_fn)dlsym(handle, "EVP_Q_mac");
    if (!aevix_hash_q_digest && !aevix_hash_q_mac) dlclose(handle);
}
#endif

static enum aevix_hash_status aevix_hash_crc32(const uint8_t *input, size_t input_len,
        uint8_t out[HASH_DIGEST_SIZE]) {
#if defined(__APPLE__) || defined(__linux__)
    if (pthread_once(&aevix_hash_zlib_once, aevix_hash_load_zlib) != 0 ||
            !aevix_hash_zlib_crc) return HASH_UNAVAILABLE;
    uint32_t crc = (uint32_t)aevix_hash_zlib_crc(0, input, (unsigned int)input_len);
    out[0] = (uint8_t)(crc >> 24);
    out[1] = (uint8_t)(crc >> 16);
    out[2] = (uint8_t)(crc >> 8);
    out[3] = (uint8_t)crc;
    return HASH_OK;
#else
    (void)input; (void)input_len; (void)out;
    return HASH_UNAVAILABLE;
#endif
}

static enum aevix_hash_status aevix_hash_crypto(int32_t operation,
        const uint8_t *input, size_t input_len, const uint8_t *key, size_t key_len,
        uint8_t out[HASH_DIGEST_SIZE]) {
#ifdef AEVIX_HAVE_COMMON_CRYPTO
    if (operation == HASH_SHA256) {
        return CC_SHA256(input, (CC_LONG)input_len, out) ? HASH_OK : HASH_PROVIDER;
    }
    CCHmac(kCCHmacAlgSHA256, key, key_len, input, input_len, out);
    return HASH_OK;
#elif defined(__linux__)
    if (pthread_once(&aevix_hash_crypto_once, aevix_hash_load_crypto) != 0) {
        return HASH_UNAVAILABLE;
    }
    size_t written = 0;
    if (operation == HASH_SHA256) {
        if (!aevix_hash_q_digest) return HASH_UNAVAILABLE;
        if (aevix_hash_q_digest(NULL, "SHA256", NULL, input, input_len, out, &written) != 1) {
            return HASH_PROVIDER;
        }
    } else {
        if (!aevix_hash_q_mac) return HASH_UNAVAILABLE;
        if (!aevix_hash_q_mac(NULL, "HMAC", NULL, "SHA256", NULL, key, key_len,
                    input, input_len, out, HASH_DIGEST_SIZE, &written)) {
            return HASH_PROVIDER;
        }
    }
    return written == HASH_DIGEST_SIZE ? HASH_OK : HASH_PROVIDER;
#else
    (void)operation; (void)input; (void)input_len;
    (void)key; (void)key_len; (void)out;
    return HASH_UNAVAILABLE;
#endif
}

/* Arena-owned byte string. Status byte followed by raw digest iff successful.
 * Numeric selectors and status values are shared with std:hash. */
void __aevix_hash_digest_raw(int32_t operation, const uint8_t *input, int32_t input_len,
        const uint8_t *key, int32_t key_len, uint8_t **out_ptr, int32_t *out_len) {
    if (!out_ptr || !out_len) return;
    enum aevix_hash_status status = HASH_INVALID;
    int32_t payload_len = 0;
    uint8_t digest[HASH_DIGEST_SIZE];
    const uint8_t empty = 0;
    if (input_len >= 0 && key_len >= 0 && (input || input_len == 0) &&
            (key || key_len == 0) &&
            (operation == HASH_SHA256 || operation == HASH_CRC32 || operation == HASH_HMAC_SHA256)) {
        if (input_len > HASH_DATA_MAX || key_len > HASH_KEY_MAX) {
            status = HASH_LIMIT;
        } else if ((operation == HASH_HMAC_SHA256) == (key_len != 0)) {
            /* Some APIs distinguish NULL from a valid zero-length input. */
            if (!input_len) input = &empty;
            if (operation == HASH_CRC32) {
                status = aevix_hash_crc32(input, (size_t)input_len, digest);
            } else {
                status = aevix_hash_crypto(operation, input, (size_t)input_len,
                        key, (size_t)key_len, digest);
            }
            if (status == HASH_OK) payload_len = operation == HASH_CRC32 ? 4 : HASH_DIGEST_SIZE;
        }
    }
    uint8_t *result = __aevix_alloc(payload_len + 1);
    result[0] = (uint8_t)status;
    if (payload_len) memcpy(result + 1, digest, (size_t)payload_len);
    *out_ptr = result;
    *out_len = payload_len + 1;
}
