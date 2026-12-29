#ifndef HD_REGION_PLAYER_RECEIPT_H
#define HD_REGION_PLAYER_RECEIPT_H
#include "region_receipt.h"
/* Commissioning-only native-tail envelope. The entire legacy trailer is
 * opaque to this codec; the original native decoder must still validate it.
 * No receipt is authoritative until the native save store atomically commits
 * the exact complete player snapshot and this book in the same replacement.
 * No player data or native codec integration is included. */
#define HD_PLAYER_REGIONAL_MAX 128u
#define HD_PLAYER_REGIONAL_ROW 156u
#define HD_PLAYER_REGIONAL_OVERHEAD (16u+HD_PLAYER_REGIONAL_MAX*HD_PLAYER_REGIONAL_ROW+4u)
typedef struct {
    uint32_t rule,template_id,room_id;
    uint64_t generation,due;
    unsigned char plan_id[32];
    hd_death_recipient reward;
} hd_player_regional_entry;
typedef struct {
    size_t count;
    hd_player_regional_entry entries[HD_PLAYER_REGIONAL_MAX];
} hd_player_regional_book;
enum hd_player_regional_status {
    HD_PLAYER_REGIONAL_OK=0, HD_PLAYER_REGIONAL_EXISTS=1,
    HD_PLAYER_REGIONAL_BLOCKED=2, HD_PLAYER_REGIONAL_CONFLICT=3,
    HD_PLAYER_REGIONAL_FULL=4, HD_PLAYER_REGIONAL_INVALID=5
};
int hd_player_regional_valid(const hd_player_regional_book *);
/* 1 exact stored entry, 0 absent, -1 conflict/invalid. This is only the
 * structural receipt lookup; caller proves it came from authoritative save. */
int hd_player_regional_lookup(const hd_player_regional_book *,const hd_death_plan *,const hd_death_recipient *);
/* Add exactly one prior-generation-bounded receipt to a staged native snapshot.
 * Exact duplicate returns EXISTS, never payout authority. Replacing old
 * per-rule receipt requires exact old manifest membership and a strictly later
 * PENDING generation. This is sound ONLY when every reward-bearing native
 * claim uses the guarded regional claim and host serializes all operations.
 * No generation may be discarded outside that verified sequence. Stage OK
 * changes only an in-memory candidate; it is NEVER delivery authorization.
 * In particular, an uncertain/EXISTS plan prepare cannot be turned into
 * a fresh award by calling this helper. Native recovery must independently
 * reconcile authoritative prior effects before any new commit. */
int hd_player_regional_stage(int dirfd,hd_player_regional_book *,const hd_death_plan *,const hd_death_recipient *);
/* Legacy bytes may overlap destination (book and length outputs must not). With zero new
 * entries, writes legacy bytes unchanged, no envelope. On failure, no output or
 * length changes. Caller must enforce exact native save length limits too. */
int hd_player_regional_encode(const unsigned char *legacy,size_t legacy_n,
    const hd_player_regional_book *,unsigned char *out,size_t cap,size_t *used);
/* Returns 0 on success (including untouched legacy), -1 malformed. Legacy
 * view is borrowed from input, must be parsed by original native decoder.
 * No output arguments are changed on failure. Old readers must reject the
 * new envelope, verified separately against the actual native codec. */
int hd_player_regional_decode(const unsigned char *raw,size_t n,
    const unsigned char **legacy,size_t *legacy_n,hd_player_regional_book *);
#endif
