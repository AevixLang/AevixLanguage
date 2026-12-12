/* Call the system zlib only for bounded gzip operations. */
#if (defined(__APPLE__) || defined(__linux__)) && defined(__has_include)
#  if __has_include(<zlib.h>)
#    define AEVIX_HAVE_ZLIB_HEADERS 1
#  endif
#endif
#ifdef AEVIX_HAVE_ZLIB_HEADERS
/* One bounded gzip member, no extraction or concatenated members. */
#include <dlfcn.h>
#include <pthread.h>
#include <limits.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <zlib.h>

enum gz_code { GZ_OK, GZ_INVALID, GZ_LIMIT, GZ_FORMAT, GZ_MEMORY, GZ_UNAVAILABLE };
enum { GZ_MAX = 16 * 1024 * 1024 };
struct gz_result { enum gz_code code; size_t length; unsigned char *data; };

struct gz_api {
    __typeof__(&deflateInit2_) deflate_init;
    __typeof__(&inflateInit2_) inflate_init;
    __typeof__(&deflateSetHeader) set_header;
    __typeof__(&deflate) deflate_data;
    __typeof__(&inflate) inflate_data;
    __typeof__(&deflateEnd) deflate_end;
    __typeof__(&inflateEnd) inflate_end;
    __typeof__(&crc32) crc_bytes;
};
static struct gz_api gz_api;
static pthread_once_t gz_once = PTHREAD_ONCE_INIT;
static int gz_ready;

static void gz_load(void) {
#if defined(__APPLE__)
    const char *path = "/usr/lib/libz.1.dylib";
#elif defined(__linux__)
    const char *path = "libz.so.1";
#else
    return;
#endif
    void *lib = dlopen(path, RTLD_LOCAL | RTLD_NOW);
    if (!lib) return;
#define LOAD(member, symbol) do { \
    gz_api.member = (__typeof__(gz_api.member))dlsym(lib, #symbol); \
    if (!gz_api.member) { dlclose(lib); return; } \
} while (0)
    LOAD(deflate_init, deflateInit2_);
    LOAD(inflate_init, inflateInit2_);
    LOAD(set_header, deflateSetHeader);
    LOAD(deflate_data, deflate);
    LOAD(inflate_data, inflate);
    LOAD(deflate_end, deflateEnd);
    LOAD(inflate_end, inflateEnd);
    LOAD(crc_bytes, crc32);
#undef LOAD
    gz_ready = 1;
}

static struct gz_result aevix_gzip(const unsigned char *input, size_t length, size_t cap, int encode) {
    struct gz_result result = {GZ_INVALID, 0, NULL};
    if ((!input && length) || (encode != 0 && encode != 1)) return result;
    if (length > GZ_MAX || cap > GZ_MAX || length > UINT_MAX || cap >= UINT_MAX) {
        result.code = GZ_LIMIT;
        return result;
    }
    if (pthread_once(&gz_once, gz_load) != 0 || !gz_ready) {
        result.code = GZ_UNAVAILABLE;
        return result;
    }
    unsigned char *output = malloc(cap + 1);
    if (!output) { result.code = GZ_MEMORY; return result; }
    z_stream stream;
    memset(&stream, 0, sizeof stream);
    gz_header header;
    memset(&header, 0, sizeof header);
    header.os = 255;
    int start = encode ? gz_api.deflate_init(&stream, Z_DEFAULT_COMPRESSION, Z_DEFLATED,
                                            15 + 16, 8, Z_DEFAULT_STRATEGY, ZLIB_VERSION, sizeof(z_stream))
                       : gz_api.inflate_init(&stream, 15 + 16, ZLIB_VERSION, sizeof(z_stream));
    if (start != Z_OK) {
        result.code = start == Z_MEM_ERROR ? GZ_MEMORY : GZ_FORMAT;
        free(output);
        return result;
    }
    int ran = Z_STREAM_ERROR;
    if (!encode || gz_api.set_header(&stream, &header) == Z_OK) {
        stream.next_in = (unsigned char *)input;
        stream.avail_in = (unsigned int)length;
        stream.next_out = output;
        stream.avail_out = (unsigned int)(cap + 1);
        ran = encode ? gz_api.deflate_data(&stream, Z_FINISH) : gz_api.inflate_data(&stream, Z_FINISH);
    }

