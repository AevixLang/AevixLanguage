#include "aevix_sqlite.h"
#include <assert.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void *__aevix_alloc(int32_t n) { void *p = malloc((size_t)n); assert(p); return p; }
void __aevix_sqlite_call_raw(int32_t, int32_t, int32_t, int64_t, const uint8_t *, int32_t, uint8_t **, int32_t *);

static uint8_t *raw(int32_t op, int32_t token, int32_t arg, int64_t val, const void *input,
                    int32_t count, int32_t status, int32_t payload) {
    uint8_t *data = NULL;
    int32_t len = -1;
    __aevix_sqlite_call_raw(op, token, arg, val, input, count, &data, &len);
    assert(data && len == payload + 1 && data[0] == status);
    return data;
}
static void no_data(int32_t op, int32_t token, int32_t arg, int64_t value,
                    const void *input, int32_t bytes, int32_t status) {
    free(raw(op, token, arg, value, input, bytes, status, 0));
}
static uint64_t scalar(int32_t op, int32_t token, int32_t arg, const char *input) {
    uint8_t *data = raw(op, token, arg, 0, input, input ? (int32_t)strlen(input) : 0, 0, 8);
    uint64_t n = 0;
    for (int i = 0; i < 8; ++i) n |= (uint64_t)data[i + 1] << (8 * i);
    free(data);
    return n;
}
static void *wrong_owner(void *arg) {
    int32_t db = *(int32_t *)arg;
    no_data(1, db, 0, 0, NULL, 0, AEVIX_SQLITE_ARGUMENT);
    return NULL;
}
int main(void) {
    const char *sql = "SELECT ?1 AS msg, ?2 AS id, '' AS empty, NULL AS absent";
    const uint8_t text[] = {'A',0,0xF0,0x9F,0x94,0xA9};
    no_data(9, 1, 0, 0, NULL, 0, AEVIX_SQLITE_STALE);
    no_data(99, 0, 0, 0, NULL, 0, AEVIX_SQLITE_ARGUMENT);
    int32_t db = (int32_t)scalar(0, 0, AEVIX_SQLITE_MEMORY, NULL);
    assert(db > 0);
    pthread_t other;
    assert(pthread_create(&other, NULL, wrong_owner, &db) == 0 && pthread_join(other, NULL) == 0);
    int32_t s = (int32_t)scalar(3, db, 0, sql);
    assert(s > 0);
    no_data(5, s, 1, 0, text, sizeof(text), AEVIX_SQLITE_OK);
    no_data(4, s, 2, INT64_MIN, NULL, 0, AEVIX_SQLITE_OK);
    no_data(6, s, 0, 0, NULL, 0, AEVIX_SQLITE_ROW);
    uint8_t *framed = raw(8, s, 0, 0, NULL, 0, AEVIX_SQLITE_OK, sizeof(text));
    assert(memcmp(framed + 1, text, sizeof(text)) == 0);
    free(framed);
    assert(scalar(7, s, 1, NULL) == (uint64_t)INT64_MIN);
    no_data(8, s, 2, 0, NULL, 0, AEVIX_SQLITE_OK);
    no_data(8, s, 3, 0, NULL, 0, AEVIX_SQLITE_NULL);
    no_data(6, s, 0, 0, NULL, 0, AEVIX_SQLITE_DONE);
    no_data(9, s, 0, 0, NULL, 0, AEVIX_SQLITE_OK);
    no_data(9, s, 0, 0, NULL, 0, AEVIX_SQLITE_STALE);
    no_data(1, db, 0, 0, NULL, 0, AEVIX_SQLITE_OK);
    int32_t reopened = (int32_t)scalar(0, 0, AEVIX_SQLITE_MEMORY, NULL);
    assert(reopened > db);
    no_data(1, db, 0, 0, NULL, 0, AEVIX_SQLITE_STALE);
    no_data(1, reopened, 0, 0, NULL, 0, AEVIX_SQLITE_OK);
    puts("SQLite bridge: signed word, UTF-8/NUL, null vs empty, owner and stale token checks");
}
