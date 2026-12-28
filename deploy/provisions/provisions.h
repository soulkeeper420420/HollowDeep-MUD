#ifndef HD_PROVISIONS_H
#define HD_PROVISIONS_H
#include <stdint.h>
#define HD_PROVISION_FOOD_MAX 7200U
#define HD_PROVISION_WATER_MAX 5400U
#define HD_PROVISION_TICK_MAX 300U
#define HD_PROVISION_GRACE 900U
#define HD_GATHER_COOLDOWN 180U
enum hd_provision_kind {HD_PROVISION_MATERIAL=0,HD_PROVISION_FOOD=1,HD_PROVISION_WATER=2};
enum hd_provision_level {HD_PROVISION_OK,HD_PROVISION_LOW,HD_PROVISION_EMPTY,HD_PROVISION_CRITICAL};
typedef struct hd_provision_state {
    uint64_t revision;
    unsigned food,water,food_empty,water_empty,gather_wait;
} hd_provision_state;
typedef struct hd_provision_effect {
    enum hd_provision_level hunger,thirst;
    unsigned hp_regen_percent,mp_regen_percent;
    unsigned critical; /* apply gradual damage only from authoritative online ticks */
} hd_provision_effect;
void hd_provision_init(hd_provision_state *);
int hd_provision_valid(const hd_provision_state *);
int hd_provision_advance(hd_provision_state *,unsigned online_seconds);
/* A supply pack changes inventory in the same snapshot, not food/water. */
int hd_provision_pack(hd_provision_state *);
/* One shared, persisted online gathering cooldown; recipe conversion uses pack. */
int hd_provision_gather(hd_provision_state *);
int hd_provision_consume(hd_provision_state *,enum hd_provision_kind,unsigned restore_seconds);
int hd_provision_effects(const hd_provision_state *,hd_provision_effect *);
#define HD_PROVISION_STATUS_LINE 80U
/* Format exact committed reserve and status. Output remains empty when the
 * supplied values/level are inconsistent with the authoritative policy. */
int hd_provision_status_text(const char *label,unsigned reserve,unsigned capacity,
                             unsigned empty,enum hd_provision_level level,
                             char out[HD_PROVISION_STATUS_LINE]);
/* Damage after grace: 2% max HP (at least 1) per full online minute.
 * Both empty meters share one penalty, not two. Native death uses engine rules. */
unsigned hd_provision_damage(const hd_provision_state *,unsigned max_hp,unsigned online_seconds);
/* Evaluate a batched tick using state BEFORE the tick: only complete
 * minutes after either grace expires count; never double-charge. */
unsigned hd_provision_tick_damage(const hd_provision_state *,unsigned max_hp,unsigned online_seconds);
/* Scale only ordinary positive regeneration. Half strength rounds up,
 * empty is zero; never alter damage, spells or potion effects. */
unsigned hd_provision_scale_regen(unsigned amount,unsigned percent);
int hd_provision_encode(const hd_provision_state *,char out[65]);
int hd_provision_decode(const char *,hd_provision_state *);
#endif
