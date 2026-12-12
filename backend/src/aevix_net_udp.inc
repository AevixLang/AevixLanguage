#define AEVIX_UDP_API static
#include "aevix_net_udp.h"

#if !defined(_WIN32)
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <pthread.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/uio.h>
#include <time.h>
#include <unistd.h>

struct aevix_udp_internal_slot { unsigned generation; int family, fd; };
static struct aevix_udp_internal_slot aevix_udp_internal_slots[AEVIX_UDP_SLOT_COUNT];
static pthread_mutex_t aevix_udp_internal_table_lock = PTHREAD_MUTEX_INITIALIZER;

union aevix_udp_internal_sockaddr_ip { struct sockaddr generic; struct sockaddr_in v4; struct sockaddr_in6 v6; };

/* Call with the table locked. The token can never designate a newer socket. */
static struct aevix_udp_internal_slot *aevix_udp_internal_lookup(int token) {
    if (token <= 0) return NULL;
    unsigned encoded = (unsigned)token - 1;
    struct aevix_udp_internal_slot *s = &aevix_udp_internal_slots[encoded % AEVIX_UDP_SLOT_COUNT];
    return s->family && s->generation == encoded / AEVIX_UDP_SLOT_COUNT ? s : NULL;
}

static int aevix_udp_internal_adopt(int fd, int family) {
    if (pthread_mutex_lock(&aevix_udp_internal_table_lock) != 0) { close(fd); return AEVIX_UDP_IO; }
    int out = AEVIX_UDP_CAPACITY;
    for (unsigned i = 0; i < AEVIX_UDP_SLOT_COUNT; ++i) {
        struct aevix_udp_internal_slot *s = &aevix_udp_internal_slots[i];
        if (!s->family && s->generation <= ((unsigned)INT_MAX - 1 - i) / AEVIX_UDP_SLOT_COUNT) {
            s->fd = fd;
            s->family = family;
            out = (int)(s->generation * AEVIX_UDP_SLOT_COUNT + i + 1);
            break;
        }
    }
    pthread_mutex_unlock(&aevix_udp_internal_table_lock);
    if (out < 0) close(fd);
    return out;
}

/* Duplicate while locked so close + aevix_udp_internal_slot reuse cannot redirect an operation. */
static int aevix_udp_internal_lease(int token, int family) {
    if (pthread_mutex_lock(&aevix_udp_internal_table_lock) != 0) return AEVIX_UDP_IO;
    struct aevix_udp_internal_slot *s = aevix_udp_internal_lookup(token);
    int out = AEVIX_UDP_STALE;
    if (s) {
        if (family && s->family != family) out = AEVIX_UDP_INVALID;
        else {
            int fd = fcntl(s->fd, F_DUPFD_CLOEXEC, 0);
            out = fd >= 0 ? fd : AEVIX_UDP_IO;
        }
    }
    pthread_mutex_unlock(&aevix_udp_internal_table_lock);
    return out;
}

static socklen_t aevix_udp_internal_address_for(union aevix_udp_internal_sockaddr_ip *out, int family, const char *ip, int n,
                            uint32_t scope, int port) {
    if (!ip || n < 1 || n > 45 || port < 0 || port > 65535 ||
        memchr(ip, '\0', (size_t)n)) return 0;
    char text[46];
    memcpy(text, ip, (size_t)n);
    text[n] = '\0';
    memset(out, 0, sizeof *out);
    if (family == 4 && scope == 0) {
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
        out->v6.sin6_scope_id = scope;
        if (inet_pton(AF_INET6, text, &out->v6.sin6_addr) == 1 &&
            !IN6_IS_ADDR_V4MAPPED(&out->v6.sin6_addr)) return sizeof out->v6;
    }
    return 0;
}

