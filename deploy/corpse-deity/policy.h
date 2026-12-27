#ifndef HD_CORPSE_DEITY_POLICY_H
#define HD_CORPSE_DEITY_POLICY_H
#include <stddef.h>
#include <stdint.h>

/* Native integration contract only. These are ephemeral timers for confirmed
 * monster remains/drops, not a new serialized creature or object field. */
#define HD_CORPSE_IDLE_SECONDS 60u
#define HD_MONSTER_LOOT_SECONDS 300u

enum hd_decay_kind { HD_DECAY_NONE, HD_MONSTER_CORPSE, HD_MONSTER_LOOT };
enum hd_decay_state { HD_DECAY_EMPTY, HD_DECAY_ACTIVE, HD_DECAY_CLAIMED,
                      HD_DECAY_RETIRED, HD_DECAY_BLOCKED };
enum hd_decay_action { HD_DECAY_NOT_DUE, HD_RELEASE_CORPSE, HD_REMOVE_LOOT };
enum hd_decay_outcome { HD_DECAY_COMMITTED, HD_DECAY_UNCHANGED, HD_DECAY_UNCERTAIN };

struct hd_decay_timer {
    uint64_t generation, deadline, observed;
    enum hd_decay_kind kind;
    enum hd_decay_state state;
};

/* Only call for an explicitly identified eligible monster corpse or monster
 * drop, after native creation/placement succeeds. A new timer is zeroed. */
int hd_decay_start(struct hd_decay_timer *t, uint64_t id, enum hd_decay_kind kind, uint64_t now);
/* Call only after a real, successful interaction with a surviving corpse.
 * Looking around, failed attempts and ground-item observation are not touches. */
int hd_decay_touch(struct hd_decay_timer *t, uint64_t id, uint64_t now);
/* Claim the due transition once. Manual release uses the identical claim,
 * before or after the deadline; never initiate a second native loot action. */
enum hd_decay_action hd_decay_poll(struct hd_decay_timer *t, uint64_t id, uint64_t now);
enum hd_decay_action hd_decay_manual_loot(struct hd_decay_timer *t, uint64_t id, uint64_t now);
/* UNCHANGED is only permitted when native mutation provably did not occur.
 * A partial or uncertain operation blocks automatic retry. */
int hd_decay_finish(struct hd_decay_timer *t, uint64_t id, enum hd_decay_outcome outcome);
/* Cancel only after a successful pickup, consumption, removal, or other
 * native ownership transition. A claimed action must finish instead. */
int hd_decay_cancel(struct hd_decay_timer *t, uint64_t id);

/* The caller supplies the reviewed native registry (never invented IDs).
 * Assignment eligibility and sacrifice eligibility are separate properties. */
struct hd_deity_entry {
    unsigned id;
    const char *name;
    unsigned assignable, sacrifice_enabled;
};
int hd_deity_catalog_valid(const struct hd_deity_entry *entries, size_t count, unsigned max_id);
size_t hd_deity_assignable_ids(const struct hd_deity_entry *entries, size_t count, unsigned max_id,
                              unsigned *ids, size_t capacity);
/* Nonzero gap count blocks commissioning until reviewed. */
size_t hd_deity_sacrifice_gaps(const struct hd_deity_entry *entries, size_t count, unsigned max_id);
int hd_deity_assignment_ok(const struct hd_deity_entry *entries, size_t count, unsigned max_id,
                           unsigned id, int staff_authorized, int target_verified);
int hd_deity_sacrifice_ok(const struct hd_deity_entry *entries, size_t count, unsigned max_id,
                          unsigned assigned_id, int assignment_verified,
                          int same_room_eligible_corpse, int corpse_claimed);
#endif