    if (stream.total_out > cap || (ran != Z_STREAM_END && !stream.avail_out)) {
        result.code = GZ_LIMIT;
    } else if (ran == Z_STREAM_END && stream.avail_in == 0) {
        result.code = GZ_OK;
        result.length = (size_t)stream.total_out;
        result.data = output;
        output = NULL;
    } else {
        result.code = ran == Z_MEM_ERROR ? GZ_MEMORY : GZ_FORMAT;
    }
    if (encode) gz_api.deflate_end(&stream); else gz_api.inflate_end(&stream);
    free(output);
    return result;
}

#endif

void __aevix_gzip_transform_raw(const uint8_t *input, int32_t input_len,
        int32_t cap, int32_t encode, uint8_t **out_ptr, int32_t *out_len) {
    unsigned code = 5;
    int32_t len = 0;
    unsigned char *data = NULL;
#ifdef AEVIX_HAVE_ZLIB_HEADERS
    if (input_len < 0 || cap < 0) {
        code = GZ_INVALID;
    } else {
        struct gz_result result = aevix_gzip(input, (size_t)input_len, (size_t)cap, encode);
        code = (unsigned)result.code;
        len = (int32_t)result.length;
        data = result.data;
    }
#else
    (void)input; (void)input_len; (void)cap; (void)encode;
#endif
    uint8_t *blob = __aevix_alloc(len + 1);
    blob[0] = (uint8_t)code;
    if (len) memcpy(blob + 1, data, (size_t)len);
    free(data);
    *out_ptr = blob;
    *out_len = len + 1;
}

/* Access one already bounded ZIP member. No filesystem operations. */
void __aevix_zip_payload_raw(const uint8_t *input, int32_t n,
        int32_t start, int32_t packed, int32_t expected, uint32_t checksum, int32_t method,
        uint8_t **out_ptr, int32_t *out_len) {
    unsigned code = 3;
    if (n < 0 || start < 0 || packed < 0 || expected < 0 || start > n ||
        packed > n - start || (!input && n > 0) || (method != 0 && method != 8)) {
        code = 1;
    } else if (expected > 16 * 1024 * 1024 || packed > 64 * 1024 * 1024) {
        code = 2;
    }
#ifdef AEVIX_HAVE_ZLIB_HEADERS
    else if (pthread_once(&gz_once, gz_load) == 0 && gz_ready) {
        int32_t len = 0;
        uint8_t *decoded = NULL;
        const uint8_t *chunk = input ? input + start : NULL;
        const uint8_t *body = chunk;
        code = 4;
        if (method == 0 && expected == packed) {
            code = 0;
        } else if (method == 8) {
            decoded = malloc((size_t)expected + 1);
            if (!decoded) {
                code = 2;
            } else {
                z_stream stream;
                memset(&stream, 0, sizeof stream);
                int ready = gz_api.inflate_init(&stream, -15, ZLIB_VERSION, sizeof(z_stream));
                if (ready == Z_OK) {
                    stream.next_in = (unsigned char *)chunk;
                    stream.avail_in = (unsigned int)packed;
                    stream.next_out = decoded;
                    stream.avail_out = (unsigned int)expected + 1;
                    int result = gz_api.inflate_data(&stream, Z_FINISH);
                    if (result == Z_STREAM_END && !stream.avail_in &&
                        stream.total_out == (uLong)expected) {
                        body = decoded;
                        code = 0;
                    }
                    gz_api.inflate_end(&stream);
                }
            }
        }
        if (code == 0) {
            uLong sum = gz_api.crc_bytes(0L, Z_NULL, 0);
            if (expected) sum = gz_api.crc_bytes(sum, body, (unsigned int)expected);
            if (sum != (uLong)checksum) code = 5;
            else len = expected;
        }
        uint8_t *blob = __aevix_alloc(len + 1);
        blob[0] = (uint8_t)code;
        if (len) memcpy(blob + 1, body, (size_t)len);
        free(decoded);
        *out_ptr = blob;
        *out_len = len + 1;
        return;
    }
#else
    (void)checksum;
#endif
    uint8_t *blob = __aevix_alloc(1);
    blob[0] = (uint8_t)code;
    *out_ptr = blob;
    *out_len = 1;
}
