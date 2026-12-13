/* Selectively linked Aevix arena bridge for the optional SQLite provider. */
#include "aevix_sqlite.h"

#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>

extern void *__aevix_alloc(int32_t bytes);

/* No C address crosses into Aevix. The provider is lazy and owned by the
 * first synchronous caller. Keep the context so stale tokens stay stale. */
static pthread_mutex_t bridge_lock = PTHREAD_MUTEX_INITIALIZER;
static aevix_sqlite_context *bridge_owner;

enum bridge_op {
    BR_OPEN, BR_CLOSE, BR_TRANSACTION, BR_PREPARE, BR_BIND_INT, BR_BIND_TEXT,
    BR_STEP, BR_COLUMN_INT, BR_COLUMN_TEXT, BR_FINALIZE
};

static void bridge_cleanup(void) {
    if (pthread_mutex_lock(&bridge_lock) != 0) return;
    if (bridge_owner && aevix_sqlite_destroy(bridge_owner) == AEVIX_SQLITE_OK)
        bridge_owner = NULL;
    (void)pthread_mutex_unlock(&bridge_lock);
}

static void bridge_init(void) {
    aevix_sqlite_context *owner = aevix_sqlite_create();
    if (owner && atexit(bridge_cleanup) == 0) bridge_owner = owner;
    else if (owner) (void)aevix_sqlite_destroy(owner);
}

static uint8_t *bridge_frame(int32_t status, int32_t payload, uint8_t **out, int32_t *length) {
    uint8_t *data = __aevix_alloc(payload + 1);
    data[0] = (uint8_t)status;
    *out = data;
    *length = payload + 1;
    return data;
}

/* Return a status byte followed by exactly one of: no data, a little-endian
 * i64 (scalar or token), or text bytes. On any failure no payload is exposed. */
void __aevix_sqlite_call_raw(int32_t op, int32_t token, int32_t argument, int64_t value,
                             const uint8_t *input, int32_t size, uint8_t **out, int32_t *length) {
    if (!out || !length) return;
    if (op < BR_OPEN || op > BR_FINALIZE || size < 0 || (size > 0 && !input) ||
        (size && op != BR_OPEN && op != BR_PREPARE && op != BR_BIND_TEXT)) {
        bridge_frame(AEVIX_SQLITE_ARGUMENT, 0, out, length);
        return;
    }
    if (pthread_mutex_lock(&bridge_lock) != 0) {
        bridge_frame(AEVIX_SQLITE_IO, 0, out, length);
        return;
    }
    if (!bridge_owner && op == BR_OPEN) bridge_init();
    if (!bridge_owner) {
        (void)pthread_mutex_unlock(&bridge_lock);
        bridge_frame(op == BR_OPEN ? AEVIX_SQLITE_IO : AEVIX_SQLITE_STALE, 0, out, length);
        return;
    }
    int32_t status = AEVIX_SQLITE_ARGUMENT, handle = 0, payload = 0;
    int64_t result = 0;
    uint8_t *data = NULL;
    switch (op) {
        case BR_OPEN:
            if (token) break;
            status = aevix_sqlite_open(bridge_owner, argument, input, size, &handle);
            result = handle;
            payload = 8;
            break;
        case BR_CLOSE: status = aevix_sqlite_close(bridge_owner, token); break;
        case BR_TRANSACTION: status = aevix_sqlite_transaction(bridge_owner, token, argument); break;
        case BR_PREPARE:
            status = aevix_sqlite_prepare(bridge_owner, token, input, size, &handle);
            result = handle;
            payload = 8;
            break;
        case BR_BIND_INT: status = aevix_sqlite_bind_i64(bridge_owner, token, argument, value); break;
        case BR_BIND_TEXT: status = aevix_sqlite_bind_text(bridge_owner, token, argument, input, size); break;
        case BR_STEP: status = aevix_sqlite_step(bridge_owner, token); break;
        case BR_COLUMN_INT:
            status = aevix_sqlite_column_i64(bridge_owner, token, argument, &result);
            payload = 8;
            break;
        case BR_COLUMN_TEXT:
            status = aevix_sqlite_column_text(bridge_owner, token, argument, NULL, 0, &payload);
            if (status == AEVIX_SQLITE_SHORT && payload > 0 && payload <= AEVIX_SQLITE_TEXT_BYTES) {
                /* No owner operation can mutate the row between length and copy. */
                data = bridge_frame(AEVIX_SQLITE_OK, payload, out, length);
                int32_t obtained = 0;
                status = aevix_sqlite_column_text(bridge_owner, token, argument, data + 1, payload, &obtained);
                if (status != AEVIX_SQLITE_OK || obtained != payload) {
                    data[0] = (uint8_t)(status == AEVIX_SQLITE_OK ? AEVIX_SQLITE_IO : status);
                    *length = 1;
                }
            } else if (status == AEVIX_SQLITE_SHORT) status = AEVIX_SQLITE_LIMIT;
            payload = 0;
            break;
        case BR_FINALIZE: status = aevix_sqlite_finalize(bridge_owner, token); break;
    }
    (void)pthread_mutex_unlock(&bridge_lock);
    if (data) return;
    if (status != AEVIX_SQLITE_OK) payload = 0;
    data = bridge_frame(status, payload, out, length);
    const uint64_t bits = (uint64_t)result;
    for (int32_t i = 0; i < payload; ++i) data[1 + i] = (uint8_t)(bits >> (8 * i));
}
