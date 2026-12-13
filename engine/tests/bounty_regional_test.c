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

#include "regional-validator.inc"
#include "../extensions/hd_bounty_regional_prepare.inc"

static void test_prepare(void)
{
    static const uint32_t reward[] = {1,1,1,2,2,3,5,6,5};
    struct hd_regional_snapshot saved = {0}, stale, next, unchanged;
    struct hd_bounty_record proposed;
    unsigned i, j;
    for (i = 0; i < 9; ++i) {
        memset(&saved, 0, sizeof saved);
        saved.global.revision = 10;
        saved.global.active_id = i + 1;
        saved.global.active_cycle = 1;
        saved.global.progress = bounty_required[i];
        proposed = saved.global;
        proposed.revision++;
        proposed.completed = proposed.history_count = 1;
        proposed.reputation = reward[i];
        proposed.last_claim[i] = proposed.history_day[0] = 1;
        proposed.history_id[0] = i + 1;
        proposed.active_id = proposed.active_cycle = proposed.progress = 0;
        assert(hd_regional_prepare(&saved, &saved, &proposed, 1, 1, &next));
        assert(next.present == (i < 6));
        for (j = 0; j < 3; ++j)
            assert(next.regional.earned[j] == (j == i / 2 ? reward[i] : 0));
        unchanged = next;
        assert(!hd_regional_prepare(&saved, &next, &proposed, 1, 1, &next));
        assert(!memcmp(&next, &unchanged, sizeof next));
        assert(!hd_regional_prepare(&next, &next, &proposed, 1, 1, &next));
        proposed.reputation++;
        assert(!hd_regional_prepare(&saved, &saved, &proposed, 1, 1, &next));
        assert(!memcmp(&next, &unchanged, sizeof next));
    }
    /* Start with a weekly payout and no regional receipt. */
    saved = next;
    proposed = saved.global;
    proposed.revision++;
    proposed.active_id = 4;
    proposed.active_cycle = 2;
    stale = saved;
    stale.present = 1;
    assert(!hd_regional_prepare(&stale, &saved, &proposed, 0, 0, &next));
    assert(hd_regional_prepare(&saved, &saved, &proposed, 0, 0, &saved));
    assert(!saved.present);
    saved.present = 1;
    saved.regional.earned[2] = 2;
    proposed.revision++;
    proposed.progress++;
    stale = saved;
    stale.regional.earned[2]--;
    assert(!hd_regional_prepare(&stale, &saved, &proposed, 0, 0, &next));
    assert(hd_regional_prepare(&saved, &saved, &proposed, 0, 0, &saved));
    proposed.revision++;
    proposed.active_id = proposed.active_cycle = proposed.progress = 0;
    assert(hd_regional_prepare(&saved, &saved, &proposed, 0, 0, &saved));
    assert(saved.present && saved.regional.earned[2] == 2);
    puts("PASS: locked snapshot conflicts, repeated claims, exact reputation and non-claim preservation");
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
    test_prepare();
    puts("PASS: regional mapping, weekly exclusion, invalid inputs, overflow and alias safety");
    return 0;
}
