#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include "../extensions/hd_bounty_regional.h"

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
    puts("PASS: regional mapping, weekly exclusion, invalid inputs, overflow and alias safety");
    return 0;
}
