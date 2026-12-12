/* HTTPS uses an optional native system libcurl, loaded only when called. */
#if (defined(__APPLE__) || defined(__linux__)) && defined(__has_include)
#  if __has_include(<curl/curl.h>)
#    define AEVIX_HAVE_CURL_HEADERS 1
#  endif
#endif
#ifdef AEVIX_HAVE_CURL_HEADERS
/* Verified GET, HEAD and bounded binary POST using one fresh easy handle. */
#include <curl/curl.h>
#include <dlfcn.h>
#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

enum fetch_method { FETCH_GET = 0, FETCH_HEAD = 1, FETCH_POST = 2 };
enum fetch_status { FETCH_OK, FETCH_INVALID, FETCH_UNSUPPORTED, FETCH_TIMEOUT,
                    FETCH_CERTIFICATE, FETCH_LIMIT, FETCH_IO };
struct fetch_response { enum fetch_status error; long status; size_t length; unsigned char *body; };
struct fetch_buffer {
    unsigned char *body;
    size_t body_cap, body_used, header_cap, header_used;
    int limit_hit;
};

struct curl_api {
    __typeof__(&curl_global_init) global_init;
    __typeof__(&curl_version_info) version_info;
    __typeof__(&curl_easy_init) easy_init;
    __typeof__(&curl_easy_setopt) easy_setopt;
    __typeof__(&curl_easy_getinfo) easy_getinfo;
    __typeof__(&curl_easy_perform) easy_perform;
    __typeof__(&curl_easy_cleanup) easy_cleanup;
    __typeof__(&curl_slist_append) slist_append;
    __typeof__(&curl_slist_free_all) slist_free_all;
};
static struct curl_api api;
static pthread_once_t curl_once = PTHREAD_ONCE_INIT;
static int curl_init_ok;
static void fetch_initialize(void) {
#ifdef __APPLE__
    const char *path = "/usr/lib/libcurl.4.dylib";
#elif defined(__linux__)
    const char *path = "libcurl.so.4";
#else
    return;
#endif
    void *lib = dlopen(path, RTLD_LOCAL | RTLD_NOW);
    if (!lib) return;
#define LOAD(member, symbol) do { \
    api.member = (__typeof__(api.member))dlsym(lib, #symbol); \
    if (!api.member) { dlclose(lib); return; } \
} while (0)
    LOAD(global_init, curl_global_init);
    LOAD(version_info, curl_version_info);
    LOAD(easy_init, curl_easy_init);
    LOAD(easy_setopt, curl_easy_setopt);
    LOAD(easy_getinfo, curl_easy_getinfo);
    LOAD(easy_perform, curl_easy_perform);
    LOAD(easy_cleanup, curl_easy_cleanup);
    LOAD(slist_append, curl_slist_append);
    LOAD(slist_free_all, curl_slist_free_all);
#undef LOAD
    if (api.global_init(CURL_GLOBAL_DEFAULT) != CURLE_OK) { dlclose(lib); return; }
    const curl_version_info_data *version = api.version_info(CURLVERSION_NOW);
    if (!version || version->version_num < 0x075500 ||
        !(version->features & CURL_VERSION_SSL) ||
        !(version->features & CURL_VERSION_ASYNCHDNS)) return;
    curl_init_ok = 1;
}

static size_t append_body(char *data, size_t count, size_t size, void *opaque) {
    struct fetch_buffer *b = opaque;
    if (size && count > SIZE_MAX / size) { b->limit_hit = 1; return 0; }
    size_t bytes = count * size;
    if (bytes > b->body_cap - b->body_used) { b->limit_hit = 1; return 0; }
    if (bytes) memcpy(b->body + b->body_used, data, bytes);
    b->body_used += bytes;
    return bytes;
}

static size_t count_header(char *data, size_t count, size_t size, void *opaque) {
    (void)data;
    struct fetch_buffer *b = opaque;
    if (size && count > SIZE_MAX / size) { b->limit_hit = 1; return 0; }
    size_t bytes = count * size;
    if (bytes > b->header_cap - b->header_used) { b->limit_hit = 1; return 0; }
    b->header_used += bytes;
    return bytes;
}

