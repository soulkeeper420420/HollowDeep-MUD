/* Include after bounty_transition. The caller holds the player lock and
 * supplies both records from one snapshot. No receipt ID or disk writes here. */
#include "hd_bounty_regional_wire.h"

struct hd_regional_snapshot {
    struct hd_bounty_record global;
    struct hd_bounty_regional regional;
    int present;
};

static int hd_regional_prepare(const struct hd_regional_snapshot *expected,
                               const struct hd_regional_snapshot *locked,
                               const struct hd_bounty_record *proposed,
                               long gold, long xp,
                               struct hd_regional_snapshot *out)
{
    struct hd_regional_snapshot next;
    unsigned i;
    if (!expected || !locked || !proposed || !out ||
        !hd_bounty_record_valid(&locked->global) ||
        !hd_bounty_record_valid(proposed) ||
        !bounty_same(&expected->global, &locked->global) ||
        expected->present != locked->present ||
        (locked->present != 0 && locked->present != 1) ||
        !hd_regional_totals_valid(&locked->regional, locked->global.reputation))
        return 0;
    for (i = 0; i < HD_REGION_COUNT; ++i)
        if (expected->regional.earned[i] != locked->regional.earned[i] ||
            (!locked->present && locked->regional.earned[i])) return 0;

    if (!bounty_transition(&locked->global, proposed, gold, xp)) return 0;
    next = *locked;
    next.global = *proposed;
    if (proposed->completed != locked->global.completed) {
        unsigned id = locked->global.active_id;
        uint32_t delta = proposed->reputation - locked->global.reputation;
        if (!hd_bounty_regional_claim(&locked->regional, id, delta, &next.regional))
            return 0;
        if (hd_bounty_region_for(id) >= 0) next.present = 1;
    }
    *out = next;
    return 1;
}
