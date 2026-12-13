#ifndef AEVIX_NET_UDP_H
#define AEVIX_NET_UDP_H

#include <stdint.h>

#ifndef AEVIX_UDP_API
#define AEVIX_UDP_API
#endif

enum {
    AEVIX_UDP_INVALID = -1,
    AEVIX_UDP_TIMEOUT = -2,
    AEVIX_UDP_IO = -3,
    AEVIX_UDP_CAPACITY = -4,
    AEVIX_UDP_UNSUPPORTED = -5,
    AEVIX_UDP_TRUNCATED = -6,
    AEVIX_UDP_STALE = -7,
    AEVIX_UDP_MESSAGE_TOO_LARGE = -8,
    AEVIX_UDP_LIMIT = 65507,
    AEVIX_UDP_SLOT_COUNT = 64
};

struct aevix_udp_peer {
    int family;                 /* 4 or 6 */
    int port;                   /* host order */
    uint32_t scope;             /* zero for IPv4 */
    char address[46];           /* NUL-terminated numeric address */
};

AEVIX_UDP_API int aevix_udp_bind(int family, const char *address, int address_len, uint32_t scope, int port);
AEVIX_UDP_API int aevix_udp_local(int token, struct aevix_udp_peer *out);
AEVIX_UDP_API int aevix_udp_close(int token);
AEVIX_UDP_API int aevix_udp_send(int token, int family, const char *address, int address_len, uint32_t scope,
                   int port, const void *bytes, int len, int timeout_ms);
AEVIX_UDP_API int aevix_udp_receive(int token, void *bytes, int capacity, int timeout_ms,
                      struct aevix_udp_peer *peer);

#endif
