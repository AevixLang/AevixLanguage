#include "aevix_sqlite.h"

#include <assert.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int32_t prepare(aevix_sqlite_context *owner, int32_t db, const char *sql) {
    int32_t statement = -9;
    int32_t rc = aevix_sqlite_prepare(owner, db, (const uint8_t *)sql, (int32_t)strlen(sql), &statement);
    if (rc != AEVIX_SQLITE_OK) fprintf(stderr, "prepare status %d: %s\n", rc, sql);
    assert(rc == AEVIX_SQLITE_OK && statement > 0);
    return statement;
}

static void rejects(aevix_sqlite_context *owner, int32_t db, const char *sql, int32_t expected) {
    int32_t statement = -9;
    int32_t rc = aevix_sqlite_prepare(owner, db, (const uint8_t *)sql, (int32_t)strlen(sql), &statement);
    if (rc != expected) fprintf(stderr, "expected %d, got %d: %s\n", expected, rc, sql);
    assert(rc == expected && statement == -9);
}

static void execute(aevix_sqlite_context *owner, int32_t db, const char *sql, int32_t expected) {
    int32_t s = prepare(owner, db, sql);
    int32_t rc = aevix_sqlite_step(owner, s);
    if (rc != expected) fprintf(stderr, "expected %d, got %d: %s\n", expected, rc, sql);
    assert(rc == expected);
    assert(aevix_sqlite_finalize(owner, s) == AEVIX_SQLITE_OK);
    assert(aevix_sqlite_step(owner, s) == AEVIX_SQLITE_STALE);
}

static void insert(aevix_sqlite_context *owner, int32_t db, int64_t id, int64_t value,
                   const uint8_t *text, int32_t length, int32_t expected) {
    int32_t s = prepare(owner, db, "INSERT INTO sample (id, value, note) VALUES(?1, ?2, ?3)");
    assert(aevix_sqlite_bind_i64(owner, s, 1, id) == AEVIX_SQLITE_OK);
    assert(aevix_sqlite_step(owner, s) == AEVIX_SQLITE_STATE);
    assert(aevix_sqlite_bind_i64(owner, s, 2, value) == AEVIX_SQLITE_OK);
    assert(aevix_sqlite_bind_text(owner, s, 3, text, length) == AEVIX_SQLITE_OK);
    assert(aevix_sqlite_step(owner, s) == expected);
    assert(aevix_sqlite_bind_i64(owner, s, 1, 0) == AEVIX_SQLITE_STATE);
    assert(aevix_sqlite_finalize(owner, s) == AEVIX_SQLITE_OK);
}

static int64_t scalar(aevix_sqlite_context *owner, int32_t db, const char *sql) {
    int32_t s = prepare(owner, db, sql);
    int64_t n = 0;
    assert(aevix_sqlite_step(owner, s) == AEVIX_SQLITE_ROW);
    assert(aevix_sqlite_column_i64(owner, s, 0, &n) == AEVIX_SQLITE_OK);
    assert(aevix_sqlite_step(owner, s) == AEVIX_SQLITE_DONE);
    assert(aevix_sqlite_finalize(owner, s) == AEVIX_SQLITE_OK);
    return n;
}

static void *wrong_owner(void *pointer) {
    assert(aevix_sqlite_destroy(pointer) == AEVIX_SQLITE_ARGUMENT);
    int32_t id = -1;
    assert(aevix_sqlite_open(pointer, AEVIX_SQLITE_MEMORY, NULL, 0, &id) == AEVIX_SQLITE_ARGUMENT && id == -1);
    return NULL;
}

