/* Generation-tagged TCP descriptors. Single synchronous owner; the same
 * token must not be shared by threads. Binding and connecting accept
 * numeric literals, not DNS names. */
#if !defined(_WIN32)
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <pthread.h>
#include <stdint.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

enum { NET_INVALID = -1, NET_TIMEOUT = -2, NET_IO = -3, NET_CAPACITY = -4 };
enum { NET_LISTENER = 1, NET_CONNECTION = 2, NET_SLOTS = 64, NET_CHUNK = 65536 };

struct aevix_net_slot { unsigned serial; int kind; int fd; };
static struct aevix_net_slot aevix_net_slots[NET_SLOTS];
static pthread_mutex_t aevix_net_table_lock = PTHREAD_MUTEX_INITIALIZER;

/* The caller holds aevix_net_table_lock. */
static struct aevix_net_slot *aevix_net_lookup(int token, int kind) {
    if (token <= 0) return NULL;
    unsigned encoded = (unsigned)token - 1;
    struct aevix_net_slot *slot = &aevix_net_slots[encoded % NET_SLOTS];
    if (!slot->kind || (kind && kind != slot->kind) || slot->serial != encoded / NET_SLOTS)
        return NULL;
    return slot;
}

/* The owning thread prevents close from racing I/O on the same socket.
 * The table lock also prevents separate owners from racing slot reuse. */
static int aevix_net_borrow_fd(int token, int kind) {
    if (pthread_mutex_lock(&aevix_net_table_lock) != 0) return NET_IO;
    struct aevix_net_slot *slot = aevix_net_lookup(token, kind);
    int fd = slot ? slot->fd : NET_INVALID;
    pthread_mutex_unlock(&aevix_net_table_lock);
    return fd;
}

static int aevix_net_adopt(int fd, int kind) {
    if (pthread_mutex_lock(&aevix_net_table_lock) != 0) {
        close(fd);
        return NET_IO;
    }
    int result = NET_CAPACITY;
    for (unsigned i = 0; i < NET_SLOTS; ++i) {
        struct aevix_net_slot *slot = &aevix_net_slots[i];
        if (!slot->kind && slot->serial <= ((unsigned)INT_MAX - i - 1) / NET_SLOTS) {
            slot->kind = kind;
            slot->fd = fd;
            result = (int)(slot->serial * NET_SLOTS + i + 1);
            break;
        }
    }
    pthread_mutex_unlock(&aevix_net_table_lock);
    if (result < 0) close(fd);
    return result;
}

static int aevix_net_configure(int fd) {
    int flags = fcntl(fd, F_GETFL);
    int descriptor_flags = fcntl(fd, F_GETFD);
    if (flags < 0 || descriptor_flags < 0 ||
        fcntl(fd, F_SETFL, flags | O_NONBLOCK) < 0 ||
        fcntl(fd, F_SETFD, descriptor_flags | FD_CLOEXEC) < 0) return -1;
#ifdef SO_NOSIGPIPE
    int yes = 1;
    if (setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &yes, sizeof yes) < 0) return -1;
#endif
    return 0;
}

static int64_t aevix_net_monotonic_ms(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) < 0 || ts.tv_sec < 0 ||
        (uint64_t)ts.tv_sec > (INT64_MAX - 999) / 1000) return -1;
    return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

static int64_t aevix_net_deadline_after(int timeout) {
    if (timeout < 0 || timeout > 600000) return -1;
    int64_t now = aevix_net_monotonic_ms();
    return now < 0 || now > INT64_MAX - timeout ? -1 : now + timeout;
}

static int aevix_net_wait_until(int fd, short events, int64_t deadline) {
    struct pollfd p = {fd, events, 0};
    for (;;) {
        int64_t now = aevix_net_monotonic_ms();
        if (now < 0) return NET_IO;
        if (now >= deadline) return NET_TIMEOUT;
        int64_t left = deadline - now;
        int rc = poll(&p, 1, left > INT_MAX ? INT_MAX : (int)left);
        if (rc > 0) return p.revents & POLLNVAL ? NET_IO : 0;
        if (rc == 0) return NET_TIMEOUT;
        if (errno != EINTR) return NET_IO;
    }
}

