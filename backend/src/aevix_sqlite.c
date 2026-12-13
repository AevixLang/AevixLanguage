#include "aevix_sqlite.h"

#include <pthread.h>
#include <sqlite3.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>

#if SQLITE_VERSION_NUMBER < 3040000
#error "Aevix SQLite probe requires SQLite 3.40 headers or newer"
#endif

enum { TOKEN_WIDTH = 64, STATEMENT_BASE = AEVIX_SQLITE_DATABASES };
enum { PREPARED, HAS_ROW, FINISHED, FAILED };
enum { PROGRESS_GRANULARITY = 1000, PROGRESS_TRIPS = 1000 };

struct sql_db {
    sqlite3 *db;
    int32_t token;
    int managed_transaction;
};

struct sql_stmt {
    sqlite3_stmt *stmt;
    struct sql_db *db;
    int32_t token, parameter_count, state;
    uint64_t bound;
};

struct aevix_sqlite_context {
    pthread_t owner;
    struct sql_db databases[AEVIX_SQLITE_DATABASES];
    struct sql_stmt statements[AEVIX_SQLITE_STATEMENTS];
};

/* An allocation's generation also distinguishes handles from other contexts. */
static _Atomic uint32_t next_generation = 1;

static int32_t new_token(uint32_t slot) {
    uint32_t generation = atomic_load_explicit(&next_generation, memory_order_relaxed);
    while (generation <= (uint32_t)(INT32_MAX - TOKEN_WIDTH) / TOKEN_WIDTH) {
        if (atomic_compare_exchange_weak_explicit(&next_generation, &generation, generation + 1,
                                                  memory_order_relaxed, memory_order_relaxed))
            return (int32_t)(generation * TOKEN_WIDTH + slot + 1);
    }
    return 0;
}

static int owned(const aevix_sqlite_context *owner) {
    return owner && pthread_equal(owner->owner, pthread_self());
}

static struct sql_db *find_db(aevix_sqlite_context *owner, int32_t token) {
    if (token <= 0) return NULL;
    unsigned slot = ((unsigned)token - 1) % TOKEN_WIDTH;
    if (slot >= AEVIX_SQLITE_DATABASES || owner->databases[slot].token != token) return NULL;
    return &owner->databases[slot];
}

static struct sql_stmt *find_stmt(aevix_sqlite_context *owner, int32_t token) {
    if (token <= 0) return NULL;
    unsigned slot = ((unsigned)token - 1) % TOKEN_WIDTH;
    if (slot < STATEMENT_BASE || slot >= STATEMENT_BASE + AEVIX_SQLITE_STATEMENTS) return NULL;
    struct sql_stmt *s = &owner->statements[slot - STATEMENT_BASE];
    return s->token == token ? s : NULL;
}

static int32_t status(int rc) {
    switch (rc & 255) {
        case SQLITE_OK: return AEVIX_SQLITE_OK;
        case SQLITE_BUSY: case SQLITE_LOCKED: return AEVIX_SQLITE_BUSY;
        case SQLITE_CONSTRAINT: return AEVIX_SQLITE_CONSTRAINT;
        case SQLITE_CANTOPEN: return AEVIX_SQLITE_FILE;
        case SQLITE_READONLY: return AEVIX_SQLITE_READ_ONLY;
        case SQLITE_TOOBIG: case SQLITE_NOMEM: case SQLITE_FULL:
        case SQLITE_INTERRUPT: return AEVIX_SQLITE_LIMIT;
        case SQLITE_AUTH: case SQLITE_PERM: return AEVIX_SQLITE_POLICY;
        case SQLITE_RANGE: return AEVIX_SQLITE_ARGUMENT;
        case SQLITE_ERROR: case SQLITE_SCHEMA: return AEVIX_SQLITE_SQL;
        case SQLITE_NOTADB: case SQLITE_CORRUPT: return AEVIX_SQLITE_BAD_DATABASE;
        default: return AEVIX_SQLITE_IO;
    }
}

static int32_t authorize(void *context, int action, const char *one, const char *two,
                         const char *database, const char *trigger) {
    struct sql_db *d = context;
    (void)one; (void)database; (void)trigger;
    switch (action) {
        case SQLITE_TRANSACTION: return d->managed_transaction ? SQLITE_OK : SQLITE_DENY;
        case SQLITE_ATTACH: case SQLITE_DETACH: case SQLITE_PRAGMA: case SQLITE_SAVEPOINT:
        case SQLITE_CREATE_VTABLE: case SQLITE_DROP_VTABLE: return SQLITE_DENY;
        case SQLITE_FUNCTION:
            if (two && sqlite3_stricmp(two, "load_extension") == 0) return SQLITE_DENY;
            break;
    }
    return SQLITE_OK;
}

