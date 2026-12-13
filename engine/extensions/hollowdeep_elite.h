/* Native regional elites. No serialized creature/object fields are added. */
#ifndef HOLLOWDEEP_ELITE_H
#define HOLLOWDEEP_ELITE_H

#define HD_ELITE_COUNT 3U
#define HD_ELITE_COMMAND 251
#define HD_ELITE_DROP_PERCENT 10
#define HD_ELITE_WINDUP_SECONDS 3L

struct creature;
struct object;
struct room;
struct cmd;

/* Read-only regional field notes. No live population, timer or loot lookup. */
int hd_elites(struct creature *player, struct cmd *command);

/* Natural permanent spawn boundary only. Generic template loads, staff
 * summons and pets must not call this. Identity is checked against the fixed
 * room, its unique permanent slot and the authoritative template. */
void hd_elite_spawn(struct creature *monster, int template_id);
void hd_elite_restore_room(struct room *location);
void hd_elite_forget(struct creature *monster);

/* Call before del_ply_rom detaches a character, including flee/logout/death.
 * This prevents leaving and re-entering between ticks retaining a lunge. */
void hd_elite_depart(struct creature *player);

/* Call only when a native monster combat turn has a valid chosen target,
 * before its hit/spell roll. Returns 1 when telegraphing consumes that turn.
 * Retargeting, leaving and room restoration cancel any pending lunge. */
int hd_elite_before_attack(struct creature *monster, struct creature *target,
                           long now);

/* Ordinary monster melee only, before existing ward/artifact mitigation.
 * Call within the turn prepared by before_attack. A missed armed lunge is
 * discarded at the next turn and cannot carry into a later hit. */
int hd_elite_outgoing(struct creature *monster, struct creature *target,
                      int damage, long now);

/* Ordinary physical attack only, before displayed damage, HP subtraction
 * and add_enm_dmg. Spell damage is deliberately outside this defense. */
int hd_elite_physical(struct creature *monster, struct creature *attacker,
                      int damage);

/* Native die() boundary only, after its existing death gates. Instant kills
 * may arrive with positive HP; normalize only a validated named elite origin. */
void hd_elite_prepare_death(struct creature *monster);

/* Read-only guard before native RNG and allocation. False includes ordinary
 * creatures, ineligible contributors and deaths with an already-made decision. */
int hd_elite_drop_ready(struct creature *monster, struct creature *contributor);

/* One native loot decision per natural death. Supply a living mortal XP
 * contributor in the room, roll 1..100 and an output object. Invalid callers
 * do not consume a decision, so a caller may scan actual XP contributors.
 * Both success and a valid no-drop roll consume it. On 1, add a separately
 * allocated copy to the dying monster's inventory before normal corpse loot.
 * On 0, output is untouched. The drop follows ordinary shared world-loot
 * semantics; this is not a personal reward or a durable claim ledger. */
int hd_elite_drop(struct creature *monster, struct creature *contributor,
                  int roll, struct object *out);

/* Read-only recognition for native identify output and integration tests.
 * Returns -1 for an ordinary or modified object, otherwise catalogue index. */
int hd_elite_item_kind(const struct object *item);

#endif
