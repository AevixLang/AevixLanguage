#if defined(__APPLE__) || defined(__linux__)
/* POSIX draft: a new private restore tree, never overwriting a destination. */
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/random.h>
#include <unistd.h>
#if defined(__linux__)
#include <linux/fs.h>
#include <sys/syscall.h>
#endif

enum stage_status { STAGE_OK, STAGE_INVALID, STAGE_LIMIT, STAGE_EXISTS, STAGE_IO, STAGE_UNSUPPORTED, STAGE_FAILED };
enum { STAGE_NAME = 255, STAGE_PATH = 1024, STAGE_DEPTH = 32, STAGE_WRITES = 4096, STAGE_BYTES = 64 * 1024 * 1024 };
struct stage {
    int parent;
    int tree;
    char temp[48];
    char target[STAGE_NAME + 1];
    size_t written;
    unsigned entries;
    unsigned nodes;
    int failed;
};

static enum stage_status stage_error(void) {
    if (errno == EEXIST) return STAGE_EXISTS;
    if (errno == ENOSYS || errno == ENOTSUP || errno == EOPNOTSUPP) return STAGE_UNSUPPORTED;
    return STAGE_IO;
}

static int stage_component_valid(const char *s, size_t n) {
    if (!n || n > STAGE_NAME || (n == 1 && s[0] == '.') ||
        (n == 2 && s[0] == '.' && s[1] == '.')) return 0;
    for (size_t i = 0; i < n; ++i) {
        unsigned char c = (unsigned char)s[i];
        if (c < 32 || c == 127 || c == '/' || c == '\\' || c == ':') return 0;
    }
    return 1;
}

static int stage_validate_path(const char *path, size_t n) {
    if (!path || !n || n > STAGE_PATH) return 0;
    size_t lo = 0;
    unsigned depth = 0;
    for (size_t i = 0; i <= n; ++i) {
        if (i == n || path[i] == '/') {
            if (++depth > STAGE_DEPTH || !stage_component_valid(path + lo, i - lo)) return 0;
            lo = i + 1;
        }
    }
    return 1;
}

static void stage_reset(struct stage *s) {
    *s = (struct stage){.parent = -1, .tree = -1};
}