static int progress(void *remaining) {
    return --*(int *)remaining <= 0;
}

static int configure(struct sql_db *d, int32_t mode) {
    sqlite3 *db = d->db;
    int rc = sqlite3_extended_result_codes(db, 1);
    if (rc == SQLITE_OK) rc = sqlite3_busy_timeout(db, 0);
    if (rc == SQLITE_OK) rc = sqlite3_db_config(db, SQLITE_DBCONFIG_DEFENSIVE, 1, NULL);
    /* The Apple SDK provider has no extension loader or configuration switch.
       All other providers must confirm that the loader was disabled. */
    if (rc == SQLITE_OK && !sqlite3_compileoption_used("OMIT_LOAD_EXTENSION")) {
        rc = sqlite3_db_config(db, SQLITE_DBCONFIG_ENABLE_LOAD_EXTENSION, 0, NULL);
    }
    if (rc == SQLITE_OK) rc = sqlite3_db_config(db, SQLITE_DBCONFIG_TRUSTED_SCHEMA, 0, NULL);
    if (rc == SQLITE_OK) rc = sqlite3_db_config(db, SQLITE_DBCONFIG_ENABLE_FKEY, 1, NULL);
    if (rc != SQLITE_OK) return rc;
    sqlite3_limit(db, SQLITE_LIMIT_LENGTH, AEVIX_SQLITE_TEXT_BYTES * 2);
    sqlite3_limit(db, SQLITE_LIMIT_SQL_LENGTH, AEVIX_SQLITE_SQL_BYTES);
    sqlite3_limit(db, SQLITE_LIMIT_COLUMN, 64);
    sqlite3_limit(db, SQLITE_LIMIT_VARIABLE_NUMBER, AEVIX_SQLITE_PARAMETERS);
    sqlite3_limit(db, SQLITE_LIMIT_EXPR_DEPTH, 64);
    sqlite3_limit(db, SQLITE_LIMIT_COMPOUND_SELECT, 16);
    sqlite3_limit(db, SQLITE_LIMIT_VDBE_OP, 25000);
    sqlite3_limit(db, SQLITE_LIMIT_ATTACHED, 0);
    if (mode == AEVIX_SQLITE_MEMORY) {
        rc = sqlite3_exec(db, "PRAGMA page_size=4096; PRAGMA max_page_count=4096;", NULL, NULL, NULL);
        if (rc != SQLITE_OK) return rc;
    }
    return sqlite3_set_authorizer(db, authorize, d);
}

aevix_sqlite_context *aevix_sqlite_create(void) {
    if (sqlite3_libversion_number() < 3040000) return NULL;
    aevix_sqlite_context *owner = calloc(1, sizeof(*owner));
    if (owner) owner->owner = pthread_self();
    return owner;
}

int32_t aevix_sqlite_destroy(aevix_sqlite_context *owner) {
    if (!owned(owner)) return AEVIX_SQLITE_ARGUMENT;
    for (unsigned i = 0; i < AEVIX_SQLITE_STATEMENTS; ++i) {
        if (owner->statements[i].stmt) sqlite3_finalize(owner->statements[i].stmt);
    }
    for (unsigned i = 0; i < AEVIX_SQLITE_DATABASES; ++i) {
        /* After finalizing all statements, close rolls back open transactions. */
        if (owner->databases[i].db) sqlite3_close_v2(owner->databases[i].db);
    }
    free(owner);
    return AEVIX_SQLITE_OK;
}

static int path_has_uri_prefix(const uint8_t *path, int32_t length) {
    return length >= 5 && (path[0] == 'f' || path[0] == 'F') &&
           (path[1] == 'i' || path[1] == 'I') && (path[2] == 'l' || path[2] == 'L') &&
           (path[3] == 'e' || path[3] == 'E') && path[4] == ':';
}