enum { NET_WATCH_BYTES = 6, NET_WATCH_READ = 1, NET_WATCH_WRITE = 2,
       NET_READY_READ = 1, NET_READY_WRITE = 2, NET_READY_HANGUP = 4,
       NET_READY_ERROR = 8 };

static int aevix_net_poll_snapshot(struct pollfd *snapshot, int count,
                                   int timeout_ms, int64_t deadline) {
    for (;;) {
        int delay = 0;
        if (timeout_ms) {
            int64_t now = aevix_net_monotonic_ms();
            if (now < 0) return NET_IO;
            if (now >= deadline) return 0;
            delay = (int)(deadline - now);
        }
        int rc = poll(snapshot, (nfds_t)count, delay);
        if (rc >= 0) return rc;
        if (errno != EINTR || !timeout_ms) return NET_IO;
    }
}

static int aevix_net_watch_snapshot(const int32_t *tokens, const uint8_t *kinds,
                                    struct pollfd *snapshot, int count) {
    if (pthread_mutex_lock(&aevix_net_table_lock) != 0) return NET_IO;
    int status = 0;
    for (int i = 0; i < count; ++i) {
        struct aevix_net_slot *slot = aevix_net_lookup(tokens[i], kinds[i]);
        if (!slot) { status = NET_INVALID; break; }
        /* Pin the original file description without holding the table lock
         * across poll. Never wait on an fd number that could be recycled. */
        snapshot[i].fd = fcntl(slot->fd, F_DUPFD_CLOEXEC, 0);
        if (snapshot[i].fd < 0) { status = NET_IO; break; }
    }
    pthread_mutex_unlock(&aevix_net_table_lock);
    return status;
}

static int aevix_net_watch_revalidate(const int32_t *tokens, const uint8_t *kinds, int count) {
    if (pthread_mutex_lock(&aevix_net_table_lock) != 0) return NET_IO;
    int status = 0;
    for (int i = 0; i < count; ++i) {
        if (!aevix_net_lookup(tokens[i], kinds[i])) { status = NET_INVALID; break; }
    }
    pthread_mutex_unlock(&aevix_net_table_lock);
    return status;
}

/* On success the output holds one readiness byte per request in source
 * order. On any failure none of the caller's output bytes are changed. */
