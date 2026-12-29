#ifndef HD_REGION_SPAWN_H
#define HD_REGION_SPAWN_H
#include <stdint.h>
/* Engine-independent native policy. The caller supplies CURRENT native
 * populations including existing natives and reservations. No world or player
 * record changes, no loot loading, no sockets, no global RNG. */
enum hd_population_kind {
    HD_LOCAL=1, HD_WANDERING, HD_ELITE_PACK, HD_PERMANENT, HD_APEX
};
typedef struct {
    uint32_t rule_id;         /* stable rule identity, NOT template ID */
    uint32_t seconds_min, seconds_max;
    uint16_t room_cap, zone_cap, rule_cap;
    uint8_t pack_min, pack_max, kind, rare_permyriad;
} hd_spawn_rule;
typedef struct {
    uint32_t rule_id;
    uint64_t not_before;     /* durable absolute UTC for permanent/apex */
} hd_spawn_clock;
typedef struct {
    uint16_t players, room_live, zone_live, rule_live;
    uint8_t safe, valid;      /* valid only from authoritative engine snapshot */
} hd_spawn_population;
typedef struct { uint8_t quantity, rare; } hd_spawn_decision;
int hd_spawn_rule_valid(const hd_spawn_rule *r);
/* Does not mutate clocks. Roll from the native RNG (0 <= roll < 10000).
 * An adapter must serialize snapshot -> decision -> native creation. */
hd_spawn_decision hd_spawn_due(const hd_spawn_rule *r, const hd_spawn_clock *c,
                          const hd_spawn_population *p, uint64_t now,
                          uint32_t pack_roll, uint32_t rare_roll);
/* Call after successful spawn for normal mobs or confirmed death/removal
 * for permanent/apex. Durable commit required before publishing rewards. */
int hd_spawn_advance(const hd_spawn_rule *r, hd_spawn_clock *c,
                     uint64_t now, uint32_t interval_roll);
#endif
