#if defined(__linux__) && !defined(_GNU_SOURCE)
#define _GNU_SOURCE 1
#endif
#if defined(__APPLE__) && !defined(_DARWIN_C_SOURCE)
#define _DARWIN_C_SOURCE 1
#endif
#include "aevix_child.h"

#include <errno.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#if defined(__APPLE__) || defined(__linux__)
#include <fcntl.h>
#include <pthread.h>
#include <spawn.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#endif

#if defined(__APPLE__) && defined(POSIX_SPAWN_CLOEXEC_DEFAULT)
#define AEVIX_MANAGED_CHILD 1
#elif defined(__linux__) && defined(__GLIBC_PREREQ)
#if __GLIBC_PREREQ(2, 34)
#define AEVIX_MANAGED_CHILD 1
#endif
#endif

#ifdef AEVIX_MANAGED_CHILD
struct child_slot {
    int32_t token;
    pid_t pid;
    int status;
    int32_t detail;
};

static pthread_mutex_t child_lock = PTHREAD_MUTEX_INITIALIZER;
static struct child_slot children[AEVIX_CHILD_SLOTS];
static int64_t next_token = 1;

static int64_t child_now_ns(void) {
    struct timespec now;
    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0 || now.tv_sec < 0 ||
        (uint64_t)now.tv_sec > ((uint64_t)INT64_MAX - UINT64_C(61000000000)) / UINT64_C(1000000000))
        return -1;
    return (int64_t)now.tv_sec * INT64_C(1000000000) + now.tv_nsec;
}

/* Requires child_lock. Never waits for a live process, never sends a signal.
 * ECHILD can mean an external waiter or SIGCHLD with no waitable children. */
static int child_refresh(struct child_slot *slot, int32_t *detail) {
    if (slot->status != AEVIX_CHILD_RUNNING || slot->pid == 0) {
        *detail = slot->detail;
        return slot->status;
    }
    int native = 0;
    pid_t done = waitpid(slot->pid, &native, WNOHANG);
    if (done == 0 || (done < 0 && errno == EINTR)) return AEVIX_CHILD_RUNNING;
    if (done < 0) {
        *detail = errno;
        if (errno != ECHILD) return AEVIX_CHILD_IO;
        slot->status = AEVIX_CHILD_LOST;
        slot->detail = *detail;
    } else if (WIFEXITED(native)) {
        slot->status = AEVIX_CHILD_EXITED;
        slot->detail = WEXITSTATUS(native);
    } else if (WIFSIGNALED(native)) {
        slot->status = AEVIX_CHILD_SIGNALED;
        slot->detail = WTERMSIG(native);
    } else {
        return AEVIX_CHILD_RUNNING;
    }
    slot->pid = 0;
    *detail = slot->detail;
    return slot->status;
}

static struct child_slot *child_find(int32_t token) {
    for (size_t i = 0; i < AEVIX_CHILD_SLOTS; i++) {
        if (token > 0 && children[i].token == token) return &children[i];
    }
    return NULL;
}

static struct child_slot *child_reserve(void) {
    struct child_slot *spare = NULL;
    if (next_token > INT32_MAX) return NULL; /* fail closed; never reuse an old token */
    for (size_t i = 0; i < AEVIX_CHILD_SLOTS; i++) {
        struct child_slot *p = &children[i];
        if (p->token == 0) {
            if (!spare) spare = p;
        } else {
            int32_t ignored = 0;
            (void)child_refresh(p, &ignored); /* best-effort reap without discarding owner status */
        }
    }
    if (!spare) return NULL;
    *spare = (struct child_slot){ .token = (int32_t)next_token++, .status = AEVIX_CHILD_RUNNING };
    return spare;
}

static int child_start(const char *path, char **args, pid_t *pid) {
    posix_spawnattr_t attrs;
    posix_spawn_file_actions_t actions;
    int rc = posix_spawnattr_init(&attrs);
    if (rc) return rc;
    rc = posix_spawn_file_actions_init(&actions);
    if (rc) {
        posix_spawnattr_destroy(&attrs);
        return rc;
    }
    short options = 0;
#if defined(__APPLE__)
    options |= POSIX_SPAWN_CLOEXEC_DEFAULT;
#endif
    rc = posix_spawnattr_setflags(&attrs, options);
    if (!rc) rc = posix_spawn_file_actions_addopen(&actions, STDIN_FILENO, "/dev/null", O_RDONLY, 0);
    if (!rc) rc = posix_spawn_file_actions_addopen(&actions, STDOUT_FILENO, "/dev/null", O_WRONLY, 0);
    if (!rc) rc = posix_spawn_file_actions_addopen(&actions, STDERR_FILENO, "/dev/null", O_WRONLY, 0);
#if defined(__linux__)
    if (!rc) rc = posix_spawn_file_actions_addclosefrom_np(&actions, 3);
#endif
    extern char **environ;
    if (!rc) rc = posix_spawn(pid, path, &actions, &attrs, args, environ);
    posix_spawn_file_actions_destroy(&actions);
    posix_spawnattr_destroy(&attrs);
    return rc;
}
#endif