int32_t aevix_sqlite_open(aevix_sqlite_context *owner, int32_t mode,
                          const uint8_t *path, int32_t length, int32_t *database) {
    if (!owned(owner) || !database || mode < AEVIX_SQLITE_MEMORY || mode > AEVIX_SQLITE_CREATE)
        return AEVIX_SQLITE_ARGUMENT;
    const char *name = ":memory:";
    char path_string[AEVIX_SQLITE_PATH_BYTES + 1];
    if (mode == AEVIX_SQLITE_MEMORY) {
        if (length != 0) return AEVIX_SQLITE_ARGUMENT;
    } else {
        if (!path || length < 1 || length > AEVIX_SQLITE_PATH_BYTES ||
            memchr(path, 0, (size_t)length) || path_has_uri_prefix(path, length) ||
            (length == 8 && memcmp(path, ":memory:", 8) == 0)) return AEVIX_SQLITE_ARGUMENT;
        memcpy(path_string, path, (size_t)length);
        path_string[length] = 0;
        name = path_string;
    }
    unsigned slot = 0;
    while (slot < AEVIX_SQLITE_DATABASES && owner->databases[slot].db) ++slot;
    if (slot == AEVIX_SQLITE_DATABASES) return AEVIX_SQLITE_LIMIT;
    struct sql_db *d = &owner->databases[slot];
    int flags = SQLITE_OPEN_PRIVATECACHE | SQLITE_OPEN_FULLMUTEX;
    if (mode == AEVIX_SQLITE_READ) flags |= SQLITE_OPEN_READONLY;
    else if (mode == AEVIX_SQLITE_WRITE) flags |= SQLITE_OPEN_READWRITE;
    else flags |= SQLITE_OPEN_READWRITE | SQLITE_OPEN_CREATE;
    int rc = sqlite3_open_v2(name, &d->db, flags, NULL);
    if (rc == SQLITE_OK) rc = configure(d, mode);
    if (rc == SQLITE_OK) {
        d->token = new_token(slot);
        if (d->token) {
            *database = d->token;
            return AEVIX_SQLITE_OK;
        }
        rc = SQLITE_FULL;
    }
    if (d->db) sqlite3_close_v2(d->db);
    *d = (struct sql_db){0};
    return status(rc);
}

static int transaction(struct sql_db *d, const char *sql) {
    d->managed_transaction = 1;
    int rc = sqlite3_exec(d->db, sql, NULL, NULL, NULL);
    d->managed_transaction = 0;
    return rc;
}

int32_t aevix_sqlite_close(aevix_sqlite_context *owner, int32_t database) {
    if (!owned(owner)) return AEVIX_SQLITE_ARGUMENT;
    struct sql_db *d = find_db(owner, database);
    if (!d) return AEVIX_SQLITE_STALE;
    for (unsigned i = 0; i < AEVIX_SQLITE_STATEMENTS; ++i)
        if (owner->statements[i].db == d) return AEVIX_SQLITE_BUSY;
    if (!sqlite3_get_autocommit(d->db)) {
        int rc = transaction(d, "ROLLBACK");
        if (rc != SQLITE_OK) return status(rc);
    }
    int rc = sqlite3_close(d->db);
    if (rc == SQLITE_OK) *d = (struct sql_db){0};
    return status(rc);
}

int32_t aevix_sqlite_transaction(aevix_sqlite_context *owner, int32_t database, int32_t operation) {
    if (!owned(owner) || operation < AEVIX_SQLITE_BEGIN || operation > AEVIX_SQLITE_ROLLBACK)
        return AEVIX_SQLITE_ARGUMENT;
    struct sql_db *d = find_db(owner, database);
    if (!d) return AEVIX_SQLITE_STALE;
    int outside = sqlite3_get_autocommit(d->db);
    if ((operation == AEVIX_SQLITE_BEGIN) != (outside != 0)) return AEVIX_SQLITE_STATE;
    const char *sql = operation == AEVIX_SQLITE_BEGIN ? "BEGIN IMMEDIATE" :
                      operation == AEVIX_SQLITE_COMMIT ? "COMMIT" : "ROLLBACK";
    return status(transaction(d, sql));
}

static int sql_space(unsigned char c) {
    return c == 32 || (c >= 9 && c <= 13);
}

