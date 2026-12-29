#ifndef HD_ACCOUNT_BOUNTY_PROJECTION_H
#define HD_ACCOUNT_BOUNTY_PROJECTION_H
#include "hollowdeep_bounty.h"
/* Bounded self-only projection for the account-map native adapter.
 * Never export raw receipts, contract templates, cycles, history or saves. */
struct hd_bounty_profile {
    uint32_t completed, reputation, active_id, progress, required;
    char rank[16], title[80];
    uint32_t standing[HD_REGION_COUNT], redeemed;
};
/* Display-only ranks: the two existing reward thresholds are unchanged.
 * Never use the rank label as a grant authority. */
static inline unsigned hd_faction_rank(uint32_t points)
{
    return points >= 100U ? 5U : points >= 50U ? 4U : points >= 20U ? 3U :
           points >= 10U ? 2U : points >= 1U ? 1U : 0U;
}
static inline const char *hd_faction_rank_name(uint32_t points)
{
    static const char *const names[] = {"Visitor", "Recognized", "Trusted", "Honored", "Venerated", "Paragon"};
    return names[hd_faction_rank(points)];
}
static inline uint32_t hd_faction_next(uint32_t points)
{
    static const uint32_t thresholds[] = {1U, 10U, 20U, 50U, 100U, 0U};
    return thresholds[hd_faction_rank(points)];
}
/* Narrow, additive public snapshot. Older native ledgers may have global
 * reputation without local points; never infer regional values. */
static inline int hd_faction_valid(uint32_t total, const uint32_t points[HD_REGION_COUNT],
                                   uint32_t redeemed)
{
    unsigned i;
    uint64_t sum = 0;
    if (!points || redeemed > 63U) return 0;
    for (i = 0; i < HD_REGION_COUNT; ++i) sum += points[i];
    if (sum > total) return 0;
    for (i = 0; i < 6U; ++i)
        if ((redeemed & (1U << i)) && points[i / 2U] < hd_service_catalog()[i].points)
            return 0;
    return 1;
}
#ifdef HD_CHARACTER_BOUNTIES
int hd_bounty_profile_read(struct creature *player, struct hd_bounty_profile *out);
#endif


#endif
