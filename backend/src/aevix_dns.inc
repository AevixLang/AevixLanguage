#if !defined(_WIN32)
#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif
#include "aevix_dns.h"

#include <arpa/inet.h>
#include <errno.h>
#include <netdb.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#ifndef AEVIX_DNS_GETADDRINFO
#define AEVIX_DNS_GETADDRINFO getaddrinfo
#endif
#ifndef AEVIX_DNS_FREEADDRINFO
#define AEVIX_DNS_FREEADDRINFO freeaddrinfo
#endif

struct aevix_dns_internal_dns_job {
    _Atomic int refs;
    _Atomic int done;
    int family;
    int status;
    char host[AEVIX_DNS_MAX_NAME + 1];
    struct aevix_dns_answer answer;
};
static _Atomic int aevix_dns_internal_active_workers;

static int aevix_dns_internal_alnum_ascii(unsigned char c) {
    return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9');
}

static int aevix_dns_internal_numeric_component(const char *p, int length) {
    int i = 0;
    int hex = length >= 2 && p[0] == '0' && (p[1] == 'x' || p[1] == 'X');
    if (hex) i = 2;
    for (; i < length; i++) {
        char c = p[i];
        if (c >= '0' && c <= '9') continue;
        if (!hex || !((c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F'))) return 0;
    }
    return 1;
}

static int aevix_dns_internal_hostname(const char *name, int size) {
    int label = 0;
    int all_numeric = 1;
    int start = 0;
    if (size > 253 && name[size - 1] != '.') return 0;
    for (int i = 0; i < size; i++) {
        unsigned char c = (unsigned char)name[i];
        if (c == '.') {
            if (label == 0 || name[i - 1] == '-') return 0;
            if (!aevix_dns_internal_numeric_component(name + start, label)) all_numeric = 0;
            start = i + 1;
            label = 0;
        } else {
            if ((!aevix_dns_internal_alnum_ascii(c) && c != '-') || (label == 0 && c == '-')) return 0;
            if (++label > 63) return 0;
        }
    }
    /* Reject ambiguous noncanonical IPv4 spellings before libc sees them. */
    if (label && !aevix_dns_internal_numeric_component(name + start, label)) all_numeric = 0;
    return !all_numeric && name[size - 1] != '-';
}

static int aevix_dns_internal_add(struct aevix_dns_answer *answer, int af, const void *raw, uint32_t scope) {
    char text[INET6_ADDRSTRLEN];
    if (!inet_ntop(af, raw, text, sizeof(text))) return AEVIX_DNS_SYSTEM;
    const int family = af == AF_INET ? 4 : 6;
    for (int i = 0; i < answer->count; i++) {
        const struct aevix_dns_peer *item = &answer->items[i];
        if (item->family == family && item->scope == scope && strcmp(item->address, text) == 0) {
            return AEVIX_DNS_OK;
        }
    }
    if (answer->count == AEVIX_DNS_CAPACITY) return AEVIX_DNS_TOO_MANY;
    struct aevix_dns_peer *out = &answer->items[answer->count++];
    out->family = family;
    out->scope = scope;
    memcpy(out->address, text, strlen(text) + 1);
    return AEVIX_DNS_OK;
}

static int aevix_dns_internal_status_for(int code) {
    if (code == EAI_NONAME) return AEVIX_DNS_NOT_FOUND;
#ifdef EAI_NODATA
    if (code == EAI_NODATA) return AEVIX_DNS_NOT_FOUND;
#endif
#ifdef EAI_ADDRFAMILY
    if (code == EAI_ADDRFAMILY) return AEVIX_DNS_NOT_FOUND;
#endif
    if (code == EAI_AGAIN) return AEVIX_DNS_TEMPORARY;
    return AEVIX_DNS_SYSTEM;
}

static void aevix_dns_internal_lookup(struct aevix_dns_internal_dns_job *job) {
    const struct addrinfo hints = { .ai_family = job->family, .ai_socktype = SOCK_STREAM };
    struct addrinfo *entries = NULL;
    int result = AEVIX_DNS_OK;
    int code = AEVIX_DNS_GETADDRINFO(job->host, NULL, &hints, &entries);
    if (code != 0) {
        job->status = aevix_dns_internal_status_for(code);
        return;
    }
    for (const struct addrinfo *p = entries; p; p = p->ai_next) {
        if (!p->ai_addr || p->ai_addr->sa_family != p->ai_family ||
            (job->family != AF_UNSPEC && job->family != p->ai_family)) continue;
        if (p->ai_family == AF_INET && p->ai_addrlen >= sizeof(struct sockaddr_in)) {
            const struct sockaddr_in *v4 = (const struct sockaddr_in *)p->ai_addr;
            result = aevix_dns_internal_add(&job->answer, AF_INET, &v4->sin_addr, 0);
        } else if (p->ai_family == AF_INET6 && p->ai_addrlen >= sizeof(struct sockaddr_in6)) {
            const struct sockaddr_in6 *v6 = (const struct sockaddr_in6 *)p->ai_addr;
            result = aevix_dns_internal_add(&job->answer, AF_INET6, &v6->sin6_addr, v6->sin6_scope_id);
        }
        if (result != AEVIX_DNS_OK) break;
    }
    if (entries) AEVIX_DNS_FREEADDRINFO(entries);
    if (result == AEVIX_DNS_OK && job->answer.count == 0) result = AEVIX_DNS_NOT_FOUND;
    job->status = result;
}

static void aevix_dns_internal_release_job(struct aevix_dns_internal_dns_job *job) {
    if (atomic_fetch_sub_explicit(&job->refs, 1, memory_order_acq_rel) == 1) {
        free(job);
    }
}

static void *aevix_dns_internal_worker(void *raw) {
    struct aevix_dns_internal_dns_job *job = raw;
    aevix_dns_internal_lookup(job);
    atomic_store_explicit(&job->done, 1, memory_order_release);
    aevix_dns_internal_release_job(job);
    atomic_fetch_sub_explicit(&aevix_dns_internal_active_workers, 1, memory_order_release);
    return NULL;
}

static int aevix_dns_internal_claim_slot(void) {
    int active = atomic_load_explicit(&aevix_dns_internal_active_workers, memory_order_relaxed);
    while (active < AEVIX_DNS_WORKERS) {
        if (atomic_compare_exchange_weak_explicit(&aevix_dns_internal_active_workers, &active, active + 1,
                memory_order_acq_rel, memory_order_relaxed)) return 1;
    }
    return 0;
}

static int64_t aevix_dns_internal_monotonic_ns(void) {
    struct timespec now;
    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0) return -1;
    return (int64_t)now.tv_sec * INT64_C(1000000000) + now.tv_nsec;
}

static int aevix_dns_internal_await(struct aevix_dns_internal_dns_job *job, int64_t deadline, struct aevix_dns_answer *answer) {
    for (;;) {
        int64_t now = aevix_dns_internal_monotonic_ns();
        if (now < 0) return AEVIX_DNS_SYSTEM;
        if (now >= deadline) return AEVIX_DNS_TIMEOUT;
        if (atomic_load_explicit(&job->done, memory_order_acquire)) {
            if (job->status == AEVIX_DNS_OK) *answer = job->answer;
            return job->status;
        }
        /* A short monotonic polling interval avoids leaked wakeup FDs across
         * concurrent spawn/exec and platform-specific condition clock APIs. */
        int64_t delay = deadline - now;
        if (delay > 1000000) delay = 1000000;
        struct timespec nap = { .tv_sec = 0, .tv_nsec = (long)delay };
        if (nanosleep(&nap, NULL) != 0 && errno != EINTR) return AEVIX_DNS_SYSTEM;
    }
}

static int aevix_dns_internal_canonical_v4(const char *text, const struct in_addr *raw) {
    char canonical[INET_ADDRSTRLEN];
    return inet_ntop(AF_INET, raw, canonical, sizeof(canonical)) && strcmp(text, canonical) == 0;
}

static int aevix_dns_resolve(const char *name, int size, int family, int timeout_ms,
                      struct aevix_dns_answer *answer) {
    if (!answer) return AEVIX_DNS_INVALID;
    memset(answer, 0, sizeof(*answer));
    if (!name || size < 1 || size > AEVIX_DNS_MAX_NAME ||
        (family != 0 && family != 4 && family != 6) ||
        timeout_ms < 0 || timeout_ms > AEVIX_DNS_MAX_TIMEOUT_MS ||
        memchr(name, 0, (size_t)size)) return AEVIX_DNS_INVALID;
    char host[AEVIX_DNS_MAX_NAME + 1];
    memcpy(host, name, (size_t)size);
    host[size] = '\0';
    struct in_addr ipv4;
    struct in6_addr ipv6;
    if (inet_pton(AF_INET, host, &ipv4) == 1) {
        if (!aevix_dns_internal_canonical_v4(host, &ipv4)) return AEVIX_DNS_INVALID;
        return family == 6 ? AEVIX_DNS_NOT_FOUND : aevix_dns_internal_add(answer, AF_INET, &ipv4, 0);
    }
    if (strchr(host, ':')) {
        for (int i = 0; i < size; i++) {
            const char c = host[i];
            if (c != ':' && c != '.' && !(c >= '0' && c <= '9') &&
                !(c >= 'a' && c <= 'f') && !(c >= 'A' && c <= 'F')) return AEVIX_DNS_INVALID;
        }
    }
    if (inet_pton(AF_INET6, host, &ipv6) == 1) {
        const char *tail = strrchr(host, ':');
        if (tail && strchr(tail + 1, '.') &&
            (inet_pton(AF_INET, tail + 1, &ipv4) != 1 || !aevix_dns_internal_canonical_v4(tail + 1, &ipv4))) {
            return AEVIX_DNS_INVALID;
        }
        return family == 4 ? AEVIX_DNS_NOT_FOUND : aevix_dns_internal_add(answer, AF_INET6, &ipv6, 0);
    }
    if (!aevix_dns_internal_hostname(host, size)) return AEVIX_DNS_INVALID;
    if (timeout_ms == 0) return AEVIX_DNS_TIMEOUT;
    int64_t start = aevix_dns_internal_monotonic_ns();
    if (start < 0) return AEVIX_DNS_SYSTEM;
    int64_t deadline = start + (int64_t)timeout_ms * INT64_C(1000000);
    if (!aevix_dns_internal_claim_slot()) return AEVIX_DNS_BUSY;
    struct aevix_dns_internal_dns_job *job = calloc(1, sizeof(*job));
    if (job) {
        atomic_init(&job->refs, 2);
        atomic_init(&job->done, 0);
        job->family = family == 4 ? AF_INET : (family == 6 ? AF_INET6 : AF_UNSPEC);
        memcpy(job->host, host, (size_t)size + 1);
        pthread_attr_t attr;
        if (pthread_attr_init(&attr) == 0) {
            pthread_t thread;
            int status = pthread_attr_setdetachstate(&attr, PTHREAD_CREATE_DETACHED);
            if (status == 0) status = pthread_create(&thread, &attr, aevix_dns_internal_worker, job);
            pthread_attr_destroy(&attr);
            if (status == 0) {
                int result = aevix_dns_internal_await(job, deadline, answer);
                aevix_dns_internal_release_job(job);
                return result;
            }
        }
        free(job);
    }
    atomic_fetch_sub_explicit(&aevix_dns_internal_active_workers, 1, memory_order_release);
    return AEVIX_DNS_SYSTEM;
}

/* Arena bridge: resolver threads never touch arena memory. Result starts with
 * status/count; each fixed slot is family, four scope bytes, length, address. */
void __aevix_dns_resolve_raw(const uint8_t *name, int32_t name_len, int32_t family,
                            int32_t timeout, uint8_t **out, int32_t *out_len) {
    struct aevix_dns_answer result;
    const int status = aevix_dns_resolve((const char *)name, name_len, family, timeout, &result);
    const int32_t count = status == AEVIX_DNS_OK ? result.count : 0;
    const int32_t length = 2 + count * 51;
    uint8_t *bytes = __aevix_alloc(length);
    memset(bytes, 0, (size_t)length);
    bytes[0] = (uint8_t)status;
    bytes[1] = (uint8_t)count;
    for (int32_t i = 0; i < count; i++) {
        const struct aevix_dns_peer *item = &result.items[i];
        uint8_t *slot = bytes + 2 + i * 51;
        const size_t size = strlen(item->address);
        slot[0] = (uint8_t)item->family;
        slot[1] = (uint8_t)(item->scope >> 24);
        slot[2] = (uint8_t)(item->scope >> 16);
        slot[3] = (uint8_t)(item->scope >> 8);
        slot[4] = (uint8_t)item->scope;
        slot[5] = (uint8_t)size;
        memcpy(slot + 6, item->address, size);
    }
    *out = bytes;
    *out_len = length;
}
#else
void __aevix_dns_resolve_raw(const uint8_t *name, int32_t name_len, int32_t family,
                            int32_t timeout, uint8_t **out, int32_t *out_len) {
    (void)name; (void)name_len; (void)family; (void)timeout;
    uint8_t *record = __aevix_alloc(2);
    record[0] = 6; record[1] = 0;
    *out = record;
    *out_len = 2;
}
#endif
