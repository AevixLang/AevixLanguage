/* A bounded executor with exactly one synchronous owner. No worker gets an
 * arena, owner pointer, or OS resource. The compiler must check every callback. */
#if !defined(_WIN32)
#include <errno.h>
#include <pthread.h>
#include <stdatomic.h>
#include <time.h>
enum { AEVIX_EMPTY, AEVIX_QUEUED, AEVIX_RUNNING, AEVIX_DONE, AEVIX_CANCELED };
enum { AEVIX_POOL_MAX_WORKERS=8, AEVIX_POOL_MAX_SLOTS=64 };
enum { AEVIX_POOL_MAX_WAIT_MS=60000, AEVIX_POOL_TAKEN=0, AEVIX_POOL_CANCELED=1,
       AEVIX_POOL_TIMEOUT=2, AEVIX_POOL_BAD_WAIT=-1, AEVIX_POOL_STALE=-2,
       AEVIX_POOL_CLOCK_ERROR=-4 };
struct aevix_async_slot {
    int32_t id, state, cooperative;
    int64_t (*fn)(int64_t);
    int64_t input, result;
};
static struct {
    pthread_mutex_t lock;
    pthread_cond_t update;
    pthread_t workers[AEVIX_POOL_MAX_WORKERS];
    struct aevix_async_slot slots[AEVIX_POOL_MAX_SLOTS];
    atomic_int requested[AEVIX_POOL_MAX_SLOTS];
    int32_t id, next;
    int used, capacity, closing, registered;
} aevix_async;
/* Held only while the matching slot executes on this worker. */
static _Thread_local atomic_int *aevix_current_request;

static struct aevix_async_slot* aevix_pool_find(int32_t id) {
    if (id <= 0) return NULL;
    for (int i=0; i<aevix_async.capacity; ++i)
        if (aevix_async.slots[i].id==id && aevix_async.slots[i].state!=AEVIX_EMPTY)
            return &aevix_async.slots[i];
    return NULL;
}
static int aevix_pool_pending(const struct aevix_async_slot* s) {
    return s->state==AEVIX_QUEUED || s->state==AEVIX_RUNNING;
}

/* The owner takes a terminal slot under the same lock that publishes it. */
static int32_t aevix_pool_collect(struct aevix_async_slot* s, int64_t* out) {
    int32_t status=s->state==AEVIX_DONE ? AEVIX_POOL_TAKEN : AEVIX_POOL_CANCELED;
    if (status==AEVIX_POOL_TAKEN) *out=s->result;
    *s=(struct aevix_async_slot){0};
    return status;
}

static int aevix_pool_init_update(void) {
#if defined(__linux__)
    pthread_condattr_t attr;
    int rc=pthread_condattr_init(&attr);
    if (rc) return rc;
    rc=pthread_condattr_setclock(&attr,CLOCK_MONOTONIC);
    if (!rc) rc=pthread_cond_init(&aevix_async.update,&attr);
    aevix_pair_must(pthread_condattr_destroy(&attr));
    return rc;
#else
    return pthread_cond_init(&aevix_async.update,NULL);
#endif
}

#if defined(__linux__) || defined(__APPLE__)
static int aevix_pool_deadline(int32_t wait_ms, struct timespec* deadline) {
    if (clock_gettime(CLOCK_MONOTONIC,deadline)) return -1;
    long ns=deadline->tv_nsec+(long)(wait_ms%1000)*1000000L;
    time_t delta=(time_t)(wait_ms/1000)+(ns>=1000000000L);
    if (__builtin_add_overflow(deadline->tv_sec,delta,&deadline->tv_sec)) return -1;
    deadline->tv_nsec=ns%1000000000L;
    return 0;
}

static int aevix_pool_timed_wait(const struct timespec* deadline) {
#if defined(__APPLE__)
    /* Darwin exposes a relative condition wait. Recompute from the original
     * monotonic deadline after every wake; unrelated completions do not reset it. */
    struct timespec now, remaining;
    if (clock_gettime(CLOCK_MONOTONIC,&now)) return EINVAL;
    if (now.tv_sec>deadline->tv_sec ||
        (now.tv_sec==deadline->tv_sec && now.tv_nsec>=deadline->tv_nsec)) return ETIMEDOUT;
    remaining.tv_sec=deadline->tv_sec-now.tv_sec;
    remaining.tv_nsec=deadline->tv_nsec-now.tv_nsec;
    if (remaining.tv_nsec<0) {
        --remaining.tv_sec;
        remaining.tv_nsec+=1000000000L;
    }
    return pthread_cond_timedwait_relative_np(&aevix_async.update,&aevix_async.lock,&remaining);
#else
    return pthread_cond_timedwait(&aevix_async.update,&aevix_async.lock,deadline);
#endif
}
#endif

