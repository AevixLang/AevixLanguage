#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>

int main(int argc, char **argv) {
    if (argc != 3 || strcmp(argv[2], "literal ; $value *") != 0) return 70;
    if (strcmp(argv[1], "capture") == 0) {
        fputs(argv[2], stdout);
        fputs("stderr", stderr);
        return 42;
    }
    if (strcmp(argv[1], "wait") != 0) return 71;
    struct stat status;
    for (int attempt = 0; attempt < 1000; attempt++) {
        if (stat("release-gate", &status) == 0) {
            /* Neither stream may escape the split-phase execution path. */
            fputs("suppressed", stdout);
            fputs("suppressed", stderr);
            return 37;
        }
        if (errno != ENOENT) return 72;
        const struct timespec nap = { .tv_sec = 0, .tv_nsec = 10000000 };
        nanosleep(&nap, NULL);
    }
    return 73;
}
