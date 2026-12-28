#ifndef HD_PERM_NATIVE_ORIGIN_H
#define HD_PERM_NATIVE_ORIGIN_H
#include "native_types.h"
#include "policy.h"
/* A caller-owned registry in the single authoritative realm. Its capacity
 * is set during startup; exhaustion disables bonus eligibility, never
 * ordinary spawns or rewards. Only reviewed native spawn/destruction hooks
 * may register or retire records. All calls under the engine lock. */
typedef struct {
    uintptr_t instance;
    uint64_t generation;
    int room_id, template_id, slot;
    unsigned claimed;
} hd_perm_origin_record;
typedef struct {
    hd_perm_origin_record *records;
    unsigned capacity;
    uint64_t next_generation;
} hd_perm_origin_registry;
typedef struct {
    uintptr_t instance;
    uint64_t generation;
} hd_perm_origin_id;
typedef unsigned (*hd_perm_random)(unsigned low,unsigned high,void *ctx);
typedef struct { int eligible; enum hd_perm_bonus bonus; unsigned artifact_choice; } hd_perm_death_result;
#define HD_PERM_ORIGIN_MAX 16384u
/* Registry must be zero-initialized, and may be initialized only once. */
int hd_perm_origin_init(hd_perm_origin_registry *,hd_perm_origin_record *,unsigned capacity);
/* trusted_origin means the reviewed native perm-spawn hook has verified
 * the actual allocated template and exact slot, not just MPERMT or name. */
int hd_perm_origin_register(hd_perm_origin_registry *,const room *,const creature *,
                            int slot,int template_id,int trusted_origin,hd_perm_origin_id *);
/* Once-only terminal event while the exact instance and room are still
 * linked. Eligibility facts come from the native damage/credit hook, never
 * the command parser. Closes even an ineligible verified terminal event.
 * RNG called only after the final eligible death claim is consumed. */
hd_perm_death_result hd_perm_origin_death(hd_perm_origin_registry *,hd_perm_origin_id,
    const room *,const creature *,const creature *,int verified_terminal,
    int ordinary_combat,int credited_adventurer,int excluded_actor,
    unsigned available_mask,hd_perm_random,void *);
/* Verified lifecycle hook after exact instance removed/destroyed. Stale
 * callbacks cannot remove a new registration at a reused address. */
int hd_perm_origin_retire(hd_perm_origin_registry *,hd_perm_origin_id,int verified_removed);
#endif
