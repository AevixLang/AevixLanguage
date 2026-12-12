/* Synchronous child execution. No shell, no PATH fallback, no borrowed
 * descriptors besides the two capture pipes inside the child. */
struct aevix_process_arg {
    const uint8_t* data;
    int32_t size;
};
enum aevix_process_status {
    AEVIX_PROCESS_EXITED = 0, AEVIX_PROCESS_SIGNALED, AEVIX_PROCESS_TIMEOUT,
    AEVIX_PROCESS_LIMIT, AEVIX_PROCESS_INVALID, AEVIX_PROCESS_SPAWN,
    AEVIX_PROCESS_IO, AEVIX_PROCESS_UNSUPPORTED
};

#if defined(__APPLE__) || defined(__linux__)
#include <spawn.h>
#include <sys/stat.h>
#include <sys/wait.h>
#endif

#if defined(__APPLE__) && defined(POSIX_SPAWN_CLOEXEC_DEFAULT)
#define AEVIX_SAFE_PROCESS_SPAWN 1
#elif defined(__linux__) && defined(__GLIBC_PREREQ)
#if __GLIBC_PREREQ(2, 34)
#define AEVIX_SAFE_PROCESS_SPAWN 1
#endif
#endif

#if defined(AEVIX_SAFE_PROCESS_SPAWN)
static int64_t aevix_process_clock_ms(void) {
    struct timespec value = {0};
    if (clock_gettime(CLOCK_MONOTONIC, &value) != 0 ||
        value.tv_sec < 0 || (uint64_t)value.tv_sec > ((uint64_t)INT64_MAX - 100000) / 1000)
        return -1;
    return (int64_t)value.tv_sec * 1000 + value.tv_nsec / 1000000;
}

/* Return two explicitly close-on-exec descriptors above stdin/out/err.
 * Both temporary descriptor numbers returned by pipe() are released. */
static int aevix_process_pipe(int ends[2]) {
    int raw[2];
#if defined(__linux__)
    if (pipe2(raw, O_CLOEXEC) != 0) return 0;
#else
    if (pipe(raw) != 0) return 0;
#endif
    ends[0] = fcntl(raw[0], F_DUPFD_CLOEXEC, 3);
    ends[1] = fcntl(raw[1], F_DUPFD_CLOEXEC, 3);
    close(raw[0]);
    close(raw[1]);
    return ends[0] >= 0 && ends[1] >= 0 &&
           fcntl(ends[0], F_SETFL, O_NONBLOCK) == 0;
}

static int aevix_process_poll(int fd[2], pid_t pid, int64_t deadline,
                             uint8_t* captured[2], int32_t sizes[2], int32_t limit,
                             int* native_status, int* reaped) {
    while (fd[0] >= 0 || fd[1] >= 0) {
        const int64_t now = aevix_process_clock_ms();
        if (now < 0) return AEVIX_PROCESS_IO;
        if (now >= deadline) return AEVIX_PROCESS_TIMEOUT;
        struct pollfd read_ends[2] = {{.fd = fd[0], .events = POLLIN},
                                       {.fd = fd[1], .events = POLLIN}};
        const int ready = poll(read_ends, 2, (int)(deadline - now));
        if (ready == 0) return AEVIX_PROCESS_TIMEOUT;
        if (ready < 0) {
            if (errno == EINTR) continue;
            return AEVIX_PROCESS_IO;
        }
        for (int i = 0; i < 2; ++i) {
            if (!read_ends[i].revents) continue;
            if (read_ends[i].revents & (POLLERR | POLLNVAL)) return AEVIX_PROCESS_IO;
            uint8_t bytes[4096];
            const ssize_t len = read(fd[i], bytes, sizeof(bytes));
            if (len < 0) {
                if (errno == EINTR || errno == EAGAIN) continue;
                return AEVIX_PROCESS_IO;
            }
            if (len == 0) {
                close(fd[i]);
                fd[i] = -1;
                continue;
            }
            const int32_t left = limit - sizes[i];
            const int32_t keep = len <= left ? (int32_t)len : left;
            if (keep > 0) memcpy(captured[i] + sizes[i], bytes, (size_t)keep);
            sizes[i] += keep;
            if (len > left) return AEVIX_PROCESS_LIMIT;
        }
    }

    /* Don't reap before both pipes close: a descendant can still hold
     * them open, so a timeout must target the original group while its
     * child's PID is still reserved. */
    for (;;) {
        const pid_t done = waitpid(pid, native_status, WNOHANG);
        if (done == pid) { *reaped = 1; break; }
        if (done < 0 && errno != EINTR) {
            if (errno == ECHILD) *reaped = 1;
            return AEVIX_PROCESS_IO;
        }
        const int64_t now = aevix_process_clock_ms();
        if (now < 0) return AEVIX_PROCESS_IO;
        if (now >= deadline) return AEVIX_PROCESS_TIMEOUT;
        const int pause_ms = deadline - now < 10 ? (int)(deadline - now) : 10;
        (void)poll(NULL, 0, pause_ms);
    }
    if (WIFEXITED(*native_status)) return AEVIX_PROCESS_EXITED;
    if (WIFSIGNALED(*native_status)) return AEVIX_PROCESS_SIGNALED;
    return AEVIX_PROCESS_IO;
}
#endif

