#include "aevix_child.inc"
#include <assert.h>
#include <signal.h>
#include <stdio.h>

struct aevix_process_arg { const uint8_t *data; int32_t size; };

static void *__aevix_alloc(int32_t size) {
    void *result = malloc((size_t)size);
    assert(result);
    return result;
}
#include "aevix_child_adapter.inc"

#ifndef AEVIX_MANAGED_CHILD
#error "Run on one of the intended release platforms (macOS, glibc >= 2.34 Linux)"
#endif

static const char unusual[] = "spaces $(not-a-shell) ; | \" ' * ?";
static const char *self;

static void sleep_ms(int ms) {
    struct timespec nap = { ms / 1000, (ms % 1000) * 1000000L };
    while (nanosleep(&nap, &nap) != 0 && errno == EINTR) {}
}

static int spawn_test(const char *mode, const char *extra, int32_t *token) {
    const struct aevix_child_arg args[] = {
        { (const uint8_t *)mode, (int32_t)strlen(mode) },
        { (const uint8_t *)extra, (int32_t)strlen(extra) },
    };
    int32_t detail = 0;
    return aevix_child_spawn((const uint8_t *)self, (int32_t)strlen(self), args, 2, token, &detail);
}

static uint32_t word(const uint8_t *bytes) {
    return (uint32_t)bytes[0] | ((uint32_t)bytes[1] << 8) | ((uint32_t)bytes[2] << 16) | ((uint32_t)bytes[3] << 24);
}

