#ifndef HD_PERM_NATIVE_DELIVERY_H
#define HD_PERM_NATIVE_DELIVERY_H
#include "native_catalog.h"
#include "native_consumables.h"
#include "native_save.h"
#include "policy.h"

/* Original HollowDeep physical rewards, bound to the credited adventurer.
 * No new disk-layout fields. Temporary artifacts are session-only, without
 * a timed usage restriction. Their marker must NEVER enter any
 * native saved object or persistent vault. Only validated native adapters may
 * run this runtime, and only on the single engine thread. */
#define HD_REWARD_TAG_OFFSET 8
#define HD_REWARD_TAG_SIZE 40
#define HD_REWARD_NOT_MARKED (-1)
#define HD_REWARD_BAD_MARK (-2)
enum hd_reward_transaction { HD_REWARD_NO_COMMIT, HD_REWARD_COMMITTED, HD_REWARD_UNCERTAIN };
enum hd_reward_award_result { HD_REWARD_AWARD_NONE, HD_REWARD_AWARD_DELIVERED, HD_REWARD_AWARD_REFUSED, HD_REWARD_AWARD_UNCERTAIN };
enum hd_reward_slot_state { HD_REWARD_SLOT_EMPTY, HD_REWARD_SLOT_RESERVED, HD_REWARD_SLOT_ACTIVE, HD_REWARD_SLOT_BLOCKED };
typedef struct {
    enum hd_reward_slot_state state;
    uint64_t serial;
    object *item;
    creature *owner;
} hd_reward_slot;

typedef struct {
    /* Unbiased independent random input, returning UINT_MAX on failure. */
    unsigned (*roll)(unsigned,unsigned,void *);
    /* Apply native restrictive marks by exact owner. Must not modify existing
     * objects; called only on a detached fresh catalog object. */
    int (*bind)(object *,const creature *,void *);
    /* Check ordinary capacity / tree / owner and exactly one physical position.
     * Carry checks use native inventory + weight limits, not guessed limits. */
    int (*capacity)(const creature *,const object *,void *);
    int (*placement)(const creature *,const object *,void *);
    int (*eligible)(const creature *,enum hd_perm_consumable,int,void *);
    /* Native transaction owns item only on committed success, and must not
     * publish in-memory state until durable success. On UNCERTAIN it must
     * fence the player's further writes and commands, then safely reconcile
     * or reload. On NO_COMMIT, the detached object remains for caller to free. */
    enum hd_reward_transaction (*award_common)(creature *,object *,void *);
    /* Same durable transaction rules. Consume removes exact item only after
     * commit; return UNCERTAIN while fencing, without applying any effect. */
    enum hd_reward_transaction (*consume_common)(creature *,object *,void *);
    /* Attach a detached ephemeral reward to native inventory, or leave it
     * detached on NO_COMMIT. No save occurs. UNCERTAIN blocks the slot. */
    enum hd_reward_transaction (*attach_temporary)(creature *,object *,void *);
    /* Verify and remove exact item, including worn items and recalculation.
     * Return COMMITTED only if that object was physically destroyed. */
    enum hd_reward_transaction (*remove_temporary)(creature *,object *,void *);
    void (*notice)(creature *,enum hd_perm_catalog_kind,int expired,void *);
} hd_reward_ops;

typedef struct {
    hd_reward_slot slots[HD_PERM_ARTIFACT_COUNT];
    hd_reward_ops ops;
    void *context;
    uint64_t boot_epoch;
    unsigned initialized, busy;
} hd_reward_runtime;

int hd_reward_runtime_init(hd_reward_runtime *,const hd_reward_ops *,void *,uint64_t boot_epoch,int verified_clean_boot);
/* A marker is recognized via a reserved key AND a bounded versioned metadata
 * record. Prefix/record mismatch fails closed; normal objects are unaffected.
 * No public setter, player command, or name-based award fallback. */
int hd_reward_marker_kind(const object *,uint64_t *serial,uint64_t *epoch);
enum hd_perm_native_kind hd_reward_save_classify(const object *,void *);
int hd_reward_transfer_allowed(const object *);
int hd_reward_artifact_access(const hd_reward_runtime *,const creature *,const object *);
/* Only the already claimed, verified native lethal event may call this once.
 * Occupied artifact selection never redraws. No random calls on invalid actors. */
enum hd_reward_award_result hd_reward_deliver(hd_reward_runtime *,creature *);
enum hd_perm_use_result hd_reward_native_use(hd_reward_runtime *,creature *,object *,int exact_no_target);
/* Before owner logout/teardown; not on in-session death and exact native free hook.
 * No wall-clock expiry, usage timer, cooldown, or death expiry. The removal callback may
 * call destroyed() synchronously. Restart requires verified clean boot. */
void hd_reward_owner_end(hd_reward_runtime *,creature *);
void hd_reward_destroyed(hd_reward_runtime *,const object *);
#endif
