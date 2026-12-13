#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include "../extensions/hd_bounty_regional.h"
#include "../extensions/hd_bounty_regional_wire.h"
#include <string.h>

static void test_wire(void)
{
    struct hd_bounty_regional state = {{2,3,5}}, next = {{99,99,99}};
    char wire[65], bad[65];
    unsigned i;
    assert(hd_regional_decode(NULL, 0, 100, &next));
    assert(next.earned[0] == 0 && next.earned[1] == 0 && next.earned[2] == 0);
    assert(hd_regional_encode(&state, 10, wire, sizeof wire));
    assert(!strcmp(wire, "4844524700000001000000020000000300000005000000000000000000000000"));
    assert(hd_regional_decode(wire, 64, 10, &next));
    assert(!memcmp(&state, &next, sizeof state));
    assert(!hd_regional_decode(wire, 64, 9, &next));
    assert(!hd_regional_decode(wire, 63, 10, &next));
    assert(!hd_regional_decode(wire, 65, 10, &next));
    assert(!hd_regional_decode(NULL, 64, 10, &next));
    assert(!hd_regional_decode(wire, 0, 10, &next));
    assert(!hd_regional_encode(&state, 9, bad, sizeof bad));
    assert(!hd_regional_encode(&state, 10, bad, 64));
    for (i = 0; i < 64; ++i) {
        memcpy(bad, wire, sizeof bad);
        bad[i] = 'X';
        assert(!hd_regional_decode(bad, 64, 10, &next));
    }
    memcpy(bad, wire, sizeof bad); bad[15] = '2';
    assert(!hd_regional_decode(bad, 64, 10, &next));
    memcpy(bad, wire, sizeof bad); bad[63] = '1';
    assert(!hd_regional_decode(bad, 64, 10, &next));
    assert(!memcmp(&state, &next, sizeof state));
    state.earned[0] = UINT32_MAX;
    assert(!hd_regional_encode(&state, UINT32_MAX, bad, sizeof bad));
    state.earned[1] = state.earned[2] = 0;
    assert(hd_regional_encode(&state, UINT32_MAX, wire, sizeof wire));
    assert(hd_regional_decode(wire, 64, UINT32_MAX, &next));
    assert(next.earned[0] == UINT32_MAX);
}

int main(void)
{
    static const uint32_t awards[] = {1,1,1,2,2,3,5,6,5};
    struct hd_bounty_regional state = {{0,0,0}}, next;
    unsigned id, region;
    for (id = 1; id <= 9; ++id) {
        assert(hd_bounty_regional_claim(&state, id, awards[id-1], &next));
        for (region = 0; region < HD_REGION_COUNT; ++region)
            assert(next.earned[region] == state.earned[region] +
                (hd_bounty_region_for(id) == (int)region ? awards[id-1] : 0));
        state = next;
    }
    assert(state.earned[0] == 2 && state.earned[1] == 3 && state.earned[2] == 5);
    next = state;
    assert(!hd_bounty_regional_claim(&state, 0, 1, &next));
    assert(!hd_bounty_regional_claim(&state, 10, 1, &next));
    assert(!hd_bounty_regional_claim(&state, 1, 2, &next));
    assert(!hd_bounty_regional_claim(NULL, 1, 1, &next));
    assert(!hd_bounty_regional_claim(&state, 1, 1, NULL));
    assert(next.earned[0] == 2 && next.earned[1] == 3 && next.earned[2] == 5);
    state.earned[2] = UINT32_MAX - 2;
    assert(!hd_bounty_regional_claim(&state, 6, 3, &next));
    assert(next.earned[2] == 5);
    assert(hd_bounty_regional_claim(&state, 5, 2, &state));
    assert(state.earned[2] == UINT32_MAX);
    assert(!hd_bounty_regional_claim(&state, 5, 2, &state));
    assert(hd_bounty_regional_claim(&state, 7, 5, &state));
    assert(state.earned[2] == UINT32_MAX);
    test_wire();
    puts("PASS: regional mapping, weekly exclusion, invalid inputs, overflow and alias safety");
    return 0;
}
