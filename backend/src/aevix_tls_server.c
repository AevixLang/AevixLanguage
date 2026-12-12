/* Standalone OpenSSL 3 server transport. Socket ownership stays with caller. */
#define _POSIX_C_SOURCE 200809L
#ifdef __APPLE__
#define _DARWIN_C_SOURCE 1
#endif
#include <errno.h>
#include <limits.h>
#include <openssl/err.h>
#include <openssl/ssl.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

enum tls_status { TLS_IO = -1, TLS_TIMEOUT = -2, TLS_PROTOCOL = -3, TLS_INVALID = -4 };

struct tls_guard {
#if defined(__linux__)
    sigset_t pipe_only;
    sigset_t before;
    int clear_new_pipe;
#endif
    int active;
};

static int tls_guard_begin(struct tls_guard *g) {
#if defined(__linux__)
    if (sigemptyset(&g->pipe_only) || sigaddset(&g->pipe_only, SIGPIPE) ||
        pthread_sigmask(SIG_BLOCK, &g->pipe_only, &g->before)) return -1;
    sigset_t pending;
    if (sigpending(&pending) < 0) {
        pthread_sigmask(SIG_SETMASK, &g->before, NULL);
        return -1;
    }
    g->clear_new_pipe = !sigismember(&g->before, SIGPIPE) && !sigismember(&pending, SIGPIPE);
#endif
    g->active = 1;
    return 0;
}

static void tls_guard_end(struct tls_guard *g) {
    if (!g->active) return;
#if defined(__linux__)
    if (g->clear_new_pipe) {
        struct timespec nowait = {0, 0};
        while (sigtimedwait(&g->pipe_only, NULL, &nowait) < 0 && errno == EINTR) {}
    }
    pthread_sigmask(SIG_SETMASK, &g->before, NULL);
#endif
    g->active = 0;
}

static int64_t tls_millis(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t) < 0) return -1;
    return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

static int64_t tls_deadline(int ms) {
    int64_t now = tls_millis();
    return ms < 1 || ms > 600000 || now < 0 || now > INT64_MAX - ms ? -1 : now + ms;
}

static int tls_wait(int fd, int ssl_error, int64_t until) {
    short events;
    if (ssl_error == SSL_ERROR_WANT_READ) events = POLLIN;
    else if (ssl_error == SSL_ERROR_WANT_WRITE) events = POLLOUT;
    else return ssl_error == SSL_ERROR_SYSCALL ? TLS_IO : TLS_PROTOCOL;
    struct pollfd p = {fd, events, 0};
    for (;;) {
        int64_t now = tls_millis();
        if (now < 0) return TLS_IO;
        if (now >= until) return TLS_TIMEOUT;
        int64_t remaining = until - now;
        int rc = poll(&p, 1, remaining > INT_MAX ? INT_MAX : (int)remaining);
        if (rc > 0) return p.revents & POLLNVAL ? TLS_IO : 0;
        if (rc == 0) return TLS_TIMEOUT;
        if (errno != EINTR) return TLS_IO;
    }
}

static int tls_no_password(char *buf, int size, int rw, void *userdata) {
    (void)buf; (void)size; (void)rw; (void)userdata;
    return 0;
}

static SSL_CTX *tls_context(const char *chain_file, const char *key_file) {
    if (!chain_file || !key_file) return NULL;
    SSL_CTX *ctx = SSL_CTX_new(TLS_server_method());
    if (!ctx) return NULL;
    SSL_CTX_set_options(ctx, SSL_OP_NO_RENEGOTIATION);
    SSL_CTX_set_default_passwd_cb(ctx, tls_no_password);
    if (!SSL_CTX_set_min_proto_version(ctx, TLS1_2_VERSION) ||
        SSL_CTX_use_certificate_chain_file(ctx, chain_file) != 1 ||
        SSL_CTX_use_PrivateKey_file(ctx, key_file, SSL_FILETYPE_PEM) != 1 ||
        SSL_CTX_check_private_key(ctx) != 1) {
        SSL_CTX_free(ctx);
        return NULL;
    }
    return ctx;
}

static int tls_accept(SSL_CTX *ctx, int fd, int timeout, SSL **out) {
    int64_t until = tls_deadline(timeout);
    if (!ctx || !out || fd < 0 || until < 0) return TLS_INVALID;
    *out = NULL;
#ifdef SO_NOSIGPIPE
    const int yes = 1;
    if (setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &yes, sizeof yes) != 0) return TLS_IO;
