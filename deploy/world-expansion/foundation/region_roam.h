#ifndef HD_REGION_ROAM_H
#define HD_REGION_ROAM_H
#include <stddef.h>
#include <stdint.h>
/* Commissioning-only serialized native roaming contract. No native IDs,
 * maps, persistence, room writes or direct pointer manipulation. Host must
 * verify the exact compiled corridor and current native exit and counts. */
#define HD_ROAM_MAX_EXITS 16
typedef struct {
    uint32_t rule_id,seconds_min,seconds_max;
    uint16_t zone_cap,rule_cap;
} hd_roam_policy;
typedef struct {
    uint32_t rule_id;
    uint64_t instance_id,not_before;
    uint16_t room_id;
    uint8_t frozen,initialized;
} hd_roam_state;
typedef struct {
    uint16_t room_id,room_live,room_cap;
    uint8_t valid,ordinary,open,in_corridor,same_zone,safe;
} hd_roam_exit;
typedef struct {
    uint32_t rule_id;
    uint64_t instance_id;
    uint16_t room_id,room_live,room_cap,zone_live,rule_live;
    uint8_t valid,alive,source_in_corridor,safe,near_players,in_combat,controlled;
    size_t exit_count;
    hd_roam_exit exits[HD_ROAM_MAX_EXITS];
} hd_roam_snapshot;
enum hd_roam_transfer { HD_ROAM_TRANSFER_MOVED=1, HD_ROAM_TRANSFER_UNCHANGED=2, HD_ROAM_TRANSFER_UNCERTAIN=3 };
enum hd_roam_result { HD_ROAM_IDLE=0, HD_ROAM_MOVED=1, HD_ROAM_RETRY=2, HD_ROAM_FROZEN=3 };
typedef struct {
    void *context;
    int (*snapshot)(void *,uint32_t,uint64_t,hd_roam_snapshot *);
    /* Native host must revalidate instance and ordinary edge, reserve target,
     * transfer all-or-none, then publish movement feedback. Never move an
     * instance when target is now full, controlled, fighting, or unsafe. */
    enum hd_roam_transfer (*transfer)(void *,uint32_t,uint64_t,uint16_t,uint16_t);
} hd_roam_host;
int hd_roam_policy_valid(const hd_roam_policy *);
int hd_roam_start(const hd_roam_policy *,hd_roam_state *,uint64_t instance_id,
                  uint16_t room_id,uint64_t now,uint32_t roll);
enum hd_roam_result hd_roam_tick(const hd_roam_policy *,hd_roam_state *,
                  const hd_roam_host *,int enabled,uint64_t now,
                  uint32_t choice_roll,uint32_t interval_roll);
#endif
