#ifndef HD_CORPSE_TARGETS_H
#define HD_CORPSE_TARGETS_H
#include <stddef.h>
#include <stdint.h>

#define HD_CORPSE_TARGET_MAX 256u
#define HD_CORPSE_TOKEN_MAX 31u

/* Snapshot of native corpse IDs, visibility and verified monster origin.
 * Include visible protected/player corpses in the snapshot to reject ambiguous
 * targets; never mark them eligible. Never accept these fields from a client.
 * Private adapter supplies the original creature display name and keys, not
 * a mutable room string or a player-provided object name. */
typedef struct {
    uint64_t id;
    unsigned visible, monster_corpse, eligible;
    char origin_name[80];
    char keys[3][20];
} hd_corpse_target;

enum hd_corpse_target_result {
    HD_CORPSE_BAD_INPUT = 0, HD_CORPSE_LEGACY, HD_CORPSE_NO_MATCH,
    HD_CORPSE_AMBIGUOUS, HD_CORPSE_PROTECTED, HD_CORPSE_SELECTED
};

/* New one-token fallback only. Exact 'corpse' and numeric IDs must remain
 * with native legacy dispatch; never retry an already failed mutation.
 * A unique exact word takes precedence over prefix matches; generic corpse
 * abbreviations are reserved and require one visible corpse. The output ID
 * changes only on success. Snapshot must be complete and room-local. */
int hd_corpse_resolve_shortcut(const hd_corpse_target *entries,size_t count,
                               const char *token,uint64_t *id_out);
/* Multi-monster corpse summary only. Return 1 for completed summary, 0 for
 * singular/empty or invalid input/capacity; never alter output on failure.
 * Existing direct single ID and player-corpse display are outside scope. */
int hd_corpse_compact_summary(const hd_corpse_target *entries,size_t count,
                               char *out,size_t capacity);
#endif