static enum stage_status stage_open(struct stage *s, const char *parent, const char *name, size_t name_len) {
    stage_reset(s);
    if (!parent || !name || !stage_component_valid(name, name_len)) return STAGE_INVALID;
    int fd = open(parent, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0) return stage_error();
    char temp[48] = ".aevix-restore-";
    const char hex[] = "0123456789abcdef";
    enum stage_status case_ = STAGE_IO;
    for (int repeat = 0; repeat < 8; ++repeat) {
        uint8_t bytes[12];
        int rc;
        do { rc = getentropy(bytes, sizeof bytes); } while (rc < 0 && errno == EINTR);
        if (rc < 0) { case_ = stage_error(); break; }
        for (size_t i = 0; i < sizeof bytes; ++i) {
            temp[15 + i * 2] = hex[bytes[i] / 16];
            temp[16 + i * 2] = hex[bytes[i] % 16];
        }
        temp[39] = 0;
        if (mkdirat(fd, temp, 0700) == 0) {
            int root = openat(fd, temp, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
            if (root < 0) {
                case_ = stage_error();
                unlinkat(fd, temp, AT_REMOVEDIR);
                break;
            }
            s->tree = root;
            s->parent = fd;
            memcpy(s->temp, temp, sizeof temp);
            memcpy(s->target, name, name_len);
            s->target[name_len] = 0;
            return STAGE_OK;
        }
        case_ = stage_error();
        if (case_ != STAGE_EXISTS) break;
    }
    close(fd);
    return case_;
}

static int stage_exact_name(int fd, const char *target) {
    int scan_fd = openat(fd, ".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (scan_fd < 0) return 0;
    DIR *dir = fdopendir(scan_fd);
    if (!dir) { close(scan_fd); return 0; }
    int found = 0;
    for (;;) {
        struct dirent *entry = readdir(dir);
        if (!entry) break;
        if (!strcmp(entry->d_name, target)) { found = 1; break; }
    }
    closedir(dir);
    return found;
}

static int stage_mkdir_open(struct stage *s, int dir, const char *name) {
    int existing = openat(dir, name, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (existing >= 0) {
        // A case-folding filesystem could resolve an alternate spelling.
        if (stage_exact_name(dir, name)) return existing;
        close(existing);
        errno = EEXIST;
        return -1;
    }
    if (errno != ENOENT) return -1;
    if (s->nodes >= STAGE_WRITES) { errno = E2BIG; return -1; }
    if (mkdirat(dir, name, 0700) < 0) return -1;
    ++s->nodes;
    return openat(dir, name, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
}

static enum stage_status stage_write_impl(struct stage *s, const char *path, size_t n,
        const uint8_t *data, size_t len, int directory) {
    if (s->tree < 0 || !stage_validate_path(path, n) || (!data && len) ||
        (directory && len)) return STAGE_INVALID;
    if (s->entries >= STAGE_WRITES || len > STAGE_BYTES - s->written) return STAGE_LIMIT;
    // Count accepted attempts, even if a failure leaves an incomplete leaf.
    ++s->entries;
    s->written += len;
    int dir = openat(s->tree, ".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (dir < 0) return stage_error();
    enum stage_status result = STAGE_IO;
    size_t lo = 0;
    for (size_t i = 0; i <= n; ++i) {
        if (i != n && path[i] != '/') continue;
        char component[STAGE_NAME + 1];
        size_t count = i - lo;
        memcpy(component, path + lo, count);
        component[count] = 0;
        lo = i + 1;
        if (i < n || directory) {
            int next = stage_mkdir_open(s, dir, component);
            if (next < 0) { result = errno == E2BIG ? STAGE_LIMIT : stage_error(); break; }
            close(dir);
            dir = next;
            if (i == n) result = STAGE_OK;
        } else {
            if (s->nodes >= STAGE_WRITES) { result = STAGE_LIMIT; break; }
            int out = openat(dir, component, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600);
            if (out < 0) { result = stage_error(); break; }
            ++s->nodes;
            size_t at = 0;
            while (at < len) {
                ssize_t count = write(out, data + at, len - at);
                if (count < 0 && errno == EINTR) continue;
                if (count <= 0) break;
                at += (size_t)count;
            }
            int durable = at == len && fsync(out) == 0;
            if (close(out) != 0) durable = 0;
            if (durable) result = STAGE_OK;
            break;
        }
    }
    close(dir);
    return result;
}

static enum stage_status stage_write(struct stage *s, const char *path, size_t n,
        const uint8_t *data, size_t len, int directory) {
    if (s->failed) return STAGE_FAILED;
    enum stage_status result = stage_write_impl(s, path, n, data, len, directory);
    if (result != STAGE_OK) s->failed = 1;
    return result;
}

static int stage_remove_children(int fd, unsigned depth) {
    if (depth > STAGE_DEPTH) return -1;
    int cursor = openat(fd, ".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (cursor < 0) return -1;
    DIR *dir = fdopendir(cursor);
    if (!dir) { close(cursor); return -1; }
    int failed = 0;
    for (;;) {
        errno = 0;
        struct dirent *entry = readdir(dir);
        if (!entry) { if (errno) failed = 1; break; }
        const char *name = entry->d_name;
        if (!strcmp(name, ".") || !strcmp(name, "..")) continue;
        struct stat st;
        if (fstatat(fd, name, &st, AT_SYMLINK_NOFOLLOW) < 0) { failed = 1; continue; }
        if (S_ISDIR(st.st_mode)) {
            int child = openat(fd, name, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
            if (child < 0) { failed = 1; continue; }
            if (stage_remove_children(child, depth + 1) != 0) failed = 1;
            close(child);
            if (unlinkat(fd, name, AT_REMOVEDIR) < 0) failed = 1;
        } else if (unlinkat(fd, name, 0) < 0) failed = 1;
    }
    closedir(dir);
    return failed ? -1 : 0;
}

static enum stage_status stage_discard(struct stage *s) {
    if (s->tree < 0) return STAGE_INVALID;
    int children = stage_remove_children(s->tree, 0);
    int unlinked = unlinkat(s->parent, s->temp, AT_REMOVEDIR);
    close(s->tree);
    close(s->parent);
    stage_reset(s);
    return (children == 0 && unlinked == 0) ? STAGE_OK : STAGE_IO;
}

static enum stage_status stage_publish(struct stage *s) {
    if (s->tree < 0) return STAGE_INVALID;
    if (s->failed) return STAGE_FAILED;
#if defined(__APPLE__)
    int rc = renameatx_np(s->parent, s->temp, s->parent, s->target, RENAME_EXCL);
#elif defined(__linux__) && defined(SYS_renameat2)
    int rc = (int)syscall(SYS_renameat2, s->parent, s->temp, s->parent, s->target, RENAME_NOREPLACE);
#else
    return STAGE_UNSUPPORTED;
#endif
    if (rc < 0) return stage_error();
    // Atomic visibility is guaranteed by rename. Crash durability of parent
    // metadata is a distinct, not-yet-promised property of this prototype.
    close(s->tree);
    close(s->parent);
    stage_reset(s);
    return STAGE_OK;
}


enum { RESTORE_SLOTS = 8 };
struct restore_slot { unsigned serial; int active; struct stage value; };
static struct restore_slot restore_slots[RESTORE_SLOTS];
static pthread_mutex_t restore_mutex = PTHREAD_MUTEX_INITIALIZER;

/* A token remains owned by one synchronous caller. The lock protects
 * slot publication/reuse across independent owners, not filesystem I/O. */
static struct restore_slot *restore_lookup(int token) {
    if (token <= 0 || pthread_mutex_lock(&restore_mutex) != 0) return NULL;
    unsigned encoded = (unsigned)token - 1;
    struct restore_slot *slot = &restore_slots[encoded % RESTORE_SLOTS];
    if (!slot->active || slot->serial != encoded / RESTORE_SLOTS) slot = NULL;
    pthread_mutex_unlock(&restore_mutex);
    return slot;
}

static void restore_retire(struct restore_slot *slot) {
    if (pthread_mutex_lock(&restore_mutex) != 0) return;
    slot->active = 0;
    slot->serial += 1;
    pthread_mutex_unlock(&restore_mutex);
}

int __aevix_archive_stage_begin_raw(const uint8_t *parent, int32_t parent_len,
                                    const uint8_t *name, int32_t name_len) {
    if (!parent || !name || parent_len < 1 || parent_len > 4096 ||
        name_len < 1 || name_len > STAGE_NAME || memchr(parent, 0, (size_t)parent_len)) return -STAGE_INVALID;
    char path[4097];
    memcpy(path, parent, (size_t)parent_len);
    path[parent_len] = 0;
    struct stage staged;
    enum stage_status opened = stage_open(&staged, path, (const char *)name, (size_t)name_len);
    if (opened != STAGE_OK) return -(int)opened;
    if (pthread_mutex_lock(&restore_mutex) != 0) {
        stage_discard(&staged);
        return -STAGE_IO;
    }
    int token = -STAGE_LIMIT;
    for (unsigned i = 0; i < RESTORE_SLOTS; ++i) {
        struct restore_slot *slot = &restore_slots[i];
        if (!slot->active && slot->serial <= ((unsigned)INT_MAX - i - 1) / RESTORE_SLOTS) {
            slot->value = staged;
            slot->active = 1;
            token = (int)(slot->serial * RESTORE_SLOTS + i + 1);
            break;
        }
    }
    pthread_mutex_unlock(&restore_mutex);
    if (token < 0 && stage_discard(&staged) != STAGE_OK) return -STAGE_IO;
    return token;
}

int __aevix_archive_stage_write_raw(int32_t token, const uint8_t *name, int32_t name_len,
        const uint8_t *archive, int32_t archive_len, int32_t start, int32_t len, int32_t dir_kind) {
    struct restore_slot *slot = restore_lookup(token);
    if (!slot) return -STAGE_INVALID;
    if (!name || name_len < 1 || archive_len < 0 || start < 0 || start > archive_len ||
        len < 0 || len > archive_len - start || (!archive && archive_len) || (dir_kind != 0 && dir_kind != 1)) {
        slot->value.failed = 1;
        return -STAGE_INVALID;
    }
    const uint8_t *payload = archive ? archive + start : NULL;
    return -(int)stage_write(&slot->value, (const char *)name, (size_t)name_len,
                            payload, (size_t)len, dir_kind);
}

int __aevix_archive_stage_commit_raw(int32_t token) {
    struct restore_slot *slot = restore_lookup(token);
    if (!slot) return -STAGE_INVALID;
    enum stage_status rc = stage_publish(&slot->value);
    if (rc == STAGE_OK) restore_retire(slot);
    return -(int)rc;
}

int __aevix_archive_stage_discard_raw(int32_t token) {
    struct restore_slot *slot = restore_lookup(token);
    if (!slot) return -STAGE_INVALID;
    enum stage_status rc = stage_discard(&slot->value);
    restore_retire(slot);
    return -(int)rc;
}

#else
int __aevix_archive_stage_begin_raw(const uint8_t *parent, int32_t n,
                                  const uint8_t *name, int32_t m) {
    (void)parent; (void)n; (void)name; (void)m; return -5;
}
int __aevix_archive_stage_write_raw(int32_t token, const uint8_t *name, int32_t n, const uint8_t *archive,
                                  int32_t full, int32_t start, int32_t len, int32_t kind) {
    (void)token; (void)name; (void)n; (void)archive; (void)full; (void)start; (void)len; (void)kind; return -5;
}
int __aevix_archive_stage_commit_raw(int32_t token) { (void)token; return -5; }
int __aevix_archive_stage_discard_raw(int32_t token) { (void)token; return -5; }
#endif