int32_t aevix_sqlite_prepare(aevix_sqlite_context *owner, int32_t database,
                             const uint8_t *sql, int32_t length, int32_t *statement) {
    if (!owned(owner) || !statement || !sql || length < 1) return AEVIX_SQLITE_ARGUMENT;
    if (length > AEVIX_SQLITE_SQL_BYTES) return AEVIX_SQLITE_LIMIT;
    if (memchr(sql, 0, (size_t)length)) return AEVIX_SQLITE_ARGUMENT;
    struct sql_db *d = find_db(owner, database);
    if (!d) return AEVIX_SQLITE_STALE;
    unsigned slot = 0;
    while (slot < AEVIX_SQLITE_STATEMENTS && owner->statements[slot].stmt) ++slot;
    if (slot == AEVIX_SQLITE_STATEMENTS) return AEVIX_SQLITE_LIMIT;
    sqlite3_stmt *parsed = NULL;
    const char *text = (const char *)sql, *tail = NULL;
    int remaining = PROGRESS_TRIPS;
    sqlite3_progress_handler(d->db, PROGRESS_GRANULARITY, progress, &remaining);
    int rc = sqlite3_prepare_v3(d->db, text, length, 0, &parsed, &tail);
    sqlite3_progress_handler(d->db, 0, NULL, NULL);
    if (rc == SQLITE_OK) {
        if (!parsed || !tail) rc = SQLITE_ERROR;
        else {
            while (tail < text + length && sql_space((unsigned char)*tail)) ++tail;
            if (tail != text + length) rc = SQLITE_ERROR;
        }
    }
    int count = 0;
    if (rc == SQLITE_OK) count = sqlite3_bind_parameter_count(parsed);
    if (count > AEVIX_SQLITE_PARAMETERS) rc = SQLITE_TOOBIG;
    if (rc != SQLITE_OK) {
        if (parsed) sqlite3_finalize(parsed);
        return status(rc);
    }
    int32_t token = new_token(STATEMENT_BASE + slot);
    if (!token) {
        sqlite3_finalize(parsed);
        return AEVIX_SQLITE_LIMIT;
    }
    owner->statements[slot] = (struct sql_stmt){ parsed, d, token, count, PREPARED, 0 };
    *statement = token;
    return AEVIX_SQLITE_OK;
}

static int32_t binding_check(const struct sql_stmt *s, int32_t index) {
    if (!s) return AEVIX_SQLITE_STALE;
    if (s->state != PREPARED) return AEVIX_SQLITE_STATE;
    if (index < 1 || index > s->parameter_count) return AEVIX_SQLITE_ARGUMENT;
    return AEVIX_SQLITE_OK;
}

int32_t aevix_sqlite_bind_i64(aevix_sqlite_context *owner, int32_t statement, int32_t index, int64_t value) {
    if (!owned(owner)) return AEVIX_SQLITE_ARGUMENT;
    struct sql_stmt *s = find_stmt(owner, statement);
    int32_t checked = binding_check(s, index);
    if (checked) return checked;
    int rc = sqlite3_bind_int64(s->stmt, index, value);
    uint64_t bit = UINT64_C(1) << (index - 1);
    if (rc == SQLITE_OK) s->bound |= bit;
    else s->bound &= ~bit;
    return status(rc);
}

static int valid_utf8(const uint8_t *value, int32_t length) {
    int32_t i = 0;
    while (i < length) {
        unsigned lead = value[i++];
        if (lead < 0x80) continue;
        unsigned rest, low = 0x80, high = 0xbf;
        if (lead >= 0xc2 && lead <= 0xdf) rest = 1;
        else if (lead >= 0xe0 && lead <= 0xef) {
            rest = 2;
            if (lead == 0xe0) low = 0xa0;
            if (lead == 0xed) high = 0x9f;
        } else if (lead >= 0xf0 && lead <= 0xf4) {
            rest = 3;
            if (lead == 0xf0) low = 0x90;
            if (lead == 0xf4) high = 0x8f;
        } else return 0;
        if ((unsigned)(length - i) < rest || value[i] < low || value[i] > high) return 0;
        ++i;
        for (unsigned j = 1; j < rest; ++j, ++i)
            if (value[i] < 0x80 || value[i] > 0xbf) return 0;
    }
    return 1;
}

int32_t aevix_sqlite_bind_text(aevix_sqlite_context *owner, int32_t statement, int32_t index,
                               const uint8_t *value, int32_t length) {
    if (!owned(owner) || length < 0 || (!value && length)) return AEVIX_SQLITE_ARGUMENT;
    if (length > AEVIX_SQLITE_TEXT_BYTES) return AEVIX_SQLITE_LIMIT;
    struct sql_stmt *s = find_stmt(owner, statement);
    int32_t checked = binding_check(s, index);
    if (checked) return checked;
    if (!valid_utf8(value, length)) return AEVIX_SQLITE_ARGUMENT;
    if (!value) value = (const uint8_t *)"";
    int rc = sqlite3_bind_text64(s->stmt, index, (const char *)value, (sqlite3_uint64)length,
                                SQLITE_TRANSIENT, SQLITE_UTF8);
    uint64_t bit = UINT64_C(1) << (index - 1);
    if (rc == SQLITE_OK) s->bound |= bit;
    else s->bound &= ~bit;
    return status(rc);
}

