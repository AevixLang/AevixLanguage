#if defined(__linux__) && !defined(_GNU_SOURCE)
#define _GNU_SOURCE
#endif
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

static int instrument_poll(struct pollfd *, nfds_t, int);
static int instrument_clock(clockid_t, struct timespec *);
uint8_t *__aevix_alloc(int32_t n) { return malloc((size_t)n); }

#define poll instrument_poll
#define clock_gettime instrument_clock
#include "aevix_net_tcp.inc"
#undef clock_gettime
#undef poll

enum { REAL, INTERRUPTED, REPLACED, COMBINED, OTHER_OWNER };
static int mode, calls, ticks;
static int old_token, new_token, replacement_peer = -1;
static int captured_fds[NET_SLOTS], captured_count;
static const int fake_ms[] = {1000, 1000, 1004, 1011};

static int instrument_clock(clockid_t id, struct timespec *out) {
    if (mode != INTERRUPTED) return clock_gettime(id, out);
    assert(id == CLOCK_MONOTONIC && ticks < (int)(sizeof fake_ms / sizeof fake_ms[0]));
    int ms = fake_ms[ticks++];
    *out = (struct timespec){ms / 1000, (ms % 1000) * 1000000L};
    return 0;
}

static void *other_owner(void *unused) {
    (void)unused;
    int listener = __aevix_net_tcp_listen_loopback_raw(4, 0, 1);
    assert(listener > 0 && __aevix_net_tcp_close_raw(listener, NET_LISTENER) == 0);
    return NULL;
}

static int instrument_poll(struct pollfd *list, nfds_t n, int delay) {
    assert(n > 0 && n <= NET_SLOTS);
    captured_count = (int)n;
    for (nfds_t i = 0; i < n; ++i) {
        captured_fds[i] = list[i].fd;
        assert(fcntl(list[i].fd, F_GETFD) & FD_CLOEXEC);
    }
    assert(!pthread_mutex_trylock(&aevix_net_table_lock));
    assert(!pthread_mutex_unlock(&aevix_net_table_lock));
    ++calls;
    if (mode == INTERRUPTED) {
        assert((calls == 1 && delay == 10) || (calls == 2 && delay == 6));
        errno = EINTR;
        return -1;
    }
    if (mode == REPLACED) {
        assert(delay == 0 && n == 1);
        assert(__aevix_net_tcp_close_raw(old_token, NET_CONNECTION) == 0);
        int fds[2];
        assert(!socketpair(AF_UNIX, SOCK_STREAM, 0, fds));
        replacement_peer = fds[1];
        new_token = aevix_net_adopt(fds[0], NET_CONNECTION);
        assert(new_token != old_token && (new_token - 1) % NET_SLOTS == (old_token - 1) % NET_SLOTS);
        list[0].revents = POLLIN;
        return 1;
    }
    if (mode == COMBINED) {
        assert(delay == 0 && n == 1);
        list[0].revents = POLLIN | POLLHUP | POLLERR;
        return 1;
    }
    if (mode == OTHER_OWNER) {
        pthread_t owner;
        assert(!pthread_create(&owner, NULL, other_owner, NULL));
        assert(!pthread_join(owner, NULL));
    }
    return poll(list, n, delay);
}

static void check_pins_closed(void) {
    for (int i = 0; i < captured_count; ++i) {
        assert(fcntl(captured_fds[i], F_GETFD) == -1 && errno == EBADF);
    }
}

static void watch(uint8_t *input, int token, int kind, int interest) {
    uint32_t bits = (uint32_t)token;
    for (int i = 0; i < 4; ++i) input[i] = (uint8_t)(bits >> (i * 8));
    input[4] = (uint8_t)kind;
    input[5] = (uint8_t)interest;
}

static int local_pair(int *peer) {
    int fd[2];
    assert(!socketpair(AF_UNIX, SOCK_STREAM, 0, fd));
    assert(!aevix_net_configure(fd[0]));
    *peer = fd[1];
    int token = aevix_net_adopt(fd[0], NET_CONNECTION);
    assert(token > 0);
    return token;
}

