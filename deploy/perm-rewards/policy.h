#ifndef HD_PERM_REWARDS_H
#define HD_PERM_REWARDS_H
#include <stdint.h>

/* Prototype probabilities in basis points, not verified Atlas rates. */
#define HD_PERM_ROLL_MAX 10000u
#define HD_PERM_ARTIFACT_BP 25u
#define HD_PERM_FIREWORK_BP 300u
#define HD_PERM_CANDY_BP 500u
#define HD_PERM_ARTIFACT_COUNT 3u
enum hd_perm_bonus { HD_PERM_NONE, HD_PERM_ARTIFACT, HD_PERM_FIREWORK, HD_PERM_CANDY };
typedef struct {
    unsigned true_permanent, registered_origin, fresh_death, same_room,
        credited_adventurer, ordinary_combat, excluded_actor;
} hd_perm_kill;
/* Caller must establish and claim actual native death generation once.
 * This function does not roll RNG, issue an item, or mark a kill consumed.
 * One exclusive result per eligible death; occupied selected artifact means
 * no bonus, never redraw another item or repeat the roll. */
enum hd_perm_bonus hd_perm_roll(const hd_perm_kill *kill,unsigned roll,
                               unsigned artifact_choice,unsigned available_mask);

enum hd_perm_state { HD_PERM_IDLE=0,HD_PERM_CORPSE,HD_PERM_GROUND,
                     HD_PERM_HELD,HD_PERM_BLOCKED };
typedef struct {
    uint64_t epoch, serial, owner, generation;
    uint32_t kind;
    enum hd_perm_state state;
} hd_perm_lease;
typedef struct { uint64_t epoch,serial; uint32_t kind; } hd_perm_id;
typedef struct { hd_perm_lease slots[HD_PERM_ARTIFACT_COUNT]; } hd_perm_registry;
enum hd_perm_action { HD_PERM_EQUIP,HD_PERM_UNEQUIP,HD_PERM_USE,
    HD_PERM_DROP,HD_PERM_GIVE,HD_PERM_SELL,HD_PERM_TRADE,HD_PERM_STORE,
    HD_PERM_SAVE,HD_PERM_SACRIFICE,HD_PERM_SALVAGE,HD_PERM_ENCHANT,
    HD_PERM_REPAIR,HD_PERM_STEAL };
enum hd_perm_removal { HD_PERM_REMOVED,HD_PERM_NOT_REMOVED,HD_PERM_UNCERTAIN };

/* One authoritative realm-wide registry, never one registry per player. */
int hd_perm_registry_init(hd_perm_registry *registry,uint64_t epoch,int verified_no_saved_copies);
int hd_perm_registry_valid(const hd_perm_registry *registry);
unsigned hd_perm_available_mask(const hd_perm_registry *registry);
int hd_perm_registry_reserve(hd_perm_registry *registry,hd_perm_id id);
int hd_perm_registry_new_epoch(hd_perm_registry *registry,uint64_t epoch,int verified_no_saved_copies);

int hd_perm_valid(const hd_perm_lease *s);
int hd_perm_reserve(hd_perm_lease *s,hd_perm_id id);
int hd_perm_release(hd_perm_lease *s,hd_perm_id id);
int hd_perm_pickup(hd_perm_lease *s,hd_perm_id id,uint64_t owner,uint64_t generation);
int hd_perm_allowed(const hd_perm_lease *s,hd_perm_id id,uint64_t owner,
                    uint64_t generation,enum hd_perm_action action);
/* Native adapter removes exact corpse/floor/held instance BEFORE releasing
 * its slot. A rejected or uncertain removal must never free the lease.
 * For logout/death require matching actor/generation for held items; all
 * other retirement events use the exact corpse/floor id and zero actor. */
int hd_perm_retire(hd_perm_lease *s,hd_perm_id id,uint64_t owner,uint64_t generation,
                   enum hd_perm_removal outcome);
/* Restart only after proving NO source of persisted session artifacts can
 * load into this fresh boot. Never reuse the previous boot epoch. */
int hd_perm_new_epoch(hd_perm_lease *s,uint64_t epoch,int verified_no_saved_copies);

#endif