int32_t __aevix_process_capture(const uint8_t* executable, int32_t executable_size,
                               const struct aevix_process_arg* source_args, int32_t count,
                               int32_t timeout_ms, int32_t limit, int32_t* detail,
                               uint8_t** out_data, int32_t* out_size,
                               uint8_t** err_data, int32_t* err_size) {
    *detail = 0;
    *out_data = NULL;
    *err_data = NULL;
    *out_size = *err_size = 0;
#if !defined(AEVIX_SAFE_PROCESS_SPAWN)
    (void)executable; (void)executable_size; (void)source_args; (void)count;
    (void)timeout_ms; (void)limit;
    return AEVIX_PROCESS_UNSUPPORTED;
#else
    if (!executable || executable_size <= 0 || executable_size > 65536 ||
        !memchr(executable, '/', (size_t)executable_size) ||
        memchr(executable, 0, (size_t)executable_size) ||
        count < 0 || count > 64 || (count != 0 && !source_args) ||
        timeout_ms <= 0 || timeout_ms > 60000 || limit < 0 || limit > 1048576)
        return AEVIX_PROCESS_INVALID;
    size_t bytes = (size_t)executable_size + 1;
    for (int32_t i = 0; i < count; ++i) {
        const struct aevix_process_arg* arg = &source_args[i];
        if (arg->size < 0 || arg->size > 65536 ||
            (arg->size > 0 && (!arg->data || memchr(arg->data, 0, (size_t)arg->size))))
            return AEVIX_PROCESS_INVALID;
        bytes += (size_t)arg->size + 1;
        if (bytes > 262144) return AEVIX_PROCESS_INVALID;
    }

    int32_t result = AEVIX_PROCESS_IO;
    int pipe_ends[2][2] = {{-1, -1}, {-1, -1}};
    uint8_t* captured[2] = {NULL, NULL};
    int32_t sizes[2] = {0, 0};
    char* flat = malloc(bytes);
    if (!flat) return AEVIX_PROCESS_IO;
    char* argv[66];
    argv[0] = flat;
    memcpy(flat, executable, (size_t)executable_size);
    flat[executable_size] = '\0';
    size_t cursor = (size_t)executable_size + 1;
    for (int32_t i = 0; i < count; ++i) {
        const struct aevix_process_arg* arg = &source_args[i];
        argv[i + 1] = flat + cursor;
        if (arg->size) memcpy(flat + cursor, arg->data, (size_t)arg->size);
        cursor += (size_t)arg->size;
        flat[cursor++] = '\0';
    }
    argv[count + 1] = NULL;

    // Some POSIX launch implementations report an exec failure as an
    // ordinary exit 127. Diagnose an invalid path before spawning, without
    // conflating a real child's exit 127 with a launch error.
    struct stat target;
    if (stat(flat, &target) != 0) {
        *detail = errno;
        result = AEVIX_PROCESS_SPAWN;
        goto done;
    }
    if (!S_ISREG(target.st_mode)) {
        *detail = EACCES;
        result = AEVIX_PROCESS_SPAWN;
        goto done;
    }
    if (limit > 0) {
        captured[0] = malloc((size_t)limit);
        captured[1] = malloc((size_t)limit);
        if (!captured[0] || !captured[1]) goto done;
    }
    if (!aevix_process_pipe(pipe_ends[0]) || !aevix_process_pipe(pipe_ends[1])) goto done;
    posix_spawnattr_t attrs;
    posix_spawn_file_actions_t actions;
    if (posix_spawnattr_init(&attrs) != 0) goto done;
    if (posix_spawn_file_actions_init(&actions) != 0) {
        posix_spawnattr_destroy(&attrs);
        goto done;
    }
    short flags = POSIX_SPAWN_SETPGROUP;
#if defined(__APPLE__)
    flags |= POSIX_SPAWN_CLOEXEC_DEFAULT;
#endif
    const int64_t start = aevix_process_clock_ms();
    if (start < 0 || posix_spawnattr_setpgroup(&attrs, 0) != 0 ||
        posix_spawnattr_setflags(&attrs, flags) != 0 ||
        posix_spawn_file_actions_addopen(&actions, STDIN_FILENO, "/dev/null", O_RDONLY, 0) != 0 ||
        posix_spawn_file_actions_adddup2(&actions, pipe_ends[0][1], STDOUT_FILENO) != 0 ||
        posix_spawn_file_actions_adddup2(&actions, pipe_ends[1][1], STDERR_FILENO) != 0
#if defined(__linux__)
        || posix_spawn_file_actions_addclosefrom_np(&actions, 3) != 0
#endif
    ) {
        posix_spawn_file_actions_destroy(&actions);
        posix_spawnattr_destroy(&attrs);
        goto done;
    }
    extern char** environ;
    pid_t pid = 0;
    const int spawn_error = posix_spawn(&pid, flat, &actions, &attrs, argv, environ);
    posix_spawn_file_actions_destroy(&actions);
    posix_spawnattr_destroy(&attrs);
    if (spawn_error) {
        *detail = spawn_error;
        result = AEVIX_PROCESS_SPAWN;
        goto done;
    }
    close(pipe_ends[0][1]); pipe_ends[0][1] = -1;
    close(pipe_ends[1][1]); pipe_ends[1][1] = -1;
    int fd[2] = {pipe_ends[0][0], pipe_ends[1][0]};
    pipe_ends[0][0] = pipe_ends[1][0] = -1;
    int status = 0, reaped = 0;
    result = aevix_process_poll(fd, pid, start + timeout_ms, captured, sizes, limit, &status, &reaped);
    for (int i = 0; i < 2; ++i) if (fd[i] >= 0) close(fd[i]);
    if (!reaped) {
        (void)kill(-pid, SIGKILL);
        (void)kill(pid, SIGKILL);
        while (waitpid(pid, &status, 0) < 0 && errno == EINTR) {}
    }
    if (result == AEVIX_PROCESS_EXITED) *detail = WEXITSTATUS(status);
    if (result == AEVIX_PROCESS_SIGNALED) *detail = WTERMSIG(status);

done:
    for (int i = 0; i < 2; ++i)
        for (int j = 0; j < 2; ++j)
            if (pipe_ends[i][j] >= 0) close(pipe_ends[i][j]);
    uint8_t** outputs[] = {out_data, err_data};
    int32_t* lengths[] = {out_size, err_size};
    for (int i = 0; i < 2; ++i) {
        if (sizes[i] > 0) {
            *outputs[i] = __aevix_alloc(sizes[i]);
            memcpy(*outputs[i], captured[i], (size_t)sizes[i]);
            *lengths[i] = sizes[i];
        }
        free(captured[i]);
    }
    free(flat);
    return result;
#endif
}

/* Private wire format for std:process: status, detail, stdout length and
 * stderr length (four LE i32 words), then the two exact byte strings. */
void __aevix_process_capture_blob(const uint8_t* executable, int32_t executable_size,
                                  const struct aevix_process_arg* source_args, int32_t count,
                                  int32_t timeout_ms, int32_t limit,
                                  uint8_t** output, int32_t* length) {
    uint8_t *out, *err;
    int32_t out_size, err_size, detail;
    const int32_t status = __aevix_process_capture(executable, executable_size, source_args,
        count, timeout_ms, limit, &detail, &out, &out_size, &err, &err_size);
    const uint32_t header[4] = {(uint32_t)status, (uint32_t)detail, (uint32_t)out_size, (uint32_t)err_size};
    *length = 16 + out_size + err_size;
    *output = __aevix_alloc(*length);
    for (unsigned field = 0; field < 4; ++field)
        for (unsigned byte = 0; byte < 4; ++byte)
            (*output)[field * 4 + byte] = (uint8_t)(header[field] >> (byte * 8));
    if (out_size) memcpy(*output + 16, out, (size_t)out_size);
    if (err_size) memcpy(*output + 16 + out_size, err, (size_t)err_size);
}