static int aevix_net_wait_ready(const uint8_t *input, int length, int timeout_ms, uint8_t *output) {
    if (!input || !output || timeout_ms < 0 || timeout_ms > 600000 ||
        length < NET_WATCH_BYTES || length > NET_SLOTS * NET_WATCH_BYTES ||
        length % NET_WATCH_BYTES) return NET_INVALID;
    int64_t deadline = timeout_ms ? aevix_net_deadline_after(timeout_ms) : 0;
    if (deadline < 0) return NET_IO;
    const int count = length / NET_WATCH_BYTES;
    struct pollfd snapshot[NET_SLOTS];
    int32_t tokens[NET_SLOTS];
    uint8_t kinds[NET_SLOTS];
    uint8_t seen[NET_SLOTS] = {0};
    for (int i = 0; i < count; ++i) {
        const uint8_t *p = input + i * NET_WATCH_BYTES;
        uint32_t token = (uint32_t)p[0] | (uint32_t)p[1] << 8 |
                         (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
        unsigned kind = p[4], interest = p[5];
        if (!token || token > INT32_MAX || (kind != NET_LISTENER && kind != NET_CONNECTION) ||
            !interest || (interest & ~(NET_WATCH_READ | NET_WATCH_WRITE)) ||
            (kind == NET_LISTENER && interest != NET_WATCH_READ)) return NET_INVALID;
        unsigned index = (token - 1) % NET_SLOTS;
        if (seen[index]) return NET_INVALID;
        seen[index] = 1;
        tokens[i] = (int32_t)token;
        kinds[i] = (uint8_t)kind;
        short events = 0;
        if (interest & NET_WATCH_READ) events |= POLLIN;
        if (interest & NET_WATCH_WRITE) events |= POLLOUT;
#ifdef POLLRDHUP
        if (kind == NET_CONNECTION && (interest & NET_WATCH_READ)) events |= POLLRDHUP;
#endif
        snapshot[i] = (struct pollfd){ -1, events, 0 };
    }
    int status = aevix_net_watch_snapshot(tokens, kinds, snapshot, count);
    int available = 0;
    if (!status) {
        available = aevix_net_poll_snapshot(snapshot, count, timeout_ms, deadline);
        if (available < 0) status = available;
        else status = aevix_net_watch_revalidate(tokens, kinds, count);
    }
    for (int i = 0; i < count; ++i) {
        if (snapshot[i].fd >= 0) close(snapshot[i].fd);
    }
    if (status) return status;
    for (int i = 0; i < count; ++i) {
        short ready = available ? snapshot[i].revents : 0;
        uint8_t event = 0;
        if ((snapshot[i].events & POLLIN) && (ready & POLLIN)) event |= NET_READY_READ;
        if ((snapshot[i].events & POLLOUT) && (ready & POLLOUT)) event |= NET_READY_WRITE;
        if (ready & POLLHUP) event |= NET_READY_HANGUP;
#ifdef POLLRDHUP
        if (ready & POLLRDHUP) event |= NET_READY_HANGUP;
#endif
        if (ready & (POLLERR | POLLNVAL)) event |= NET_READY_ERROR;
        output[i] = event;
    }
    return count;
}

union aevix_net_address {
    struct sockaddr sa;
    struct sockaddr_in v4;
    struct sockaddr_in6 v6;
};

static socklen_t aevix_net_address_for(union aevix_net_address *out, int family, const char *host, int len, int port) {
    if (!host || len < 1 || len > 45 || port < 0 || port > 65535 ||
        memchr(host, 0, (size_t)len)) return 0;
    char text[46];
    memcpy(text, host, (size_t)len);
    text[len] = '\0';
    memset(out, 0, sizeof *out);
    if (family == 4) {
#ifdef __APPLE__
        out->v4.sin_len = sizeof out->v4;
#endif
        out->v4.sin_family = AF_INET;
        out->v4.sin_port = htons((uint16_t)port);
        return inet_pton(AF_INET, text, &out->v4.sin_addr) == 1 ? sizeof out->v4 : 0;
    }
    if (family == 6) {
#ifdef __APPLE__
        out->v6.sin6_len = sizeof out->v6;
#endif
        out->v6.sin6_family = AF_INET6;
        out->v6.sin6_port = htons((uint16_t)port);
        return inet_pton(AF_INET6, text, &out->v6.sin6_addr) == 1 ? sizeof out->v6 : 0;
    }
    return 0;
}

int __aevix_net_tcp_close_raw(int token, int kind) {
    if (kind != NET_LISTENER && kind != NET_CONNECTION) return NET_INVALID;
    if (pthread_mutex_lock(&aevix_net_table_lock) != 0) return NET_IO;
    struct aevix_net_slot *slot = aevix_net_lookup(token, kind);
    int fd = NET_INVALID;
    if (slot) {
        fd = slot->fd;
        slot->kind = 0;
        slot->serial += 1;
    }
    pthread_mutex_unlock(&aevix_net_table_lock);
    if (fd < 0) return fd;
    return close(fd) < 0 ? NET_IO : 0;
}

int __aevix_net_tcp_listen_literal_raw(int family, const uint8_t *host, int host_len, int port, int backlog) {
    union aevix_net_address addr;
    socklen_t len = aevix_net_address_for(&addr, family, (const char *)host, host_len, port);
    if (!len || backlog < 1 || backlog > NET_SLOTS) return NET_INVALID;
    int fd = socket(addr.sa.sa_family, SOCK_STREAM, 0);
    if (fd < 0) return NET_IO;
    const int one = 1;
    if ((family == 6 && setsockopt(fd, IPPROTO_IPV6, IPV6_V6ONLY, &one, sizeof one) < 0) ||
        aevix_net_configure(fd) < 0 || bind(fd, &addr.sa, len) < 0 || listen(fd, backlog) < 0) {
        close(fd);
        return NET_IO;
    }
    return aevix_net_adopt(fd, NET_LISTENER);
}

int __aevix_net_tcp_listen_loopback_raw(int family, int port, int backlog) {
    const char *ip = family == 4 ? "127.0.0.1" : "::1";
    return __aevix_net_tcp_listen_literal_raw(family, (const uint8_t *)ip, (int)strlen(ip), port, backlog);
}

int __aevix_net_tcp_local_port_raw(int token) {
    int fd = aevix_net_borrow_fd(token, NET_LISTENER);
    if (fd < 0) return fd;
    union aevix_net_address addr;
    socklen_t len = sizeof addr;
    if (getsockname(fd, &addr.sa, &len) < 0) return NET_IO;
    if (addr.sa.sa_family == AF_INET) return ntohs(addr.v4.sin_port);
    if (addr.sa.sa_family == AF_INET6) return ntohs(addr.v6.sin6_port);
    return NET_IO;
}

int __aevix_net_tcp_connect_literal_raw(int family, const uint8_t *host, int len, int port, int timeout) {
    union aevix_net_address addr;
    socklen_t addrlen = aevix_net_address_for(&addr, family, (const char*)host, len, port);
    int64_t deadline = aevix_net_deadline_after(timeout);
    if (!addrlen || port == 0 || deadline < 0) return NET_INVALID;
    int fd = socket(addr.sa.sa_family, SOCK_STREAM, 0);
    if (fd < 0) return NET_IO;
    if (aevix_net_configure(fd) < 0) { close(fd); return NET_IO; }
    if (connect(fd, &addr.sa, addrlen) < 0) {
        if (errno != EINPROGRESS && errno != EALREADY && errno != EINTR) {
            close(fd); return NET_IO;
        }
        int status = aevix_net_wait_until(fd, POLLOUT, deadline);
        if (status < 0) { close(fd); return status; }
        int error = 0;
        socklen_t sz = sizeof error;
        if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &error, &sz) < 0 || error) {
            close(fd); return NET_IO;
        }
    }
    return aevix_net_adopt(fd, NET_CONNECTION);
}

