#include "region_spawn.h"
#include <stddef.h>
#include <limits.h>
int hd_spawn_rule_valid(const hd_spawn_rule *r) {
    if (!r || !r->rule_id || r->kind<HD_LOCAL || r->kind>HD_APEX ||
        !r->seconds_min || r->seconds_max<r->seconds_min ||
        r->seconds_max>86400u*30u || !r->room_cap || r->room_cap>20 ||
        !r->zone_cap || r->zone_cap>250 || r->room_cap>r->zone_cap ||
        !r->rule_cap || r->rule_cap>r->zone_cap ||
        !r->pack_min || r->pack_max<r->pack_min ||
        r->pack_max>r->rule_cap || r->pack_max>r->room_cap ||
        r->rare_permyriad>100) return 0;
    switch(r->kind){
    case HD_LOCAL:
    case HD_WANDERING:
        return r->seconds_min>=20 && r->seconds_max<=90;
    case HD_ELITE_PACK:
        return r->seconds_min>=95 && r->pack_max>=2;
    case HD_PERMANENT:
    case HD_APEX:
        return r->pack_min==1 && r->pack_max==1 && r->rule_cap==1 &&
               r->rare_permyriad==0 &&
               r->seconds_min>=(r->kind==HD_APEX?1800u:90u);
    default: return 0;
    }
}
hd_spawn_decision hd_spawn_due(const hd_spawn_rule *r,const hd_spawn_clock *c,
 const hd_spawn_population *p,uint64_t now,uint32_t pack_roll,uint32_t rare_roll) {
    hd_spawn_decision d={0,0};
    unsigned count;
    if (!hd_spawn_rule_valid(r)||!c||c->rule_id!=r->rule_id||!p||!p->valid||
        !p->players||p->safe||now<c->not_before||rare_roll>=10000u||
        p->room_live>=r->room_cap||p->zone_live>=r->zone_cap||
        p->rule_live>=r->rule_cap) return d;
    count=r->pack_min+pack_roll%((unsigned)r->pack_max-r->pack_min+1);
    /* No partial packs: don't silently downgrade encounter difficulty. */
    if (count>(unsigned)(r->room_cap-p->room_live)||
        count>(unsigned)(r->zone_cap-p->zone_live)||
        count>(unsigned)(r->rule_cap-p->rule_live)) return d;
    d.quantity=(uint8_t)count;
    d.rare=(uint8_t)(rare_roll<r->rare_permyriad);
    return d;
}
int hd_spawn_advance(const hd_spawn_rule *r,hd_spawn_clock *c,
                     uint64_t now,uint32_t interval_roll) {
    uint32_t interval;
    if (!hd_spawn_rule_valid(r)||!c||c->rule_id!=r->rule_id) return 0;
    interval=r->seconds_min+interval_roll%(r->seconds_max-r->seconds_min+1);
    if (now>UINT64_MAX-interval) return 0;
    /* A clock rollback never causes an early respawn. */
    if (now+interval>c->not_before) c->not_before=now+interval;
    return 1;
}