int main(int argc, char **argv) {
    if (argc == 3) {
        if (strcmp(argv[1], "exit") == 0) return atoi(argv[2]);
        if (strcmp(argv[1], "wait") == 0) { sleep_ms(atoi(argv[2])); return 31; }
        if (strcmp(argv[1], "signal") == 0) { raise(SIGTERM); return 99; }
        if (strcmp(argv[1], "literal") == 0) return strcmp(argv[2], unusual) == 0 ? 37 : 99;
        if (strcmp(argv[1], "descriptors") == 0) {
            struct stat fd;
            char byte = 0;
            if (read(STDIN_FILENO, &byte, 1) != 0) return 91;
            if (fstat(STDOUT_FILENO, &fd) != 0 || !S_ISCHR(fd.st_mode)) return 92;
            if (fstat(STDERR_FILENO, &fd) != 0 || !S_ISCHR(fd.st_mode)) return 93;
            if (fcntl(atoi(argv[2]), F_GETFD) != -1 || errno != EBADF) return 94;
            return 38;
        }
        return 99;
    }
    assert(argc == 1);
    self = argv[0];
    int32_t token = 0, detail = 0;
    assert(aevix_child_spawn((const uint8_t *)"sh", 2, NULL, 0, &token, &detail) == AEVIX_CHILD_INVALID);
    assert(aevix_child_spawn((const uint8_t *)"/bad\0path", 9, NULL, 0, &token, &detail) == AEVIX_CHILD_INVALID);
    assert(aevix_child_spawn((const uint8_t *)"/no/aevix-fixture/file", 22, NULL, 0, &token, &detail) == AEVIX_CHILD_SPAWN_FAILED);
    assert(detail == ENOENT && token == 0);
    assert(aevix_child_wait(1, -1, &detail) == AEVIX_CHILD_INVALID);
    assert(aevix_child_wait(-1, 0, &detail) == AEVIX_CHILD_STALE);
    assert(aevix_child_release(0, &detail) == AEVIX_CHILD_STALE);

    assert(spawn_test("literal", unusual, &token) == AEVIX_CHILD_OK);
    assert(aevix_child_wait(token, 5000, &detail) == AEVIX_CHILD_EXITED && detail == 37);
    assert(aevix_child_wait(token, 0, &detail) == AEVIX_CHILD_EXITED && detail == 37);
    assert(aevix_child_release(token, &detail) == AEVIX_CHILD_OK);
    assert(aevix_child_release(token, &detail) == AEVIX_CHILD_STALE);

    assert(spawn_test("exit", "127", &token) == AEVIX_CHILD_OK);
    assert(aevix_child_wait(token, 5000, &detail) == AEVIX_CHILD_EXITED && detail == 127);
    assert(aevix_child_release(token, &detail) == AEVIX_CHILD_OK);
    assert(spawn_test("signal", "", &token) == AEVIX_CHILD_OK);
    assert(aevix_child_wait(token, 5000, &detail) == AEVIX_CHILD_SIGNALED && detail == SIGTERM);
    assert(aevix_child_release(token, &detail) == AEVIX_CHILD_OK);

    assert(spawn_test("wait", "500", &token) == AEVIX_CHILD_OK);
    assert(aevix_child_wait(token, 0, &detail) == AEVIX_CHILD_TIMED_OUT);
    int64_t start = child_now_ns();
    assert(aevix_child_wait(token, 20, &detail) == AEVIX_CHILD_TIMED_OUT);
    assert(child_now_ns() - start >= INT64_C(20000000) && child_now_ns() - start < INT64_C(2000000000));
    assert(aevix_child_release(token, &detail) == AEVIX_CHILD_RUNNING);
    assert(aevix_child_wait(token, 5000, &detail) == AEVIX_CHILD_EXITED && detail == 31);
    assert(aevix_child_release(token, &detail) == AEVIX_CHILD_OK);

    int source_fd = open("/dev/null", O_RDONLY);
    assert(source_fd >= 0);
    int fd = fcntl(source_fd, F_DUPFD, 100);
    assert(fd >= 100 && (fcntl(fd, F_GETFD) & FD_CLOEXEC) == 0);
    char number[32];
    snprintf(number, sizeof(number), "%d", fd);
    assert(spawn_test("descriptors", number, &token) == AEVIX_CHILD_OK);
    assert(aevix_child_wait(token, 5000, &detail) == AEVIX_CHILD_EXITED && detail == 38);
    assert(aevix_child_release(token, &detail) == AEVIX_CHILD_OK);
    close(fd);
    close(source_fd);

    /* A foreign wait can consume our direct child; this must become Lost,
     * never a signal sent to a reusable PID. Fixture-only internal access. */
    assert(spawn_test("exit", "0", &token) == AEVIX_CHILD_OK);
    const pid_t own_pid = child_find(token)->pid;
    assert(own_pid > 0 && waitpid(own_pid, NULL, 0) == own_pid);
    assert(aevix_child_wait(token, 0, &detail) == AEVIX_CHILD_LOST && detail == ECHILD);
    assert(aevix_child_release(token, &detail) == AEVIX_CHILD_OK);

    int32_t tokens[AEVIX_CHILD_SLOTS];
    for (size_t i = 0; i < AEVIX_CHILD_SLOTS; i++) assert(spawn_test("exit", "0", &tokens[i]) == AEVIX_CHILD_OK);
    assert(spawn_test("exit", "0", &token) == AEVIX_CHILD_FULL);
    for (size_t i = 0; i < AEVIX_CHILD_SLOTS; i++) {
        assert(aevix_child_wait(tokens[i], 5000, &detail) == AEVIX_CHILD_EXITED && detail == 0);
        assert(aevix_child_release(tokens[i], &detail) == AEVIX_CHILD_OK);
    }

    const struct aevix_process_arg wire_args[] = {
        { (const uint8_t *)"exit", 4 }, { (const uint8_t *)"42", 2 }
    };
    uint8_t *blob = NULL;
    int32_t size = 0;
    __aevix_process_spawn_blob((const uint8_t *)self, (int32_t)strlen(self), wire_args, 2, &blob, &size);
    assert(size == 12 && word(blob) == AEVIX_CHILD_OK && word(blob + 4) > 0 && word(blob + 8) == 0);
    token = (int32_t)word(blob + 4);
    free(blob);
    __aevix_process_wait_blob(token, 5000, &blob, &size);
    assert(size == 12 && word(blob) == AEVIX_CHILD_EXITED && word(blob + 8) == 42);
    free(blob);
    __aevix_process_release_blob(token, &blob, &size);
    assert(size == 12 && word(blob) == AEVIX_CHILD_OK);
    free(blob);
    puts("managed child fixture OK");
    return 0;
}