int __aevix_net_tcp_accept_raw(int token, int timeout) {
    int listener_fd = aevix_net_borrow_fd(token, NET_LISTENER);
    int64_t deadline = aevix_net_deadline_after(timeout);
    if (listener_fd < 0) return listener_fd;
    if (deadline < 0) return NET_INVALID;
    for (;;) {
        int fd = accept(listener_fd, NULL, NULL);
        if (fd >= 0) {
            if (aevix_net_configure(fd) < 0) { close(fd); return NET_IO; }
            return aevix_net_adopt(fd, NET_CONNECTION);
        }
        if (errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR) return NET_IO;
        int status = aevix_net_wait_until(listener_fd, POLLIN, deadline);
        if (status < 0) return status;
    }
}

static int aevix_net_transfer(int token, void *target, const void *input, int len, int timeout) {
    int fd = aevix_net_borrow_fd(token, NET_CONNECTION);
    int64_t deadline = aevix_net_deadline_after(timeout);
    if (fd < 0) return fd;
    if ((!target && !input) || len <= 0 || len > NET_CHUNK || deadline < 0) return NET_INVALID;
    for (;;) {
        ssize_t n;
        if (target) {
            n = recv(fd, target, (size_t)len, 0);
        } else {
#ifdef MSG_NOSIGNAL
            n = send(fd, input, (size_t)len, MSG_NOSIGNAL);
#else
            n = send(fd, input, (size_t)len, 0);
#endif
        }
        if (n >= 0) return (int)n;
        if (errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR) return NET_IO;
        int status = aevix_net_wait_until(fd, target ? POLLIN : POLLOUT, deadline);
        if (status < 0) return status;
    }
}

