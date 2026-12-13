#ifndef HD_BOUNTY_REGIONAL_H
#define HD_BOUNTY_REGIONAL_H
#include <stdint.h>

enum hd_bounty_region {
    HD_REGION_BROWNHAVEN = 0,
    HD_REGION_OCEANCREST = 1,
    HD_REGION_KISTA = 2,
    HD_REGION_COUNT = 3
};

struct hd_bounty_regional {
    uint32_t earned[HD_REGION_COUNT];
};

/* Stable catalog IDs from PR #30. Weekly contracts have no issuing region. */
static inline int hd_bounty_region_for(unsigned id)
{
    if (id >= 1U && id <= 6U) return (int)((id - 1U) / 2U);
    return -1;
}

/* Pure candidate transition. Only call within a validated claim transaction.
 * On failure output remains untouched; aliasing input and output is safe.
 * Global reputation is deliberately not modified here.
 */
static inline int hd_bounty_regional_claim(
    const struct hd_bounty_regional *before, unsigned id, uint32_t award,
    struct hd_bounty_regional *after)
{
    static const uint32_t rewards[9] = {1,1,1,2,2,3,5,6,5};
    struct hd_bounty_regional next;
    int region;
    if (!before || !after || id < 1U || id > 9U ||
        award != rewards[id - 1U]) return 0;
    next = *before;
    region = hd_bounty_region_for(id);
    if (region >= 0) {
        if (next.earned[region] > UINT32_MAX - award) return 0;
        next.earned[region] += award;
    }
    *after = next;
    return 1;
}
#endif
