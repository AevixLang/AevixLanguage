#if defined(__linux__) && !defined(_POSIX_C_SOURCE)
#define _POSIX_C_SOURCE 200809L
#endif
#include <assert.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "aevix_task_pair.inc"
#include "aevix_scalar_pool.inc"

static pthread_mutex_t gate=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t update=PTHREAD_COND_INITIALIZER;
static int entered, release, observed;

static int64_t worker(int64_t value) {
    assert(!__aevix_task_cancel_pending());
    assert(!pthread_mutex_lock(&gate));
    ++entered;
    assert(!pthread_cond_broadcast(&update));
    while (!release) assert(!pthread_cond_wait(&update,&gate));
    assert(!pthread_mutex_unlock(&gate));
    observed=__aevix_task_cancel_pending();
    return value+1;
}
static int64_t next(int64_t value) {
    assert(!__aevix_task_cancel_pending());
    return value+2;
}
int main(void) {
    for (int repeat=0;repeat<256;++repeat) {
        entered=release=observed=0;
        int32_t p=__aevix_task_pool_open(1,2);
        assert(p>0);
        const int coop=(repeat%2)==0;
        const int32_t running=coop ? __aevix_task_submit_cooperative_i64(p,worker,41)
                                   : __aevix_task_submit_i64(p,worker,41);
        assert(running>0);
        assert(!pthread_mutex_lock(&gate));
        while (!entered) assert(!pthread_cond_wait(&update,&gate));
        assert(!pthread_mutex_unlock(&gate));
        const int32_t queued=__aevix_task_submit_cooperative_i64(p,next,1);
        assert(queued>0);
        assert(__aevix_task_cancel(p,running)==0);
        assert(__aevix_task_request_cancel(p,queued)==1);
        assert(__aevix_task_request_cancel(p,queued)==0);
        int64_t out=-99;
        assert(__aevix_task_wait_i64_for(p,queued,0,&out)==AEVIX_POOL_CANCELED && out==-99);
        assert(__aevix_task_request_cancel(p,queued)==-2);
        assert(__aevix_task_request_cancel(p,running)==(coop ? 2 : 0));
        assert(__aevix_task_wait_i64_for(p,running,1,&out)==AEVIX_POOL_TIMEOUT && out==-99);
        assert(!__aevix_task_cancel_pending());
        assert(!pthread_mutex_lock(&gate));
        release=1;
        assert(!pthread_cond_broadcast(&update));
        assert(!pthread_mutex_unlock(&gate));
        assert(__aevix_task_take_i64(p,running,&out)==(coop ? 1 : 0));
        assert(out==(coop ? -99 : 42) && observed==coop);
        assert(__aevix_task_request_cancel(p,running)==-2);
        const int32_t newer=__aevix_task_submit_cooperative_i64(p,next,1);
        assert(newer>queued && __aevix_task_take_i64(p,newer,&out)==0 && out==3);
        assert(__aevix_task_pool_close(p)==1);
    }
    puts("256 scopes: queued cancel, running request, timed observation, stale IDs, reuse and clean join");
}
