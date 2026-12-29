#ifndef HD_REGION_POPULATION_H
#define HD_REGION_POPULATION_H
#include "region_spawn.h"
#include "region_clock_store.h"
/* Commissioning adapter: no direct native object or player-save access.
 * Engine calls these functions on its serialized world-update/death thread.
 * Host must count all live monsters/reservations, including legacy ones.
 * A failed atomic native attach MUST report whether every object is absent.
 * An uncertain native operation freezes this adapter until operator recovery. */
enum hd_population_result {
    HD_POP_IDLE=0, HD_POP_SPAWNED=1, HD_POP_RETRY=2, HD_POP_FROZEN=3
};
enum hd_attach_result { HD_ATTACH_ALL=1, HD_ATTACH_ABSENT=2, HD_ATTACH_UNCERTAIN=3 };
typedef struct {
    uint32_t template_id, rare_template_id;
    uint16_t room_id;
    hd_spawn_rule policy;
} hd_population_binding;
typedef struct {
    hd_spawn_clock clock;
    uint8_t frozen;
} hd_population_state;
typedef struct {
    void *context;
    int (*snapshot)(void *,const hd_population_binding *,hd_spawn_population *);
    /* Must construct the entire pack off-world, then attach atomically. Never
     * publish a partial pack; generation is zero for nonpersistent rules. */
    enum hd_attach_result (*attach)(void *,const hd_population_binding *,
                                    uint32_t template_id,uint8_t quantity,uint64_t generation);
} hd_population_host;
int hd_population_binding_valid(const hd_population_binding *b);
/* Must use actual native time and RNG. No automatic writes unless enabled
 * by the higher-level, verified private commissioning configuration. */
enum hd_population_result hd_population_tick(
    const hd_population_binding *b,hd_population_state *s,
    const hd_population_host *host,int dirfd,int enabled,uint64_t now,
    uint32_t pack_roll,uint32_t rare_roll,uint32_t interval_roll);
/* Legacy timer-only permanent/apex death gate; NEW reward-bearing regional
 * events must use prepare/confirm below. The host owns authoritative native identity and
 * the rest of the canonical death/reward transaction. This function commits
 * only the timer and returns 1 exactly once for a given generation.
 * It does not itself issue rewards and cannot recover a crash after commit. */
int hd_population_death_gate(const hd_population_binding *b,
    hd_population_state *s,int dirfd,uint64_t generation,uint64_t now,
    uint32_t interval_roll,int native_death_verified);
/* Prepare only on an authoritative new lethal event. On success, return
 * the exact persisted due value. Call the existing native reward authority
 * at most once; if the engine crashes or delivery is uncertain, PENDING
 * prevents a new spawn and retry/reroll is forbidden. */
int hd_population_death_prepare(const hd_population_binding *,hd_population_state *,
    int dirfd,uint64_t generation,uint64_t now,uint32_t interval_roll,
    int native_death_verified,uint64_t *due);
/* Receipt and absence must be established by native canonical recovery, not
 * a browser or guessed player data. No reward or save write in this function. */
int hd_population_death_confirm(const hd_population_binding *,hd_population_state *,
    int dirfd,uint64_t generation,uint64_t due,int exact_receipt_verified,
    int native_absence_verified);
#endif
