/* Bounded POSIX path metadata and temporary directories. This is not a
 * rooted filesystem capability: intermediate symlinks follow normal POSIX
 * lookup. Accept untrusted input only after applying a separate path policy. */
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#if defined(__APPLE__) || defined(__linux__)
#include <errno.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

enum aevix_fs_path_status {
    AEVIX_FS_OK, AEVIX_FS_INVALID, AEVIX_FS_LIMIT, AEVIX_FS_MISSING, AEVIX_FS_DENIED,
    AEVIX_FS_NOTDIR, AEVIX_FS_NOTEMPTY, AEVIX_FS_LOOP, AEVIX_FS_IO, AEVIX_FS_UNAVAILABLE
};
enum aevix_fs_path_operation {
    AEVIX_FS_INSPECT, AEVIX_FS_INSPECT_TARGET, AEVIX_FS_MKDTEMP, AEVIX_FS_RMDIR
};
enum aevix_fs_item_kind {
    AEVIX_FS_REGULAR, AEVIX_FS_DIRECTORY, AEVIX_FS_SYMLINK, AEVIX_FS_FIFO,
    AEVIX_FS_SOCKET, AEVIX_FS_DEVICE, AEVIX_FS_OTHER
};
enum { AEVIX_FS_MAX_PATH = 4096, AEVIX_FS_META_BYTES = 11 };

static uint8_t *aevix_fs_wire(enum aevix_fs_path_status status, int32_t payload,
        uint8_t **out_ptr, int32_t *out_len) {
    uint8_t *wire = __aevix_alloc(payload + 1);
    wire[0] = (uint8_t)status;
    *out_ptr = wire;
    *out_len = payload + 1;
    return wire + 1;
}

#if defined(__APPLE__) || defined(__linux__)
static enum aevix_fs_path_status aevix_fs_path_error(int error) {
    switch (error) {
        case ENOENT: return AEVIX_FS_MISSING;
        case EACCES:
        case EPERM:
        case EROFS: return AEVIX_FS_DENIED;
        case ENAMETOOLONG:
        case EOVERFLOW: return AEVIX_FS_LIMIT;
        case ENOTDIR: return AEVIX_FS_NOTDIR;
        case ENOTEMPTY:
        case EEXIST: return AEVIX_FS_NOTEMPTY;
        case ELOOP: return AEVIX_FS_LOOP;
        default: return AEVIX_FS_IO;
    }
}

static enum aevix_fs_item_kind aevix_fs_kind(mode_t mode) {
    if (S_ISREG(mode)) return AEVIX_FS_REGULAR;
    if (S_ISDIR(mode)) return AEVIX_FS_DIRECTORY;
    if (S_ISLNK(mode)) return AEVIX_FS_SYMLINK;
    if (S_ISFIFO(mode)) return AEVIX_FS_FIFO;
    if (S_ISSOCK(mode)) return AEVIX_FS_SOCKET;
    if (S_ISCHR(mode) || S_ISBLK(mode)) return AEVIX_FS_DEVICE;
    return AEVIX_FS_OTHER;
}

static void aevix_fs_inspect(int32_t operation, const char *path,
        uint8_t **out_ptr, int32_t *out_len) {
    struct stat value;
    int rc = operation == AEVIX_FS_INSPECT ? lstat(path, &value) : stat(path, &value);
    if (rc != 0) {
        aevix_fs_wire(aevix_fs_path_error(errno), 0, out_ptr, out_len);
        return;
    }
    enum aevix_fs_item_kind kind = aevix_fs_kind(value.st_mode);
    uint64_t bytes = 0;
    if (kind == AEVIX_FS_REGULAR) {
        if (value.st_size < 0 || (uintmax_t)value.st_size > (uintmax_t)INT64_MAX) {
            aevix_fs_wire(AEVIX_FS_LIMIT, 0, out_ptr, out_len);
            return;
        }
        bytes = (uint64_t)value.st_size;
    }
    uint8_t *payload = aevix_fs_wire(AEVIX_FS_OK, AEVIX_FS_META_BYTES, out_ptr, out_len);
    unsigned mode = (unsigned)value.st_mode & 07777u;
    payload[0] = (uint8_t)kind;
    payload[1] = (uint8_t)(mode >> 8);
    payload[2] = (uint8_t)mode;
    for (unsigned i = 0; i < 8; ++i) {
        payload[3 + i] = (uint8_t)(bytes >> ((7u - i) * 8u));
    }
}