int aevix_child_spawn(const uint8_t *executable, int32_t executable_size,
                      const struct aevix_child_arg *args, int32_t argc,
                      int32_t *token, int32_t *detail) {
    if (!token || !detail || token == detail) return AEVIX_CHILD_INVALID;
    *token = *detail = 0;
#ifndef AEVIX_MANAGED_CHILD
    (void)executable; (void)executable_size; (void)args; (void)argc;
    return AEVIX_CHILD_UNSUPPORTED;
#else
    if (!executable || executable_size <= 0 || executable_size > 65536 ||
        !memchr(executable, '/', (size_t)executable_size) || memchr(executable, 0, (size_t)executable_size) ||
        argc < 0 || argc > 64 || (argc > 0 && !args)) return AEVIX_CHILD_INVALID;
    size_t size = (size_t)executable_size + 1;
    for (int32_t i = 0; i < argc; i++) {
        if (args[i].size < 0 || args[i].size > 65536 ||
            (args[i].size && (!args[i].data || memchr(args[i].data, 0, (size_t)args[i].size))))
            return AEVIX_CHILD_INVALID;
        size += (size_t)args[i].size + 1;
        if (size > 262144) return AEVIX_CHILD_INVALID;
    }
    char *flat = malloc(size);
    if (!flat) { *detail = ENOMEM; return AEVIX_CHILD_IO; }
    memcpy(flat, executable, (size_t)executable_size);
    flat[executable_size] = '\0';
    char *argv[66] = { flat };
    size_t offset = (size_t)executable_size + 1;
    for (int32_t i = 0; i < argc; i++) {
        argv[i + 1] = flat + offset;
        if (args[i].size) memcpy(flat + offset, args[i].data, (size_t)args[i].size);
        offset += (size_t)args[i].size;
        flat[offset++] = '\0';
    }
    struct stat target;
    if (stat(flat, &target) != 0) {
        *detail = errno;
        free(flat);
        return AEVIX_CHILD_SPAWN_FAILED;
    }
    if (!S_ISREG(target.st_mode)) {
        *detail = EACCES;
        free(flat);
        return AEVIX_CHILD_SPAWN_FAILED;
    }
    pthread_mutex_lock(&child_lock);
    struct child_slot *slot = child_reserve();
    pthread_mutex_unlock(&child_lock);
    if (!slot) { free(flat); return AEVIX_CHILD_FULL; }

    pid_t pid = 0;
    int rc = child_start(flat, argv, &pid);
    free(flat);
    pthread_mutex_lock(&child_lock);
    if (rc) {
        *slot = (struct child_slot){0};
    } else {
        slot->pid = pid;
        *token = slot->token;
    }
    pthread_mutex_unlock(&child_lock);
    if (rc) { *detail = rc; return AEVIX_CHILD_SPAWN_FAILED; }
    return AEVIX_CHILD_OK;
#endif
}

int aevix_child_wait(int32_t token, int32_t timeout_ms, int32_t *detail) {
    if (!detail) return AEVIX_CHILD_INVALID;
    *detail = 0;
    if (timeout_ms < 0 || timeout_ms > AEVIX_CHILD_MAX_TIMEOUT) return AEVIX_CHILD_INVALID;
#ifndef AEVIX_MANAGED_CHILD
    (void)token;
    return AEVIX_CHILD_UNSUPPORTED;
#else
    int64_t deadline = 0;
    if (timeout_ms) {
        const int64_t start = child_now_ns();
        if (start < 0) { *detail = errno; return AEVIX_CHILD_IO; }
        deadline = start + (int64_t)timeout_ms * INT64_C(1000000);
    }
    for (;;) {
        pthread_mutex_lock(&child_lock);
        struct child_slot *slot = child_find(token);
        int status = (slot && slot->pid == 0 && slot->status == AEVIX_CHILD_RUNNING) ? AEVIX_CHILD_STALE :
            (slot ? child_refresh(slot, detail) : AEVIX_CHILD_STALE);
        pthread_mutex_unlock(&child_lock);
        if (status != AEVIX_CHILD_RUNNING) return status;
        if (!timeout_ms) return AEVIX_CHILD_TIMED_OUT;
        int64_t now = child_now_ns();
        if (now < 0) { *detail = errno; return AEVIX_CHILD_IO; }
        if (now >= deadline) return AEVIX_CHILD_TIMED_OUT;
        int64_t delay = deadline - now;
        if (delay > 10000000) delay = 10000000;
        const struct timespec nap = { .tv_sec = 0, .tv_nsec = (long)delay };
        if (nanosleep(&nap, NULL) != 0 && errno != EINTR) {
            *detail = errno;
            return AEVIX_CHILD_IO;
        }
        now = child_now_ns();
        if (now < 0) { *detail = errno; return AEVIX_CHILD_IO; }
        if (now >= deadline) return AEVIX_CHILD_TIMED_OUT;
    }
#endif
}

int aevix_child_release(int32_t token, int32_t *detail) {
    if (!detail) return AEVIX_CHILD_INVALID;
    *detail = 0;
#ifndef AEVIX_MANAGED_CHILD
    (void)token;
    return AEVIX_CHILD_UNSUPPORTED;
#else
    pthread_mutex_lock(&child_lock);
    struct child_slot *slot = child_find(token);
    int status = (slot && slot->pid == 0 && slot->status == AEVIX_CHILD_RUNNING) ? AEVIX_CHILD_STALE :
        (slot ? child_refresh(slot, detail) : AEVIX_CHILD_STALE);
    if (status == AEVIX_CHILD_EXITED || status == AEVIX_CHILD_SIGNALED || status == AEVIX_CHILD_LOST) {
        *slot = (struct child_slot){0};
        status = AEVIX_CHILD_OK;
        *detail = 0;
    }
    pthread_mutex_unlock(&child_lock);
    return status;
#endif
}