#endif
    SSL *s = SSL_new(ctx);
    if (!s || SSL_set_fd(s, fd) != 1) { SSL_free(s); return TLS_IO; }
    for (;;) {
        struct tls_guard guard = {0};
        if (tls_guard_begin(&guard) < 0) { SSL_free(s); return TLS_IO; }
        ERR_clear_error();
        int rc = SSL_accept(s);
        int error = rc == 1 ? 0 : SSL_get_error(s, rc);
        tls_guard_end(&guard);
        if (rc == 1) { *out = s; return 0; }
        int status = tls_wait(fd, error, until);
        if (status < 0) { SSL_free(s); return status; }
    }
}

static int tls_read(SSL *s, void *target, size_t cap, int timeout) {
    int64_t until = tls_deadline(timeout);
    if (!s || !target || !cap || cap > 65536 || until < 0) return TLS_INVALID;
    for (;;) {
        struct tls_guard guard = {0};
        if (tls_guard_begin(&guard) < 0) return TLS_IO;
        ERR_clear_error();
        size_t used = 0;
        int rc = SSL_read_ex(s, target, cap, &used);
        int error = rc == 1 ? 0 : SSL_get_error(s, rc);
        tls_guard_end(&guard);
        if (rc == 1) return (int)used;
        if (error == SSL_ERROR_ZERO_RETURN) return 0;
        int status = tls_wait(SSL_get_fd(s), error, until);
        if (status < 0) return status;
    }
}

static int tls_write(SSL *s, const void *input, size_t len, int timeout) {
    int64_t until = tls_deadline(timeout);
    if (!s || !input || !len || len > 65536 || until < 0) return TLS_INVALID;
    size_t off = 0;
    while (off < len) {
        struct tls_guard guard = {0};
        if (tls_guard_begin(&guard) < 0) return TLS_IO;
        ERR_clear_error();
        size_t sent = 0;
        int rc = SSL_write_ex(s, (const uint8_t *)input + off, len - off, &sent);
        int error = rc == 1 ? 0 : SSL_get_error(s, rc);
        tls_guard_end(&guard);
        if (rc == 1) {
            if (!sent || sent > len - off) return TLS_PROTOCOL;
            off += sent;
        } else {
            int status = tls_wait(SSL_get_fd(s), error, until);
            if (status < 0) return status;
        }
    }
    return (int)off;
}

static int tls_send_close(SSL *s, int timeout) {
    int64_t until = tls_deadline(timeout);
    if (!s || until < 0) return TLS_INVALID;
    for (;;) {
        struct tls_guard guard = {0};
        if (tls_guard_begin(&guard) < 0) return TLS_IO;
        ERR_clear_error();
        int rc = SSL_shutdown(s);
        int error = rc >= 0 ? 0 : SSL_get_error(s, rc);
        tls_guard_end(&guard);
        if (rc >= 0) return 0;
        int status = tls_wait(SSL_get_fd(s), error, until);
        if (status < 0) return status;
    }
}

/* The ordinary runtime keeps the arena and TCP registry. This archive
 * consumes TCP ownership through a narrow symbol only when TLS is linked. */
#include <stdlib.h>
#include <string.h>
extern void *__aevix_alloc(int32_t len);
extern int __aevix_net_take_for_tls(int32_t token);
enum { AEVIX_TLS_CONTEXT = 1, AEVIX_TLS_SESSION = 2, AEVIX_TLS_SLOTS = 16,
       AEVIX_TLS_UNAVAILABLE = -5, AEVIX_TLS_CAPACITY = -6 };

struct tls_slot { unsigned serial; int kind; int fd; SSL_CTX *context; SSL *session; };
static struct tls_slot tls_slots[AEVIX_TLS_SLOTS];
static pthread_mutex_t tls_table_lock = PTHREAD_MUTEX_INITIALIZER;