static void aevix_fs_make_temp(char *path, int32_t path_len,
        uint8_t **out_ptr, int32_t *out_len) {
    static const char name[] = "aevix-XXXXXX";
    int32_t separator = path[path_len - 1] == '/' ? 0 : 1;
    int32_t total = path_len + separator + (int32_t)sizeof name - 1;
    if (total > AEVIX_FS_MAX_PATH) {
        aevix_fs_wire(AEVIX_FS_LIMIT, 0, out_ptr, out_len);
        return;
    }
    if (separator) path[path_len] = '/';
    memcpy(path + path_len + separator, name, sizeof name);
    /* Reserve the output before creating the directory. A fatal arena
     * allocation cannot leave a just-created directory behind. */
    uint8_t *payload = aevix_fs_wire(AEVIX_FS_OK, total, out_ptr, out_len);
    if (!mkdtemp(path)) {
        payload[-1] = (uint8_t)aevix_fs_path_error(errno);
        *out_len = 1;
        return;
    }
    memcpy(payload, path, (size_t)total);
}

static int aevix_fs_dot_tail(const char *path, int32_t path_len) {
    int32_t start = path_len;
    while (start > 0 && path[start - 1] != '/') --start;
    int32_t end = path_len - start;
    return (end == 1 && path[start] == '.') ||
           (end == 2 && path[start] == '.' && path[start + 1] == '.');
}
#endif

/* Success: 1 status byte followed by operation-specific bytes. All failures
 * produce exactly one status byte. Return storage belongs to the arena. */
void __aevix_fs_path_raw(int32_t operation, const uint8_t *bytes, int32_t path_len,
        uint8_t **out_ptr, int32_t *out_len) {
    if (!out_ptr || !out_len) return;
    if (operation < AEVIX_FS_INSPECT || operation > AEVIX_FS_RMDIR || path_len <= 0 || !bytes) {
        aevix_fs_wire(AEVIX_FS_INVALID, 0, out_ptr, out_len);
        return;
    }
    if (path_len > AEVIX_FS_MAX_PATH) {
        aevix_fs_wire(AEVIX_FS_LIMIT, 0, out_ptr, out_len);
        return;
    }
    if (memchr(bytes, 0, (size_t)path_len) ||
            (operation != AEVIX_FS_MKDTEMP && path_len > 1 && bytes[path_len - 1] == '/')) {
        aevix_fs_wire(AEVIX_FS_INVALID, 0, out_ptr, out_len);
        return;
    }
#if defined(__APPLE__) || defined(__linux__)
    char path[AEVIX_FS_MAX_PATH + 1];
    memcpy(path, bytes, (size_t)path_len);
    path[path_len] = '\0';
    if (operation == AEVIX_FS_INSPECT || operation == AEVIX_FS_INSPECT_TARGET) {
        aevix_fs_inspect(operation, path, out_ptr, out_len);
    } else if (operation == AEVIX_FS_MKDTEMP) {
        aevix_fs_make_temp(path, path_len, out_ptr, out_len);
    } else if ((path_len == 1 && path[0] == '/') || aevix_fs_dot_tail(path, path_len)) {
        aevix_fs_wire(AEVIX_FS_INVALID, 0, out_ptr, out_len);
    } else {
        enum aevix_fs_path_status status = rmdir(path) == 0 ? AEVIX_FS_OK : aevix_fs_path_error(errno);
        aevix_fs_wire(status, 0, out_ptr, out_len);
    }
#else
    aevix_fs_wire(AEVIX_FS_UNAVAILABLE, 0, out_ptr, out_len);
#endif
}
