#include <assert.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

// This fixture never calls the arena-backed receive function.
uint8_t *__aevix_alloc(int32_t n) { return malloc((size_t)n); }
#include "aevix_net_tcp.inc"

static void *owner(void *opaque) {
    (void)opaque;
    for (int i = 0; i < 100; ++i) {
        int listener = __aevix_net_tcp_listen_loopback_raw(4, 0, 1);
        assert(listener > 0);
        int port = __aevix_net_tcp_local_port_raw(listener);
        assert(port > 0);
        int client = __aevix_net_tcp_connect_literal_raw(4, (const uint8_t *)"127.0.0.1", 9, port, 1000);
        assert(client > 0);
        int server = __aevix_net_tcp_accept_raw(listener, 1000);
        assert(server > 0);
        const uint8_t byte = (uint8_t)i;
        uint8_t out = 0;
        assert(__aevix_net_tcp_send_raw(client, &byte, 1, 1000) == 1);
        assert(aevix_net_read_chunk(server, &out, 1, 1000) == 1 && out == byte);
        assert(__aevix_net_tcp_close_raw(client, 2) == 0);
        assert(__aevix_net_tcp_close_raw(server, 2) == 0);
        assert(__aevix_net_tcp_close_raw(listener, 1) == 0);
        assert(__aevix_net_tcp_local_port_raw(listener) == NET_INVALID);
    }
    return NULL;
}
int main(void) {
    pthread_t workers[8];
    for (unsigned i = 0; i < 8; ++i) assert(!pthread_create(&workers[i], NULL, owner, NULL));
    for (unsigned i = 0; i < 8; ++i) assert(!pthread_join(workers[i], NULL));
    puts("PASS 800 loopback sessions with 8 independent socket owners");
}