static int aevix_udp_internal_decode_peer(const union aevix_udp_internal_sockaddr_ip *address, socklen_t len, struct aevix_udp_peer *out) {
    const void *ip;
    struct aevix_udp_peer peer = {0};
    if (len >= sizeof address->v4 && address->v4.sin_family == AF_INET) {
        peer.family = 4;
        peer.port = ntohs(address->v4.sin_port);
        ip = &address->v4.sin_addr;
    } else if (len >= sizeof address->v6 && address->v6.sin6_family == AF_INET6) {
        peer.family = 6;
        peer.port = ntohs(address->v6.sin6_port);
        peer.scope = address->v6.sin6_scope_id;
        ip = &address->v6.sin6_addr;
    } else return AEVIX_UDP_IO;
    if (!inet_ntop(peer.family == 4 ? AF_INET : AF_INET6, ip, peer.address, sizeof peer.address))
        return AEVIX_UDP_IO;
    *out = peer;
    return 0;
}

static int64_t aevix_udp_internal_monotonic_ns(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) < 0 || ts.tv_sec < 0 ||
        (uint64_t)ts.tv_sec > ((uint64_t)INT64_MAX - 999999999) / 1000000000) return -1;
    return (int64_t)ts.tv_sec * 1000000000 + ts.tv_nsec;
}

static int aevix_udp_internal_make_deadline(int timeout, int64_t *out) {
    if (timeout < 0 || timeout > 600000) return AEVIX_UDP_INVALID;
    int64_t now = aevix_udp_internal_monotonic_ns(), window = (int64_t)timeout * 1000000;
    if (now < 0 || now > INT64_MAX - window) return AEVIX_UDP_IO;
    *out = now + window;
    return 0;
}

static int aevix_udp_internal_wait_until(int fd, short events, int64_t deadline) {
    for (;;) {
        int64_t now = aevix_udp_internal_monotonic_ns();
        if (now < 0) return AEVIX_UDP_IO;
        if (now >= deadline) return AEVIX_UDP_TIMEOUT;
        int64_t remaining = deadline - now;
        int ms = (int)(remaining / 1000000 + (remaining % 1000000 != 0));
        struct pollfd p = {fd, events, 0};
        int n = poll(&p, 1, ms);
        if (n > 0) return p.revents & POLLNVAL ? AEVIX_UDP_IO : 0;
        if (n < 0 && errno != EINTR) return AEVIX_UDP_IO;
    }
}