static int fetch_text_ok(const char *text, size_t len, size_t maximum) {
    if (!text || !len || len > maximum) return 0;
    for (size_t i = 0; i < len; ++i) {
        unsigned char b = (unsigned char)text[i];
        if (b < 32 || b >= 127) return 0;
    }
    return 1;
}

static int fetch_https_url_ok(const char *url, size_t len) {
    if (len < 9 || !fetch_text_ok(url, len, 4096)) return 0;
    for (size_t i = 0; i < 8; ++i) {
        const unsigned char ch = (unsigned char)url[i];
        const unsigned char lower = (ch >= 'A' && ch <= 'Z') ? ch + 'a' - 'A' : ch;
        if (lower != (unsigned char)"https://"[i]) return 0;
    }
    // Raw ABI calls do not go through the Aevix URL parser.
    return !memchr(url, '#', len);
}

static struct fetch_response aevix_https_request(int32_t method, const char *url, size_t url_len,
        const char *ca_path, size_t ca_len, const uint8_t *request, size_t request_len,
        unsigned timeout_ms, size_t cap) {
    struct fetch_response response = {FETCH_INVALID, 0, 0, NULL};
    if (method < FETCH_GET || method > FETCH_POST ||
        !fetch_https_url_ok(url, url_len) ||
        (ca_len && !fetch_text_ok(ca_path, ca_len, 1024)) ||
        (request_len && (!request || method != FETCH_POST)) ||
        request_len > 1048576 || timeout_ms < 1 || timeout_ms > 600000 ||
        cap > 1048576) return response;
    char address[4097], ca[1025];
    memcpy(address, url, url_len);
    address[url_len] = 0;
    if (ca_len) { memcpy(ca, ca_path, ca_len); ca[ca_len] = 0; }
    if (pthread_once(&curl_once, fetch_initialize) != 0 || !curl_init_ok) {
        response.error = FETCH_UNSUPPORTED;
        return response;
    }

    response.error = FETCH_IO;
    struct fetch_buffer buffer = {malloc(cap ? cap : 1), cap, 0, 16384, 0, 0};
    if (!buffer.body) return response;
    CURL *easy = api.easy_init();
    if (!easy) { free(buffer.body); return response; }
    struct curl_slist *headers = NULL;
#define OPTION(key, val) do { if (api.easy_setopt(easy, key, val) != CURLE_OK) goto done; } while (0)
    OPTION(CURLOPT_URL, address);
#if LIBCURL_VERSION_NUM >= 0x075500
    OPTION(CURLOPT_PROTOCOLS_STR, "HTTPS");
#else
    OPTION(CURLOPT_PROTOCOLS, (long)CURLPROTO_HTTPS);
#endif
    OPTION(CURLOPT_FOLLOWLOCATION, 0L);
    OPTION(CURLOPT_PROXY, "");
    OPTION(CURLOPT_NETRC, (long)CURL_NETRC_IGNORED);
    OPTION(CURLOPT_DISALLOW_USERNAME_IN_URL, 1L);
    OPTION(CURLOPT_NOSIGNAL, 1L);
    OPTION(CURLOPT_TIMEOUT_MS, (long)timeout_ms);
    OPTION(CURLOPT_CONNECTTIMEOUT_MS, (long)timeout_ms);
    OPTION(CURLOPT_SSL_VERIFYPEER, 1L);
    OPTION(CURLOPT_SSL_VERIFYHOST, 2L);
    OPTION(CURLOPT_SSLVERSION, (long)CURL_SSLVERSION_TLSv1_2);
    if (ca_len) OPTION(CURLOPT_CAINFO, ca);
    if (method == FETCH_HEAD) {
        OPTION(CURLOPT_NOBODY, 1L);
    } else if (method == FETCH_POST) {
        // Only fixed headers and an already bounded in-memory body. No
        // read callback, upload mode, replay on redirects or implicit strlen.
        headers = api.slist_append(NULL, "Content-Type: application/octet-stream");
        if (!headers) goto done;
        struct curl_slist *no_expect = api.slist_append(headers, "Expect:");
        if (!no_expect) goto done;
        headers = no_expect;
        OPTION(CURLOPT_HTTPHEADER, headers);
        OPTION(CURLOPT_POST, 1L);
        OPTION(CURLOPT_POSTFIELDSIZE_LARGE, (curl_off_t)request_len);
        OPTION(CURLOPT_POSTFIELDS, request_len ? (const char *)request : "");
    } else {
        OPTION(CURLOPT_HTTPGET, 1L);
    }
    OPTION(CURLOPT_WRITEFUNCTION, append_body);
    OPTION(CURLOPT_WRITEDATA, &buffer);
    OPTION(CURLOPT_HEADERFUNCTION, count_header);
    OPTION(CURLOPT_HEADERDATA, &buffer);
    CURLcode outcome = api.easy_perform(easy);
    if (outcome == CURLE_OK && api.easy_getinfo(easy, CURLINFO_RESPONSE_CODE, &response.status) == CURLE_OK
        && response.status >= 100 && response.status <= 599) {
        response.error = FETCH_OK;
        response.length = buffer.body_used;
        response.body = buffer.body;
        buffer.body = NULL;
    } else if (buffer.limit_hit) response.error = FETCH_LIMIT;
    else if (outcome == CURLE_OPERATION_TIMEDOUT) response.error = FETCH_TIMEOUT;
    else if (outcome == CURLE_PEER_FAILED_VERIFICATION || outcome == CURLE_SSL_CACERT_BADFILE)
        response.error = FETCH_CERTIFICATE;
done:
#undef OPTION
    api.easy_cleanup(easy);
    if (headers) api.slist_free_all(headers);
    free(buffer.body);
    return response;
}

