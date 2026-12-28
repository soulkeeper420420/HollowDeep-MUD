#ifndef HD_ACCOUNT_BOUNTY_PROJECTION_H
#define HD_ACCOUNT_BOUNTY_PROJECTION_H
#include "hollowdeep_bounty.h"
/* Bounded self-only projection for the account-map native adapter.
 * Never export raw receipts, contract templates, cycles, history or saves. */
struct hd_bounty_profile {
    uint32_t completed, reputation, active_id, progress, required;
    char rank[16], title[80];
};
#ifdef HD_CHARACTER_BOUNTIES
int hd_bounty_profile_read(struct creature *player, struct hd_bounty_profile *out);
#endif


#endif
