#ifndef AEVIX_DNS_H
#define AEVIX_DNS_H
#include <stdint.h>

enum {
    AEVIX_DNS_OK = 0, AEVIX_DNS_INVALID = 1, AEVIX_DNS_TIMEOUT = 2,
    AEVIX_DNS_BUSY = 3, AEVIX_DNS_NOT_FOUND = 4, AEVIX_DNS_TEMPORARY = 5,
    AEVIX_DNS_SYSTEM = 6, AEVIX_DNS_TOO_MANY = 7,
    AEVIX_DNS_MAX_NAME = 254, AEVIX_DNS_CAPACITY = 16,
    AEVIX_DNS_WORKERS = 4, AEVIX_DNS_MAX_TIMEOUT_MS = 60000
};

struct aevix_dns_peer {
    int family;                 /* 4 or 6 */
    uint32_t scope;             /* IPv6 interface scope; zero for IPv4 */
    char address[46];           /* NUL-terminated numeric address */
};
struct aevix_dns_answer {
    int count;
    struct aevix_dns_peer items[AEVIX_DNS_CAPACITY];
};

/* family=0 (either), 4, or 6. Returns status, with empty answer on all failures.
 * 0ms permits numeric input only. Name resolution uses system NSS, not raw DNS. */
static int aevix_dns_resolve(const char *name, int size, int family, int timeout_ms,
                      struct aevix_dns_answer *answer);

#endif