int32_t aevix_sqlite_step(aevix_sqlite_context *owner, int32_t statement) {
    if (!owned(owner)) return AEVIX_SQLITE_ARGUMENT;
    struct sql_stmt *s = find_stmt(owner, statement);
    if (!s) return AEVIX_SQLITE_STALE;
    if (s->state == FINISHED || s->state == FAILED) return AEVIX_SQLITE_STATE;
    uint64_t required = s->parameter_count == 64 ? UINT64_MAX : (UINT64_C(1) << s->parameter_count) - 1;
    if (s->bound != required) return AEVIX_SQLITE_STATE;
    int remaining = PROGRESS_TRIPS;
    sqlite3_progress_handler(s->db->db, PROGRESS_GRANULARITY, progress, &remaining);
    int rc = sqlite3_step(s->stmt);
    sqlite3_progress_handler(s->db->db, 0, NULL, NULL);
    if (rc == SQLITE_ROW) {
        s->state = HAS_ROW;
        return AEVIX_SQLITE_ROW;
    }
    if (rc == SQLITE_DONE) {
        s->state = FINISHED;
        return AEVIX_SQLITE_DONE;
    }
    s->state = FAILED;
    return status(rc);
}

static int32_t column_check(const struct sql_stmt *s, int32_t column, int expected) {
    if (!s) return AEVIX_SQLITE_STALE;
    if (s->state != HAS_ROW) return AEVIX_SQLITE_STATE;
    if (column < 0 || column >= sqlite3_column_count(s->stmt)) return AEVIX_SQLITE_ARGUMENT;
    int kind = sqlite3_column_type(s->stmt, column);
    if (kind == SQLITE_NULL) return AEVIX_SQLITE_NULL;
    return kind == expected ? AEVIX_SQLITE_OK : AEVIX_SQLITE_TYPE;
}

int32_t aevix_sqlite_column_i64(aevix_sqlite_context *owner, int32_t statement, int32_t column, int64_t *value) {
    if (!owned(owner) || !value) return AEVIX_SQLITE_ARGUMENT;
    struct sql_stmt *s = find_stmt(owner, statement);
    int32_t checked = column_check(s, column, SQLITE_INTEGER);
    if (checked) return checked;
    *value = sqlite3_column_int64(s->stmt, column);
    return AEVIX_SQLITE_OK;
}

int32_t aevix_sqlite_column_text(aevix_sqlite_context *owner, int32_t statement, int32_t column,
                                 uint8_t *value, int32_t capacity, int32_t *length) {
    if (!owned(owner) || !length || capacity < 0 || (!value && capacity)) return AEVIX_SQLITE_ARGUMENT;
    struct sql_stmt *s = find_stmt(owner, statement);
    int32_t checked = column_check(s, column, SQLITE_TEXT);
    if (checked) return checked;
    const uint8_t *text = sqlite3_column_text(s->stmt, column);
    if (!text) return status(sqlite3_errcode(s->db->db) == SQLITE_NOMEM ? SQLITE_NOMEM : SQLITE_IOERR);
    int bytes = sqlite3_column_bytes(s->stmt, column);
    if (bytes < 0 || bytes > AEVIX_SQLITE_TEXT_BYTES) return AEVIX_SQLITE_LIMIT;
    if (!valid_utf8(text, bytes)) return AEVIX_SQLITE_TYPE;
    if (capacity < bytes) {
        *length = bytes;
        return AEVIX_SQLITE_SHORT;
    }
    if (bytes) memcpy(value, text, (size_t)bytes);
    *length = bytes;
    return AEVIX_SQLITE_OK;
}

int32_t aevix_sqlite_finalize(aevix_sqlite_context *owner, int32_t statement) {
    if (!owned(owner)) return AEVIX_SQLITE_ARGUMENT;
    struct sql_stmt *s = find_stmt(owner, statement);
    if (!s) return AEVIX_SQLITE_STALE;
    /* SQLite can return the prior step error even though cleanup succeeded. */
    sqlite3_finalize(s->stmt);
    *s = (struct sql_stmt){0};
    return AEVIX_SQLITE_OK;
}