static struct tls_slot *tls_lookup(int token, int kind) {
    if (token <= 0 || pthread_mutex_lock(&tls_table_lock) != 0) return NULL;
    unsigned encoded = (unsigned)token - 1;
    struct tls_slot *slot = &tls_slots[encoded % AEVIX_TLS_SLOTS];
    if (slot->kind != kind || slot->serial != encoded / AEVIX_TLS_SLOTS) slot = NULL;
    pthread_mutex_unlock(&tls_table_lock);
    return slot;
}
static void tls_retire(struct tls_slot *slot) {
    if (pthread_mutex_lock(&tls_table_lock) != 0) return;
    slot->kind = 0;
    slot->serial += 1;
    pthread_mutex_unlock(&tls_table_lock);
}
static int tls_adopt(int kind, int fd, SSL_CTX *context, SSL *session) {
    if (pthread_mutex_lock(&tls_table_lock) != 0) return TLS_IO;
    int token = AEVIX_TLS_CAPACITY;
    for (unsigned i = 0; i < AEVIX_TLS_SLOTS; ++i) {
        struct tls_slot *slot = &tls_slots[i];
        if (!slot->kind && slot->serial <= ((unsigned)INT_MAX - i - 1) / AEVIX_TLS_SLOTS) {
            slot->kind = kind;
            slot->fd = fd;
            slot->context = context;
            slot->session = session;
            token = (int)(slot->serial * AEVIX_TLS_SLOTS + i + 1);
            break;
        }
    }
    pthread_mutex_unlock(&tls_table_lock);
    return token;
}

int __aevix_tls_context_raw(const uint8_t *chain, int32_t chain_len,
                            const uint8_t *key, int32_t key_len) {
    if (!chain || !key || chain_len < 1 || chain_len > 4096 || key_len < 1 || key_len > 4096 ||
        memchr(chain, 0, (size_t)chain_len) || memchr(key, 0, (size_t)key_len)) return TLS_INVALID;
    char chain_path[4097], key_path[4097];
    memcpy(chain_path, chain, (size_t)chain_len);
    memcpy(key_path, key, (size_t)key_len);
    chain_path[chain_len] = 0;
    key_path[key_len] = 0;
    SSL_CTX *ctx = tls_context(chain_path, key_path);
    if (!ctx) return TLS_PROTOCOL;
    int token = tls_adopt(AEVIX_TLS_CONTEXT, -1, ctx, NULL);
    if (token < 0) SSL_CTX_free(ctx);
    return token;
}

int __aevix_tls_context_close_raw(int32_t token) {
    struct tls_slot *slot = tls_lookup(token, AEVIX_TLS_CONTEXT);
    if (!slot) return TLS_INVALID;
    SSL_CTX_free(slot->context);
    tls_retire(slot);
    return 0;
}

int __aevix_tls_accept_raw(int32_t context, int32_t connection, int32_t timeout) {
    if (timeout < 1 || timeout > 600000) return TLS_INVALID;
    struct tls_slot *parent = tls_lookup(context, AEVIX_TLS_CONTEXT);
    if (!parent) return TLS_INVALID;
    int fd = __aevix_net_take_for_tls(connection);
    if (fd < 0) return fd;
    SSL *s = NULL;
    int ready = tls_accept(parent->context, fd, timeout, &s);
    if (ready != 0) { close(fd); return ready; }
    int token = tls_adopt(AEVIX_TLS_SESSION, fd, NULL, s);
    if (token < 0) { SSL_free(s); close(fd); }
    return token;
}

int __aevix_tls_session_close_raw(int32_t token, int32_t timeout) {
    if (timeout < 0 || timeout > 600000) return TLS_INVALID;
    struct tls_slot *slot = tls_lookup(token, AEVIX_TLS_SESSION);
    if (!slot) return TLS_INVALID;
    int status = timeout ? tls_send_close(slot->session, timeout) : 0;
    SSL_free(slot->session);
    close(slot->fd);
    tls_retire(slot);
    return status;
}

int __aevix_tls_send_raw(int32_t token, const uint8_t *input, int32_t len, int32_t timeout) {
    struct tls_slot *slot = tls_lookup(token, AEVIX_TLS_SESSION);
    return !slot || len < 0 ? TLS_INVALID : tls_write(slot->session, input, (size_t)len, timeout);
}

void __aevix_tls_receive_raw(int32_t token, int32_t wanted, int32_t timeout,
                             uint8_t **out_ptr, int32_t *out_len) {
    int result = -5;
    uint8_t *bytes = NULL;
    struct tls_slot *slot = tls_lookup(token, AEVIX_TLS_SESSION);
    result = TLS_INVALID;
    if (slot && wanted > 0 && wanted <= 65536 && timeout > 0 && timeout <= 600000) {
        bytes = malloc((size_t)wanted);
        result = bytes ? tls_read(slot->session, bytes, (size_t)wanted, timeout) : TLS_IO;
    }
    int len = result > 0 ? result : 0;
    uint8_t *blob = __aevix_alloc(len + 1);
    blob[0] = result > 0 ? 0 : (uint8_t)(1 - result);
    if (len) memcpy(blob + 1, bytes, (size_t)len);
    free(bytes);
    *out_ptr = blob;
    *out_len = len + 1;
}