static int aevix_udp_bind(int family, const char *address, int len, uint32_t scope, int port) {
    union aevix_udp_internal_sockaddr_ip endpoint;
    socklen_t size = aevix_udp_internal_address_for(&endpoint, family, address, len, scope, port);
    if (!size) return AEVIX_UDP_INVALID;
#ifdef __linux__
    int fd = socket(family == 4 ? AF_INET : AF_INET6, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
#else
    int fd = socket(family == 4 ? AF_INET : AF_INET6, SOCK_DGRAM, 0);
#endif
    if (fd < 0) return AEVIX_UDP_IO;
#ifndef __linux__
    int flags = fcntl(fd, F_GETFL);
    if (fcntl(fd, F_SETFD, FD_CLOEXEC) < 0 || flags < 0 ||
        fcntl(fd, F_SETFL, flags | O_NONBLOCK) < 0) {
        close(fd);
        return AEVIX_UDP_IO;
    }
#endif
    const int v6only = 1;
    if ((family == 6 && setsockopt(fd, IPPROTO_IPV6, IPV6_V6ONLY, &v6only, sizeof v6only) < 0) ||
        bind(fd, &endpoint.generic, size) < 0) {
        close(fd);
        return AEVIX_UDP_IO;
    }
    return aevix_udp_internal_adopt(fd, family);
}

static int aevix_udp_local(int token, struct aevix_udp_peer *out) {
    if (!out) return AEVIX_UDP_INVALID;
    int fd = aevix_udp_internal_lease(token, 0);
    if (fd < 0) return fd;
    union aevix_udp_internal_sockaddr_ip endpoint;
    socklen_t len = sizeof endpoint;
    int status = getsockname(fd, &endpoint.generic, &len) < 0
               ? AEVIX_UDP_IO : aevix_udp_internal_decode_peer(&endpoint, len, out);
    close(fd);
    return status;
}

static int aevix_udp_close(int token) {
    if (pthread_mutex_lock(&aevix_udp_internal_table_lock) != 0) return AEVIX_UDP_IO;
    struct aevix_udp_internal_slot *s = aevix_udp_internal_lookup(token);
    int fd = AEVIX_UDP_STALE;
    if (s) {
        fd = s->fd;
        s->family = 0;
        ++s->generation;
    }
    pthread_mutex_unlock(&aevix_udp_internal_table_lock);
    if (fd < 0) return fd;
    return close(fd) == 0 ? 0 : AEVIX_UDP_IO;
}

static int aevix_udp_send(int token, int family, const char *address, int address_len, uint32_t scope,
                   int port, const void *bytes, int len, int timeout_ms) {
    union aevix_udp_internal_sockaddr_ip endpoint;
    socklen_t endpoint_len = aevix_udp_internal_address_for(&endpoint, family, address, address_len, scope, port);
    if (!endpoint_len || port == 0 || (!bytes && len) || len < 0 || len > AEVIX_UDP_LIMIT)
        return AEVIX_UDP_INVALID;
    int64_t deadline;
    int result = aevix_udp_internal_make_deadline(timeout_ms, &deadline);
    if (result < 0) return result;
    int fd = aevix_udp_internal_lease(token, family);
    if (fd < 0) return fd;
    for (;;) {
        ssize_t n = sendto(fd, bytes ? bytes : "", (size_t)len, 0, &endpoint.generic, endpoint_len);
        if (n >= 0) { result = n == len ? len : AEVIX_UDP_IO; break; }
        if (errno == EMSGSIZE) { result = AEVIX_UDP_MESSAGE_TOO_LARGE; break; }
        if (errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR) { result = AEVIX_UDP_IO; break; }
        result = aevix_udp_internal_wait_until(fd, POLLOUT, deadline);
        if (result < 0) break;
    }
    close(fd);
    return result;
}

static int aevix_udp_receive(int token, void *bytes, int capacity, int timeout_ms,
                      struct aevix_udp_peer *peer) {
    if ((!bytes && capacity) || !peer || capacity < 0 || capacity > AEVIX_UDP_LIMIT)
        return AEVIX_UDP_INVALID;
    int64_t deadline;
    int result = aevix_udp_internal_make_deadline(timeout_ms, &deadline);
    if (result < 0) return result;
    int fd = aevix_udp_internal_lease(token, 0);
    if (fd < 0) return fd;
    for (;;) {
        union aevix_udp_internal_sockaddr_ip sender;
        unsigned char placeholder;
        /* Darwin can mark even an empty packet truncated for a zero-length
         * iovec. A private byte separates its kernel behavior from our API. */
        struct iovec chunk = {capacity ? bytes : &placeholder, capacity ? (size_t)capacity : 1};
        struct msghdr packet = {0};
        packet.msg_name = &sender;
        packet.msg_namelen = sizeof sender;
        packet.msg_iov = &chunk;
        packet.msg_iovlen = 1;
        ssize_t n = recvmsg(fd, &packet, 0);
        if (n >= 0) {
            if ((packet.msg_flags & MSG_TRUNC) || n > capacity) result = AEVIX_UDP_TRUNCATED;
            else {
                result = aevix_udp_internal_decode_peer(&sender, packet.msg_namelen, peer);
                if (result == 0) result = (int)n;
            }
            break;
        }
        if (errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR) { result = AEVIX_UDP_IO; break; }
        result = aevix_udp_internal_wait_until(fd, POLLIN, deadline);
        if (result < 0) break;
    }
    close(fd);
    return result;
}
#else
static int aevix_udp_bind(int f, const char *a, int l, uint32_t s, int p) {
    (void)f; (void)a; (void)l; (void)s; (void)p; return AEVIX_UDP_UNSUPPORTED;
}
static int aevix_udp_local(int t, struct aevix_udp_peer *o) { (void)t; (void)o; return AEVIX_UDP_UNSUPPORTED; }
static int aevix_udp_close(int t) { (void)t; return AEVIX_UDP_UNSUPPORTED; }
static int aevix_udp_send(int t, int f, const char *a, int l, uint32_t s, int p,
                   const void *b, int n, int m) {
    (void)t; (void)f; (void)a; (void)l; (void)s; (void)p; (void)b; (void)n; (void)m;
    return AEVIX_UDP_UNSUPPORTED;
}
static int aevix_udp_receive(int t, void *b, int c, int m, struct aevix_udp_peer *p) {
    (void)t; (void)b; (void)c; (void)m; (void)p; return AEVIX_UDP_UNSUPPORTED;
}
#endif

/* Arena adapter: failure is one byte; success carries endpoint and bytes.
 * Header: status, family, big-endian port, big-endian scope, address length. */
static void aevix_udp_blob(int result, const struct aevix_udp_peer *peer,
                           const uint8_t *bytes, uint8_t **out, int32_t *out_len) {
    if (result < 0) {
        uint8_t *data = __aevix_alloc(1);
        data[0] = (uint8_t)(-result);
        *out = data;
        *out_len = 1;
        return;
    }
    const size_t addr = strlen(peer->address);
    if (!addr || addr > 45 || result > AEVIX_UDP_LIMIT) {
        aevix_udp_blob(AEVIX_UDP_IO, NULL, NULL, out, out_len);
        return;
    }
    int32_t count = (int32_t)addr + 9 + result;
    uint8_t *data = __aevix_alloc(count);
    data[0] = 0;
    data[1] = (uint8_t)peer->family;
    data[2] = (uint8_t)((unsigned)peer->port >> 8);
    data[3] = (uint8_t)peer->port;
    data[4] = (uint8_t)(peer->scope >> 24);
    data[5] = (uint8_t)(peer->scope >> 16);
    data[6] = (uint8_t)(peer->scope >> 8);
    data[7] = (uint8_t)peer->scope;
    data[8] = (uint8_t)addr;
    memcpy(data + 9, peer->address, addr);
    if (result) memcpy(data + 9 + addr, bytes, (size_t)result);
    *out = data;
    *out_len = count;
}

int __aevix_udp_bind_raw(int32_t family, const uint8_t *address, int32_t address_len,
                         uint32_t scope, int32_t port) {
    return aevix_udp_bind(family, (const char *)address, address_len, scope, port);
}
int __aevix_udp_close_raw(int32_t token) { return aevix_udp_close(token); }

void __aevix_udp_local_raw(int32_t token, uint8_t **out, int32_t *out_len) {
    struct aevix_udp_peer peer = {0};
    int status = aevix_udp_local(token, &peer);
    aevix_udp_blob(status, &peer, NULL, out, out_len);
}

int __aevix_udp_send_raw(int32_t token, int32_t family, const uint8_t *address, int32_t address_len,
                        uint32_t scope, int32_t port, const uint8_t *bytes, int32_t length, int32_t timeout) {
    return aevix_udp_send(token, family, (const char *)address, address_len, scope, port,
                          bytes, length, timeout);
}
void __aevix_udp_receive_raw(int32_t token, int32_t capacity, int32_t timeout,
                             uint8_t **out, int32_t *out_len) {
    struct aevix_udp_peer peer = {0};
    int result = AEVIX_UDP_INVALID;
    uint8_t *bytes = NULL;
    if (capacity >= 0 && capacity <= AEVIX_UDP_LIMIT) {
        bytes = malloc(capacity ? (size_t)capacity : 1);
        result = bytes ? aevix_udp_receive(token, bytes, capacity, timeout, &peer) : AEVIX_UDP_IO;
    }
    aevix_udp_blob(result, &peer, bytes, out, out_len);
    free(bytes);
}
