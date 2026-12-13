#ifndef AEVIX_SQLITE_H
#define AEVIX_SQLITE_H

#include <stdint.h>

typedef struct aevix_sqlite_context aevix_sqlite_context;

enum aevix_sqlite_status {
    AEVIX_SQLITE_OK, AEVIX_SQLITE_ROW, AEVIX_SQLITE_DONE, AEVIX_SQLITE_NULL,
    AEVIX_SQLITE_ARGUMENT, AEVIX_SQLITE_STALE, AEVIX_SQLITE_BUSY,
    AEVIX_SQLITE_CONSTRAINT, AEVIX_SQLITE_FILE, AEVIX_SQLITE_READ_ONLY,
    AEVIX_SQLITE_LIMIT, AEVIX_SQLITE_TYPE, AEVIX_SQLITE_SHORT,
    AEVIX_SQLITE_POLICY, AEVIX_SQLITE_SQL, AEVIX_SQLITE_IO,
    AEVIX_SQLITE_STATE, AEVIX_SQLITE_BAD_DATABASE
};

enum aevix_sqlite_open_mode {
    AEVIX_SQLITE_MEMORY, AEVIX_SQLITE_READ, AEVIX_SQLITE_WRITE, AEVIX_SQLITE_CREATE
};

enum aevix_sqlite_transaction {
    AEVIX_SQLITE_BEGIN, AEVIX_SQLITE_COMMIT, AEVIX_SQLITE_ROLLBACK
};

enum aevix_sqlite_limit {
    AEVIX_SQLITE_DATABASES = 8, AEVIX_SQLITE_STATEMENTS = 32, AEVIX_SQLITE_PARAMETERS = 64,
    AEVIX_SQLITE_PATH_BYTES = 4096, AEVIX_SQLITE_SQL_BYTES = 65536,
    AEVIX_SQLITE_TEXT_BYTES = 1048576
};

/* A context and its handles stay on their creating synchronous thread. */
aevix_sqlite_context *aevix_sqlite_create(void);
int32_t aevix_sqlite_destroy(aevix_sqlite_context *owner);
int32_t aevix_sqlite_open(aevix_sqlite_context *owner, int32_t mode,
                          const uint8_t *path, int32_t length, int32_t *database);
int32_t aevix_sqlite_close(aevix_sqlite_context *owner, int32_t database);
int32_t aevix_sqlite_transaction(aevix_sqlite_context *owner, int32_t database, int32_t operation);
int32_t aevix_sqlite_prepare(aevix_sqlite_context *owner, int32_t database,
                             const uint8_t *sql, int32_t length, int32_t *statement);
int32_t aevix_sqlite_bind_i64(aevix_sqlite_context *owner, int32_t statement, int32_t index, int64_t value);
int32_t aevix_sqlite_bind_text(aevix_sqlite_context *owner, int32_t statement, int32_t index,
                               const uint8_t *value, int32_t length);
int32_t aevix_sqlite_step(aevix_sqlite_context *owner, int32_t statement);
int32_t aevix_sqlite_column_i64(aevix_sqlite_context *owner, int32_t statement, int32_t column, int64_t *value);
int32_t aevix_sqlite_column_text(aevix_sqlite_context *owner, int32_t statement, int32_t column,
                                 uint8_t *value, int32_t capacity, int32_t *length);
int32_t aevix_sqlite_finalize(aevix_sqlite_context *owner, int32_t statement);

#endif