static void* aevix_pool_worker(void* unused) {
    (void)unused;
    aevix_pair_must(pthread_mutex_lock(&aevix_async.lock));
    for (;;) {
        struct aevix_async_slot* s=NULL;
        for (int i=0;i<aevix_async.capacity;++i) {
            struct aevix_async_slot* c=&aevix_async.slots[i];
            if (c->state==AEVIX_QUEUED && (!s || c->id<s->id)) s=c;
        }
        if (!s && aevix_async.closing) break;
        if (!s) {
            aevix_pair_must(pthread_cond_wait(&aevix_async.update,&aevix_async.lock));
            continue;
        }
        s->state=AEVIX_RUNNING;
        atomic_int *requested=&aevix_async.requested[s-aevix_async.slots];
        aevix_current_request=s->cooperative ? requested : NULL;
        int64_t (*fn)(int64_t)=s->fn;
        int64_t input=s->input;
        aevix_pair_must(pthread_mutex_unlock(&aevix_async.lock));
        int64_t result=fn(input);
        aevix_pair_must(pthread_mutex_lock(&aevix_async.lock));
        aevix_current_request=NULL;
        if (s->cooperative && atomic_load_explicit(requested,memory_order_relaxed)) {
            s->state=AEVIX_CANCELED;
        } else {
            s->result=result;
            s->state=AEVIX_DONE;
        }
        aevix_pair_must(pthread_cond_broadcast(&aevix_async.update));
    }
    aevix_pair_must(pthread_mutex_unlock(&aevix_async.lock));
    return NULL;
}
static void aevix_pool_shutdown(void) {
    aevix_pair_must(pthread_mutex_lock(&aevix_async.lock));
    aevix_async.closing=1;
    aevix_pair_must(pthread_cond_broadcast(&aevix_async.update));
    aevix_pair_must(pthread_mutex_unlock(&aevix_async.lock));
    while (aevix_async.used)
        aevix_pair_must(pthread_join(aevix_async.workers[--aevix_async.used],NULL));
    aevix_pair_must(pthread_cond_destroy(&aevix_async.update));
    aevix_pair_must(pthread_mutex_destroy(&aevix_async.lock));
    aevix_async.id=0;
}
static void aevix_pool_cleanup(void) {
    if (aevix_async.id) aevix_pool_shutdown();
}
#endif

