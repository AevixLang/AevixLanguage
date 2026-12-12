#include "aevix_entropy.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    uint8_t guarded[515];
    memset(guarded, 0xa5, sizeof(guarded));
    assert(aevix_entropy_fill(guarded + 1, 513) == AEVIX_ENTROPY_OK);
    assert(guarded[0] == 0xa5 && guarded[514] == 0xa5);
    aevix_entropy_clear(guarded + 1, 513);
    for (size_t i = 1; i <= 513; i++) assert(guarded[i] == 0);
    puts("OS getentropy smoke OK");
    return 0;
}
