#ifndef HD_REGION_CUSTODY_H
#define HD_REGION_CUSTODY_H
#include "region_escrow.h"
/* One immutable terminal disposition intent per canonical escrow slot.
 * Host must validate p came from exact authority, hold native single-owner
 * serialization and fence source/actor across uncertain operations.
 * Callbacks are read-only/non-reentrant and must not take the receipt,
 * custody or escrow locks. Do not call this from an untrusted command. */
#define HD_CUSTODY_SLOTS_MAX 64u
enum hd_custody_action { HD_CUSTODY_PICKUP=1, HD_CUSTODY_DISCARD=2 };
enum hd_custody_state { HD_CUSTODY_PENDING=1, HD_CUSTODY_SETTLED=2 };
typedef struct {
    uint32_t slot,action;
    unsigned char item[32],actor[16],before[32],after[32];
} hd_custody_intent;
typedef struct {
    void *ctx;
    /* Verify native slot membership in exact payload, existing source custody,
     * eligibility, and canonical actor before/after. For discard prove actual
     * native expiry policy. Never accept client-selected record identities. */
    int (*source)(void *,const hd_death_plan *,const hd_custody_intent *,const unsigned char *,size_t);
    /* Verify exact item/coin transfer receipt INSIDE atomic native player
     * save (or authoritative native discard) AND source absence. */
    int (*terminal)(void *,const hd_death_plan *,const hd_custody_intent *,const unsigned char *,size_t);
} hd_custody_authority;
/* OK = intent durable; NOT payout permission. EXISTS/UNCERTAIN never authorize
 * another copy or reassignment. Missing/corrupt/uncertain records fence. */
int hd_custody_prepare(int dir,const hd_death_plan *,const hd_custody_intent *,
    const hd_custody_authority *,hd_escrow_hash);
/* Read exact intent from disk. Settled only reports marker presence,
 * NOT independent proof of actual native receipt or source absence. */
int hd_custody_read(int dir,const hd_death_plan *,uint32_t slot,
    hd_custody_intent *,unsigned *state);
/* Only exact durable terminal proof commits immutable settlement. Never
 * materializes, transfers or discards native items; recovery reads proof
 * again and may settle, but may not blindly replay an ambiguous transfer. */
int hd_custody_confirm(int dir,const hd_death_plan *,uint32_t slot,
    const hd_custody_authority *,hd_escrow_hash);
#endif
