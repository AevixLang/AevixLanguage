#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

struct aevix_process_arg {
    const uint8_t* data;
    int32_t size;
};
extern int32_t __aevix_process_capture(const uint8_t*, int32_t,
                                      const struct aevix_process_arg*, int32_t,
                                      int32_t, int32_t, int32_t*,
                                      uint8_t**, int32_t*, uint8_t**, int32_t*);

struct capture {
    int32_t status, detail, out_size, err_size;
    uint8_t *out, *err;
};

static struct aevix_process_arg word(const char* s) {
    return (struct aevix_process_arg){(const uint8_t*)s, (int32_t)strlen(s)};
}

static struct capture run(const char* executable, const struct aevix_process_arg* args,
                          int32_t count, int32_t timeout, int32_t limit) {
    struct capture r = {0};
    r.status = __aevix_process_capture((const uint8_t*)executable, (int32_t)strlen(executable),
        args, count, timeout, limit, &r.detail, &r.out, &r.out_size, &r.err, &r.err_size);
    return r;
}

static int child(int argc, char** argv) {
    if (strcmp(argv[1], "dual") == 0) {
        if (argc != 5 || strcmp(argv[2], "literal ; $value *") != 0 ||
            strcmp(argv[3], "") != 0 || fcntl(atoi(argv[4]), F_GETFD) != -1 || errno != EBADF)
            return 91;
        const uint8_t raw[] = {'A', 0, 'B'};
        if (write(STDOUT_FILENO, raw, sizeof(raw)) != sizeof(raw) ||
            write(STDERR_FILENO, "warning", 7) != 7)
            return 92;
        return 7;
    }
    if (strcmp(argv[1], "exit127") == 0) return 127;
    if (strcmp(argv[1], "limit") == 0) {
        for (int i = 0; i < 128; ++i) if (write(STDERR_FILENO, "abcd", 4) != 4) return 93;
        return 0;
    }
    if (strcmp(argv[1], "signal") == 0) {
        raise(SIGTERM);
        return 0;
    }
    if (strcmp(argv[1], "descendant") == 0) {
        const pid_t nested = fork();
        if (nested < 0) return 94;
        if (nested == 0) { sleep(8); _exit(0); }
        return 0;
    }
    return 95;
}

int main(int argc, char** argv) {
    if (argc > 1) return child(argc, argv);
    const int base = open("/dev/null", O_RDONLY);
    if (base < 0) return 1;
    const int marker = fcntl(base, F_DUPFD, 150);
    close(base);
    if (marker < 0) return 2;
    char fd_name[24];
    snprintf(fd_name, sizeof(fd_name), "%d", marker);
    const struct aevix_process_arg dual[] = {
        word("dual"), word("literal ; $value *"), word(""), word(fd_name)
    };
    struct capture r = run(argv[0], dual, 4, 2500, 64);
    close(marker);
    if (r.status != 0 || r.detail != 7 || r.out_size != 3 || memcmp(r.out, "A\0B", 3) ||
        r.err_size != 7 || memcmp(r.err, "warning", 7)) {
        fprintf(stderr, "dual capture: status=%d detail=%d stdout=%d stderr=%d\n",
                r.status, r.detail, r.out_size, r.err_size);
        return 3;
    }
    const struct aevix_process_arg flood = word("limit");
    r = run(argv[0], &flood, 1, 2000, 15);
    if (r.status != 3 || r.err_size != 15 || memcmp(r.err, "abcdabcdabcdabc", 15)) return 4;
    const struct aevix_process_arg signal_case = word("signal");
    r = run(argv[0], &signal_case, 1, 2000, 0);
    if (r.status != 1 || r.detail != SIGTERM) return 5;
    const struct aevix_process_arg descendant = word("descendant");
    r = run(argv[0], &descendant, 1, 120, 64);
    if (r.status != 2) return 6;
    const struct aevix_process_arg embedded = {(const uint8_t*)"A\0B", 3};
    r = run(argv[0], &embedded, 1, 2000, 32);
    if (r.status != 4 || r.out_size || r.err_size) return 7;
    r = run("no-path-lookup", NULL, 0, 2000, 32);
    if (r.status != 4) return 8;
    r = run("/dev/null/not-an-executable", NULL, 0, 2000, 32);
    if (r.status != 5 || r.detail != ENOTDIR) return 9;
    const struct aevix_process_arg real127 = word("exit127");
    r = run(argv[0], &real127, 1, 2000, 32);
    if (r.status != 0 || r.detail != 127) return 10;
    return 0;
}