int main(void) {
    uint8_t input[NET_WATCH_BYTES * 2], events[2] = {0xaa, 0xbb};
    int left_peer, right_peer;
    int left = local_pair(&left_peer), right = local_pair(&right_peer);
    watch(input, left, NET_CONNECTION, NET_WATCH_READ);
    watch(input + NET_WATCH_BYTES, right, NET_CONNECTION, NET_WATCH_READ);
    assert(aevix_net_wait_ready(input, sizeof input, 0, events) == 2);
    assert(events[0] == 0 && events[1] == 0 && calls == 1);
    check_pins_closed();
    assert(write(right_peer, "a", 1) == 1 && !shutdown(right_peer, SHUT_WR));
    mode = OTHER_OWNER;
    assert(aevix_net_wait_ready(input, sizeof input, 0, events) == 2);
    assert(events[0] == 0 && (events[1] & NET_READY_READ));
    check_pins_closed();
    uint8_t read_byte = 0;
    assert(aevix_net_read_chunk(right, &read_byte, 1, 0) == 1 && read_byte == 'a');
    assert(aevix_net_read_chunk(right, &read_byte, 1, 0) == 0);

    mode = COMBINED;
    assert(aevix_net_wait_ready(input, NET_WATCH_BYTES, 0, events) == 1);
    assert(events[0] == (NET_READY_READ | NET_READY_HANGUP | NET_READY_ERROR));
    mode = INTERRUPTED;
    calls = ticks = 0;
    events[0] = 0xff;
    assert(aevix_net_wait_ready(input, NET_WATCH_BYTES, 10, events) == 1);
    assert(calls == 2 && ticks == 4 && events[0] == 0);
    check_pins_closed();

    mode = REAL;
    events[0] = 0xa5;
    watch(input + NET_WATCH_BYTES, left, NET_CONNECTION, NET_WATCH_WRITE);
    assert(aevix_net_wait_ready(input, sizeof input, 0, events) == NET_INVALID && events[0] == 0xa5);
    assert(aevix_net_wait_ready(input, 0, 0, events) == NET_INVALID && events[0] == 0xa5);
    assert(aevix_net_wait_ready(input, NET_WATCH_BYTES - 1, 0, events) == NET_INVALID && events[0] == 0xa5);
    assert(aevix_net_wait_ready(input, NET_WATCH_BYTES, -1, events) == NET_INVALID && events[0] == 0xa5);
    assert(aevix_net_wait_ready(input, NET_WATCH_BYTES, 600001, events) == NET_INVALID && events[0] == 0xa5);
    watch(input, left, NET_LISTENER, NET_WATCH_READ);
    assert(aevix_net_wait_ready(input, NET_WATCH_BYTES, 0, events) == NET_INVALID && events[0] == 0xa5);
    watch(input, left, NET_CONNECTION, NET_WATCH_WRITE);
    assert(aevix_net_wait_ready(input, NET_WATCH_BYTES, 0, events) == 1 && events[0] == NET_READY_WRITE);
    uint8_t *blob = NULL;
    int32_t len = -1;
    __aevix_net_tcp_wait_ready_raw(input, NET_WATCH_BYTES, 0, &blob, &len);
    assert(len == 2 && blob[0] == 0 && blob[1] == NET_READY_WRITE);
    free(blob);

    watch(input, left, NET_CONNECTION, NET_WATCH_READ);
    old_token = left;
    events[0] = 0xa5;
    mode = REPLACED;
    assert(aevix_net_wait_ready(input, NET_WATCH_BYTES, 0, events) == NET_INVALID && events[0] == 0xa5);
    check_pins_closed();
    mode = REAL;
    watch(input, right, NET_CONNECTION, NET_WATCH_READ);
    watch(input + NET_WATCH_BYTES, old_token, NET_CONNECTION, NET_WATCH_READ);
    assert(aevix_net_wait_ready(input, sizeof input, 0, events) == NET_INVALID && events[0] == 0xa5);
    assert(__aevix_net_tcp_close_raw(new_token, NET_CONNECTION) == 0);
    assert(__aevix_net_tcp_close_raw(right, NET_CONNECTION) == 0);
    close(left_peer);
    close(right_peer);
    close(replacement_peer);

    int listener = __aevix_net_tcp_listen_loopback_raw(4, 0, 4);
    int port = __aevix_net_tcp_local_port_raw(listener);
    assert(port > 0);
    watch(input, listener, NET_LISTENER, NET_WATCH_WRITE);
    assert(aevix_net_wait_ready(input, NET_WATCH_BYTES, 0, events) == NET_INVALID);
    watch(input, listener, NET_LISTENER, NET_WATCH_READ);
    assert(aevix_net_wait_ready(input, NET_WATCH_BYTES, 0, events) == 1 && events[0] == 0);
    int client = __aevix_net_tcp_connect_literal_raw(4, (const uint8_t *)"127.0.0.1", 9, port, 1000);
    assert(client > 0);
    assert(aevix_net_wait_ready(input, NET_WATCH_BYTES, 0, events) == 1 && events[0] == NET_READY_READ);
    int server = __aevix_net_tcp_accept_raw(listener, 0);
    assert(server > 0);
    assert(__aevix_net_tcp_close_raw(client, NET_CONNECTION) == 0);
    assert(__aevix_net_tcp_close_raw(server, NET_CONNECTION) == 0);
    assert(__aevix_net_tcp_close_raw(listener, NET_LISTENER) == 0);
    puts("PASS bounded readiness: ordered zero-poll, readable EOF, EINTR deadline, guarded reuse and independent owner");
    return 0;
}