static void bounds(aevix_sqlite_context *owner, int32_t db) {
    uint8_t dummy = 'x';
    int32_t slot = -7;
    assert(aevix_sqlite_prepare(owner, db, &dummy, AEVIX_SQLITE_SQL_BYTES + 1, &slot) == AEVIX_SQLITE_LIMIT && slot == -7);
    int32_t stmt = prepare(owner, db, "SELECT ?64");
    assert(aevix_sqlite_bind_text(owner, stmt, 1, &dummy, AEVIX_SQLITE_TEXT_BYTES + 1) == AEVIX_SQLITE_LIMIT);
    const uint8_t overlong[] = {0xc0, 0xaf}, surrogate[] = {0xed, 0xa0, 0x80};
    const uint8_t missing[] = {0xf0, 0x9f, 0x9a}, too_high[] = {0xf4, 0x90, 0x80, 0x80};
    assert(aevix_sqlite_bind_text(owner, stmt, 64, overlong, sizeof overlong) == AEVIX_SQLITE_ARGUMENT);
    assert(aevix_sqlite_bind_text(owner, stmt, 64, surrogate, sizeof surrogate) == AEVIX_SQLITE_ARGUMENT);
    assert(aevix_sqlite_bind_text(owner, stmt, 64, missing, sizeof missing) == AEVIX_SQLITE_ARGUMENT);
    assert(aevix_sqlite_bind_text(owner, stmt, 64, too_high, sizeof too_high) == AEVIX_SQLITE_ARGUMENT);
    for (int32_t i = 1; i <= 63; ++i) assert(aevix_sqlite_bind_i64(owner, stmt, i, 0) == AEVIX_SQLITE_OK);
    assert(aevix_sqlite_step(owner, stmt) == AEVIX_SQLITE_STATE);
    assert(aevix_sqlite_bind_i64(owner, stmt, 64, INT64_MAX) == AEVIX_SQLITE_OK);
    assert(aevix_sqlite_step(owner, stmt) == AEVIX_SQLITE_ROW);
    int64_t n = 0;
    assert(aevix_sqlite_column_i64(owner, stmt, 0, &n) == AEVIX_SQLITE_OK && n == INT64_MAX);
    assert(aevix_sqlite_finalize(owner, stmt) == AEVIX_SQLITE_OK);

    int32_t slots[AEVIX_SQLITE_STATEMENTS];
    for (int i = 0; i < AEVIX_SQLITE_STATEMENTS; ++i) slots[i] = prepare(owner, db, "SELECT 1");
    rejects(owner, db, "SELECT 1", AEVIX_SQLITE_LIMIT);
    assert(aevix_sqlite_close(owner, db) == AEVIX_SQLITE_BUSY);
    for (int i = 0; i < AEVIX_SQLITE_STATEMENTS; ++i) assert(aevix_sqlite_finalize(owner, slots[i]) == AEVIX_SQLITE_OK);
    stmt = prepare(owner, db, "SELECT NULL, 'word', CAST(x'ff' AS TEXT)");
    assert(stmt != slots[0] && aevix_sqlite_step(owner, slots[0]) == AEVIX_SQLITE_STALE);
    assert(aevix_sqlite_step(owner, stmt) == AEVIX_SQLITE_ROW);
    int32_t needed = -9;
    assert(aevix_sqlite_column_i64(owner, stmt, 0, &n) == AEVIX_SQLITE_NULL && n == INT64_MAX);
    assert(aevix_sqlite_column_i64(owner, stmt, 1, &n) == AEVIX_SQLITE_TYPE && n == INT64_MAX);
    assert(aevix_sqlite_column_text(owner, stmt, 2, NULL, 0, &needed) == AEVIX_SQLITE_TYPE && needed == -9);
    assert(aevix_sqlite_finalize(owner, stmt) == AEVIX_SQLITE_OK);

    execute(owner, db,
            "WITH RECURSIVE n(i) AS (VALUES(0) UNION ALL SELECT i+1 FROM n WHERE i<1000000000) SELECT sum(i) FROM n",
            AEVIX_SQLITE_LIMIT);
    assert(scalar(owner, db, "SELECT 42") == 42);

    int32_t databases[AEVIX_SQLITE_DATABASES - 1];
    for (int i = 0; i < AEVIX_SQLITE_DATABASES - 1; ++i)
        assert(aevix_sqlite_open(owner, AEVIX_SQLITE_MEMORY, NULL, 0, &databases[i]) == AEVIX_SQLITE_OK);
    assert(aevix_sqlite_open(owner, AEVIX_SQLITE_MEMORY, NULL, 0, &slot) == AEVIX_SQLITE_LIMIT && slot == -7);
    for (int i = 0; i < AEVIX_SQLITE_DATABASES - 1; ++i)
        assert(aevix_sqlite_close(owner, databases[i]) == AEVIX_SQLITE_OK);
}