static int aevix_net_read_chunk(int token, void *buffer, int len, int timeout) {
    return aevix_net_transfer(token, buffer, NULL, len, timeout);
}
int __aevix_net_tcp_send_raw(int token, const uint8_t *buffer, int len, int timeout) {
    return aevix_net_transfer(token, NULL, buffer, len, timeout);
}

#else
int __aevix_net_tcp_listen_literal_raw(int family, const uint8_t *host, int host_len, int port, int backlog) {
    (void)family; (void)host; (void)host_len; (void)port; (void)backlog; return -5;
}
int __aevix_net_tcp_listen_loopback_raw(int family, int port, int backlog) {
    (void)family; (void)port; (void)backlog; return -5;
}
int __aevix_net_tcp_local_port_raw(int token) { (void)token; return -5; }
int __aevix_net_tcp_connect_literal_raw(int family, const uint8_t *host, int len, int port, int timeout) {
    (void)family; (void)host; (void)len; (void)port; (void)timeout; return -5;
}
int __aevix_net_tcp_accept_raw(int token, int timeout) { (void)token; (void)timeout; return -5; }
int __aevix_net_tcp_close_raw(int token, int kind) { (void)token; (void)kind; return -5; }
static int aevix_net_read_chunk(int token, void *buffer, int len, int timeout) {
    (void)token; (void)buffer; (void)len; (void)timeout; return -5;
}
int __aevix_net_tcp_send_raw(int token, const uint8_t *buffer, int len, int timeout) {
    (void)token; (void)buffer; (void)len; (void)timeout; return -5;
}
#endif

/* A one-byte status followed by exact data. Data is copied to the
 * calling arena; the socket and its generation stay outside the arena. */
void __aevix_net_tcp_receive_raw(int token, int wanted, int timeout,
                                uint8_t **out_ptr, int32_t *out_len) {
    int result = -1;
    uint8_t *chunk = NULL;
    if (wanted > 0 && wanted <= 65536 && timeout >= 0 && timeout <= 600000) {
        chunk = malloc((size_t)wanted);
        result = chunk ? aevix_net_read_chunk(token, chunk, wanted, timeout) : -3;
    }
    int length = result > 0 ? result : 0;
    uint8_t *blob = __aevix_alloc(length + 1);
    blob[0] = result > 0 ? 0 : (uint8_t)(1 - result);
    if (length) memcpy(blob + 1, chunk, (size_t)length);
    free(chunk);
    *out_ptr = blob;
    *out_len = length + 1;
}


// One status byte, followed on success by one event mask per watch.
void __aevix_net_tcp_wait_ready_raw(const uint8_t *input, int32_t len, int32_t timeout_ms,
                                    uint8_t **out_ptr, int32_t *out_len) {
#if defined(_WIN32)
    (void)input; (void)len; (void)timeout_ms;
    uint8_t *blob = __aevix_alloc(1);
    blob[0] = 5;
    *out_ptr = blob;
    *out_len = 1;
#else
    uint8_t events[NET_SLOTS];
    int rc = aevix_net_wait_ready(input, len, timeout_ms, events);
    int count = rc >= 0 ? rc : 0;
    uint8_t *blob = __aevix_alloc(count + 1);
    blob[0] = rc >= 0 ? 0 : (uint8_t)-rc;
    if (count) memcpy(blob + 1, events, (size_t)count);
    *out_ptr = blob;
    *out_len = count + 1;
#endif
}