#endif

void __aevix_https_request_raw(int32_t method, const uint8_t *url, int32_t url_len,
        const uint8_t *ca, int32_t ca_len, const uint8_t *request, int32_t request_len,
        int32_t timeout, int32_t cap, uint8_t **out_ptr, int32_t *out_len) {
    unsigned code = 2;
    unsigned status = 0;
    int32_t len = 0;
    unsigned char *body = NULL;
#ifdef AEVIX_HAVE_CURL_HEADERS
    if (url_len < 0 || ca_len < 0 || request_len < 0 || timeout < 0 || cap < 0) {
        code = FETCH_INVALID;
    } else {
        struct fetch_response result = aevix_https_request(method, (const char *)url, (size_t)url_len,
            (const char *)ca, (size_t)ca_len, request, (size_t)request_len,
            (unsigned)timeout, (size_t)cap);
        code = (unsigned)result.error;
        status = (unsigned)result.status;
        len = (int32_t)result.length;
        body = result.body;
    }
#else
    (void)method; (void)url; (void)url_len; (void)ca; (void)ca_len;
    (void)request; (void)request_len; (void)timeout; (void)cap;
#endif
    uint8_t *blob = __aevix_alloc(len + 3);
    blob[0] = (uint8_t)code;
    blob[1] = (uint8_t)(status / 256);
    blob[2] = (uint8_t)(status % 256);
    if (len) memcpy(blob + 3, body, (size_t)len);
    free(body);
    *out_ptr = blob;
    *out_len = len + 3;
}

// Preserve the original builtin and native ABI for existing callers.
void __aevix_https_get_raw(const uint8_t *url, int32_t url_len,
        const uint8_t *ca, int32_t ca_len, int32_t timeout, int32_t cap,
        uint8_t **out_ptr, int32_t *out_len) {
    __aevix_https_request_raw(0, url, url_len, ca, ca_len, NULL, 0, timeout, cap, out_ptr, out_len);
}