int main(int argc, char **argv) {
    assert(argc == 2);
    const uint8_t *path = (const uint8_t *)argv[1];
    const int32_t path_len = (int32_t)strlen(argv[1]);
    aevix_sqlite_context *owner = aevix_sqlite_create();
    aevix_sqlite_context *independent = aevix_sqlite_create();
    assert(owner && independent);
    pthread_t thread;
    assert(!pthread_create(&thread, NULL, wrong_owner, owner));
    assert(!pthread_join(thread, NULL));
    int32_t db = -9, other = -9;
    assert(aevix_sqlite_open(owner, AEVIX_SQLITE_READ, path, path_len, &db) == AEVIX_SQLITE_FILE && db == -9);
    assert(aevix_sqlite_open(owner, AEVIX_SQLITE_CREATE, (const uint8_t *)"file:test?mode=memory", 21, &db) == AEVIX_SQLITE_ARGUMENT && db == -9);
    assert(aevix_sqlite_open(owner, AEVIX_SQLITE_CREATE, path, path_len, &db) == AEVIX_SQLITE_OK);
    assert(aevix_sqlite_open(independent, AEVIX_SQLITE_WRITE, path, path_len, &other) == AEVIX_SQLITE_OK);
    assert(db != other && aevix_sqlite_close(independent, db) == AEVIX_SQLITE_STALE);
    execute(owner, db, "CREATE TABLE sample (id INTEGER PRIMARY KEY, value INTEGER NOT NULL, note TEXT NOT NULL); \r\n", AEVIX_SQLITE_DONE);
    rejects(owner, db, "SELECT 1; SELECT 2", AEVIX_SQLITE_SQL);
    rejects(owner, db, "BEGIN", AEVIX_SQLITE_POLICY);
    rejects(owner, db, "ATTACH ':memory:' AS extra", AEVIX_SQLITE_POLICY);
    rejects(owner, db, "PRAGMA writable_schema=ON", AEVIX_SQLITE_POLICY);
    /* Depending on provider configuration, the function is unavailable
       or denied by the authorizer. In neither case is a statement produced. */
    const char *extension_sql = "SELECT load_extension('unavailable')";
    int32_t extension_statement = -9;
    int32_t extension_status = aevix_sqlite_prepare(owner, db, (const uint8_t *)extension_sql,
                                                   (int32_t)strlen(extension_sql), &extension_statement);
    assert((extension_status == AEVIX_SQLITE_SQL || extension_status == AEVIX_SQLITE_POLICY)
           && extension_statement == -9);
    int32_t no_sql = -9;
    const uint8_t interrupted_sql[] = {'S','E','L','E','C','T',' ','1',0,'X'};
    assert(aevix_sqlite_prepare(owner, db, interrupted_sql, sizeof interrupted_sql, &no_sql) == AEVIX_SQLITE_ARGUMENT && no_sql == -9);

    const uint8_t note[] = {39, 59, 0, 0xc3, 0xa9, 0xf0, 0x9f, 0x9a, 0x80};
    insert(owner, db, 1, INT64_MIN, note, sizeof note, AEVIX_SQLITE_DONE);
    assert(aevix_sqlite_transaction(owner, db, AEVIX_SQLITE_ROLLBACK) == AEVIX_SQLITE_STATE);
    assert(aevix_sqlite_transaction(owner, db, AEVIX_SQLITE_BEGIN) == AEVIX_SQLITE_OK);
    assert(aevix_sqlite_transaction(independent, other, AEVIX_SQLITE_BEGIN) == AEVIX_SQLITE_BUSY);
    insert(owner, db, 2, INT64_MAX, NULL, 0, AEVIX_SQLITE_DONE);
    insert(owner, db, 2, 0, NULL, 0, AEVIX_SQLITE_CONSTRAINT);
    assert(aevix_sqlite_transaction(owner, db, AEVIX_SQLITE_ROLLBACK) == AEVIX_SQLITE_OK);
    assert(scalar(owner, db, "SELECT count(*) FROM sample") == 1);

    int32_t s = prepare(owner, db, "SELECT value, note FROM sample WHERE id=?1");
    assert(aevix_sqlite_bind_i64(owner, s, 1, 1) == AEVIX_SQLITE_OK);
    assert(aevix_sqlite_step(owner, s) == AEVIX_SQLITE_ROW);
    assert(aevix_sqlite_close(owner, db) == AEVIX_SQLITE_BUSY);
    int64_t value = 0;
    assert(aevix_sqlite_column_i64(owner, s, 0, &value) == AEVIX_SQLITE_OK && value == INT64_MIN);
    uint8_t bytes[sizeof note], marker[sizeof note];
    memset(bytes, 0xa5, sizeof bytes);
    memset(marker, 0xa5, sizeof marker);
    int32_t length = -3;
    assert(aevix_sqlite_column_text(owner, s, 1, bytes, 2, &length) == AEVIX_SQLITE_SHORT);
    assert(length == sizeof note && memcmp(bytes, marker, sizeof bytes) == 0);
    assert(aevix_sqlite_column_text(owner, s, 1, bytes, sizeof bytes, &length) == AEVIX_SQLITE_OK);
    assert(length == sizeof note && memcmp(bytes, note, sizeof bytes) == 0);
    assert(aevix_sqlite_step(owner, s) == AEVIX_SQLITE_DONE);
    assert(aevix_sqlite_finalize(owner, s) == AEVIX_SQLITE_OK);

    bounds(owner, db);
    assert(aevix_sqlite_transaction(owner, db, AEVIX_SQLITE_BEGIN) == AEVIX_SQLITE_OK);
    insert(owner, db, 3, INT64_MAX, NULL, 0, AEVIX_SQLITE_DONE);
    assert(aevix_sqlite_transaction(owner, db, AEVIX_SQLITE_COMMIT) == AEVIX_SQLITE_OK);
    assert(aevix_sqlite_transaction(owner, db, AEVIX_SQLITE_BEGIN) == AEVIX_SQLITE_OK);
    insert(owner, db, 4, 44, NULL, 0, AEVIX_SQLITE_DONE);
    assert(aevix_sqlite_close(owner, db) == AEVIX_SQLITE_OK);
    assert(aevix_sqlite_close(owner, db) == AEVIX_SQLITE_STALE);
    int32_t reopened = -1;
    assert(aevix_sqlite_open(owner, AEVIX_SQLITE_READ, path, path_len, &reopened) == AEVIX_SQLITE_OK);
    assert(reopened != db && scalar(owner, reopened, "SELECT count(*) FROM sample") == 2);
    assert(scalar(owner, reopened, "SELECT value FROM sample WHERE id=3") == INT64_MAX);
    execute(owner, reopened, "DELETE FROM sample", AEVIX_SQLITE_READ_ONLY);
    assert(aevix_sqlite_close(owner, reopened) == AEVIX_SQLITE_OK);

    assert(aevix_sqlite_transaction(independent, other, AEVIX_SQLITE_BEGIN) == AEVIX_SQLITE_OK);
    insert(independent, other, 5, 55, NULL, 0, AEVIX_SQLITE_DONE);
    int32_t unfinished = prepare(independent, other, "SELECT * FROM sample");
    assert(aevix_sqlite_step(independent, unfinished) == AEVIX_SQLITE_ROW);
    assert(aevix_sqlite_destroy(independent) == AEVIX_SQLITE_OK);
    assert(aevix_sqlite_open(owner, AEVIX_SQLITE_READ, path, path_len, &reopened) == AEVIX_SQLITE_OK);
    assert(scalar(owner, reopened, "SELECT count(*) FROM sample") == 2);
    assert(aevix_sqlite_destroy(owner) == AEVIX_SQLITE_OK);
    puts("PASS SQLite native provider: exact bindings, guarded handles, typed failures, bounded SQL and durable rollback");
    return 0;
}