int32_t __aevix_task_pool_open(int32_t workers, int32_t capacity) {
#if defined(_WIN32)
    (void)workers; (void)capacity; return -3;
#else
    if (workers<1 || workers>AEVIX_POOL_MAX_WORKERS || capacity<workers ||
        capacity>AEVIX_POOL_MAX_SLOTS) return -1;
    if (aevix_async.id) return -2;
    if (aevix_async.next == INT32_MAX) return -4;
    if (!aevix_async.registered) {
        if (atexit(aevix_pool_cleanup) != 0) return -4;
        aevix_async.registered=1;
    }
    if (pthread_mutex_init(&aevix_async.lock,NULL)) return -4;
    if (aevix_pool_init_update()) {
        aevix_pair_must(pthread_mutex_destroy(&aevix_async.lock));
        return -4;
    }
    aevix_async.capacity=capacity;
    aevix_async.closing=0;
    memset(aevix_async.slots,0,sizeof(aevix_async.slots));
    for (;aevix_async.used<workers;++aevix_async.used)
        if (pthread_create(&aevix_async.workers[aevix_async.used],NULL,aevix_pool_worker,NULL)) break;
    if (aevix_async.used!=workers) {
        aevix_pool_shutdown();
        return -4;
    }
    return aevix_async.id=++aevix_async.next;
#endif
}
static int32_t aevix_submit_scalar(int32_t pool, int64_t (*fn)(int64_t), int64_t input, int cooperative) {
#if defined(_WIN32)
    (void)pool; (void)fn; (void)input; (void)cooperative; return -3;
#else
    if (pool<=0 || pool!=aevix_async.id || !fn) return -2;
    if (aevix_async.next==INT32_MAX) return -4;
    aevix_pair_must(pthread_mutex_lock(&aevix_async.lock));
    int32_t id=0;
    for(int i=0;i<aevix_async.capacity;++i) {
        struct aevix_async_slot* s=&aevix_async.slots[i];
        if(s->state!=AEVIX_EMPTY) continue;
        id=++aevix_async.next;
        atomic_store_explicit(&aevix_async.requested[i],0,memory_order_relaxed);
        *s=(struct aevix_async_slot){ .id=id, .state=AEVIX_QUEUED, .cooperative=cooperative, .fn=fn, .input=input };
        aevix_pair_must(pthread_cond_broadcast(&aevix_async.update));
        break;
    }
    aevix_pair_must(pthread_mutex_unlock(&aevix_async.lock));
    return id;
#endif
}
int32_t __aevix_task_submit_i64(int32_t pool, int64_t (*fn)(int64_t), int64_t input) {
    return aevix_submit_scalar(pool,fn,input,0);
}
int32_t __aevix_task_submit_cooperative_i64(int32_t pool, int64_t (*fn)(int64_t), int64_t input) {
    return aevix_submit_scalar(pool,fn,input,1);
}
int32_t __aevix_task_cancel_pending(void) {
#if defined(_WIN32)
    return 0;
#else
    return aevix_current_request &&
           atomic_load_explicit(aevix_current_request,memory_order_relaxed);
#endif
}
static int32_t aevix_task_request(int32_t pool, int32_t job, int cooperative) {
#if defined(_WIN32)
    (void)pool; (void)job; (void)cooperative; return -3;
#else
    if (pool<=0 || pool!=aevix_async.id) return -2;
    aevix_pair_must(pthread_mutex_lock(&aevix_async.lock));
    struct aevix_async_slot* s=aevix_pool_find(job);
    int32_t result=s ? 0 : -2;
    if (s && s->state==AEVIX_QUEUED) {
        s->state=AEVIX_CANCELED;
        result=1;
        aevix_pair_must(pthread_cond_broadcast(&aevix_async.update));
    } else if (s && s->state==AEVIX_RUNNING && cooperative && s->cooperative) {
        atomic_store_explicit(&aevix_async.requested[s-aevix_async.slots],1,memory_order_relaxed);
        result=2;
    }
    aevix_pair_must(pthread_mutex_unlock(&aevix_async.lock));
    return result;
#endif
}
int32_t __aevix_task_cancel(int32_t pool, int32_t job) {
    return aevix_task_request(pool,job,0);
}
int32_t __aevix_task_request_cancel(int32_t pool, int32_t job) {
    return aevix_task_request(pool,job,1);
}
int32_t __aevix_task_take_i64(int32_t pool, int32_t job, int64_t* out) {
#if defined(_WIN32)
    (void)pool; (void)job; (void)out; return -3;
#else
    if (pool<=0 || pool!=aevix_async.id || !out) return -2;
    aevix_pair_must(pthread_mutex_lock(&aevix_async.lock));
    struct aevix_async_slot* s=aevix_pool_find(job);
    int32_t result=-2;
    if (s) {
        while(aevix_pool_pending(s))
            aevix_pair_must(pthread_cond_wait(&aevix_async.update,&aevix_async.lock));
        result=aevix_pool_collect(s,out);
    }
    aevix_pair_must(pthread_mutex_unlock(&aevix_async.lock));
    return result;
#endif
}
int32_t __aevix_task_wait_i64_for(int32_t pool, int32_t job, int32_t wait_ms, int64_t* out) {
#if !defined(__linux__) && !defined(__APPLE__)
    (void)pool; (void)job; (void)wait_ms; (void)out; return -3;
#else
    if (wait_ms<0 || wait_ms>AEVIX_POOL_MAX_WAIT_MS) return AEVIX_POOL_BAD_WAIT;
    if (pool<=0 || pool!=aevix_async.id || !out) return AEVIX_POOL_STALE;
    aevix_pair_must(pthread_mutex_lock(&aevix_async.lock));
    struct aevix_async_slot* s=aevix_pool_find(job);
    int32_t result=AEVIX_POOL_STALE;
    if (s) {
        if (!aevix_pool_pending(s)) {
            result=aevix_pool_collect(s,out);
        } else if (!wait_ms) {
            result=AEVIX_POOL_TIMEOUT;
        } else {
            struct timespec deadline;
            if (aevix_pool_deadline(wait_ms,&deadline)) {
                result=AEVIX_POOL_CLOCK_ERROR;
            } else {
                int rc;
                do {
                    rc=aevix_pool_timed_wait(&deadline);
                } while (!rc && aevix_pool_pending(s));
                /* A terminal job observed with the lock wins over a racing timeout. */
                if (!aevix_pool_pending(s)) result=aevix_pool_collect(s,out);
                else result=rc==ETIMEDOUT ? AEVIX_POOL_TIMEOUT : AEVIX_POOL_CLOCK_ERROR;
            }
        }
    }
    aevix_pair_must(pthread_mutex_unlock(&aevix_async.lock));
    return result;
#endif
}

int32_t __aevix_task_pool_close(int32_t pool) {
#if defined(_WIN32)
    (void)pool; return 0;
#else
    if (pool<=0 || pool!=aevix_async.id) return 0;
    aevix_pool_shutdown();
    return 1;
#endif
}
