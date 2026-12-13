#define _GNU_SOURCE 1
#include "aevix_rooted_output.inc"
#include <assert.h>

static int exists_at(int dir, const char *name) {
    struct stat s;
    return fstatat(dir, name, &s, AT_SYMLINK_NOFOLLOW) == 0;
}
static void expect_exact(int root, const char *path, const uint8_t *data, size_t size) {
    int file = openat(root, path, O_RDONLY | O_CLOEXEC);
    assert(file >= 0);
    uint8_t buf[8];
    assert(read(file, buf, sizeof buf) == (ssize_t)size && !memcmp(buf, data, size));
    assert(close(file) == 0);
}
int main(int argc, char **argv) {
    assert(argc == 2);
    int dir = open(argv[1], O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    assert(dir >= 0);
    const uint8_t data[] = {65, 0, 255, 66};
    struct stage s;
    assert(stage_open(&s, argv[1], "complete", 8) == STAGE_OK);
    assert(stage_write(&s, "nested/content.bin", 18, data, sizeof data, 0) == STAGE_OK);
    assert(!exists_at(dir, "complete"));
    assert(stage_publish(&s) == STAGE_OK);
    expect_exact(dir, "complete/nested/content.bin", data, sizeof data);

    assert(stage_open(&s, argv[1], "complete", 8) == STAGE_OK);
    assert(stage_write(&s, "other", 5, data, sizeof data, 0) == STAGE_OK);
    assert(stage_publish(&s) == STAGE_EXISTS);
    assert(stage_discard(&s) == STAGE_OK);
    assert(!exists_at(dir, "complete/other"));
    expect_exact(dir, "complete/nested/content.bin", data, sizeof data);

    assert(stage_open(&s, argv[1], "partial", 7) == STAGE_OK);
    assert(stage_write(&s, "ok", 2, data, sizeof data, 0) == STAGE_OK);
    assert(stage_write(&s, "sub/../outside", 14, data, sizeof data, 0) == STAGE_INVALID);
    assert(stage_publish(&s) == STAGE_FAILED);
    assert(stage_discard(&s) == STAGE_OK);
    assert(!exists_at(dir, "partial") && !exists_at(dir, "outside"));

    assert(stage_open(&s, argv[1], "links", 5) == STAGE_OK);
    assert(symlinkat("../complete", s.tree, "alias") == 0);
    assert(stage_write(&s, "alias/other", 11, data, sizeof data, 0) != STAGE_OK);
    assert(stage_publish(&s) == STAGE_FAILED);
    assert(stage_discard(&s) == STAGE_OK);
    assert(!exists_at(dir, "links") && !exists_at(dir, "complete/other"));
    expect_exact(dir, "complete/nested/content.bin", data, sizeof data);
    assert(stage_open(&s, argv[1], "casecheck", 9) == STAGE_OK);
    assert(stage_write(&s, "Different", 9, NULL, 0, 1) == STAGE_OK);
    int folding = exists_at(s.tree, "different");
    enum stage_status case_result = stage_write(&s, "different", 9, NULL, 0, 1);
    assert(case_result == (folding ? STAGE_EXISTS : STAGE_OK));
    assert(stage_discard(&s) == STAGE_OK);
    assert(!exists_at(dir, "casecheck"));
    assert(close(dir) == 0);
    puts("PASS atomic rooted output, no overwrite, rejected aliases and cleanup");
}
