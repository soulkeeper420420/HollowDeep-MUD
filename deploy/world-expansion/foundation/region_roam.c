#include "region_roam.h"
#include <limits.h>
int hd_roam_policy_valid(const hd_roam_policy *p) {
    return p&&p->rule_id&&p->seconds_min>=20&&p->seconds_min<=p->seconds_max&&
        p->seconds_max<=90&&p->zone_cap&&p->zone_cap<=250&&
        p->rule_cap&&p->rule_cap<=p->zone_cap;
}
static int due(const hd_roam_policy *p,uint64_t now,uint32_t roll,uint64_t *out){
    uint32_t s=p->seconds_min+roll%(p->seconds_max-p->seconds_min+1);
    if(now>UINT64_MAX-s)return 0;
    *out=now+s;return 1;
}
int hd_roam_start(const hd_roam_policy *p,hd_roam_state *s,uint64_t instance_id,
                  uint16_t room_id,uint64_t now,uint32_t roll){
    uint64_t next;
    if(!hd_roam_policy_valid(p)||!s||s->initialized||!instance_id||!room_id||!due(p,now,roll,&next))return 0;
    *s=(hd_roam_state){p->rule_id,instance_id,next,room_id,0,1};
    return 1;
}
static enum hd_roam_result freeze(hd_roam_state *s){
    if(s)s->frozen=1;
    return HD_ROAM_FROZEN;
}
static int identity(const hd_roam_policy *p,const hd_roam_state *s,const hd_roam_snapshot *x){
    return x->valid==1&&x->alive==1&&x->rule_id==p->rule_id&&
      x->instance_id==s->instance_id&&x->room_id&&x->source_in_corridor==1&&
      !x->safe&&x->rule_live&&x->room_live&&x->room_cap&&x->room_cap<=20&&
      x->zone_live>=x->rule_live&&x->zone_live>=x->room_live&&
      x->exit_count<=HD_ROAM_MAX_EXITS;
}
enum hd_roam_result hd_roam_tick(const hd_roam_policy *p,hd_roam_state *s,
                  const hd_roam_host *h,int enabled,uint64_t now,
                  uint32_t choice_roll,uint32_t interval_roll){
    hd_roam_snapshot x={0},after={0};
    size_t eligible[HD_ROAM_MAX_EXITS];
    const hd_roam_exit *target;
    uint16_t dest;
    size_t i,j,n=0;
    uint64_t next;
    enum hd_roam_transfer moved;
    if(!enabled)return HD_ROAM_IDLE;
    if(!hd_roam_policy_valid(p)||!s||!s->initialized||s->frozen||
       s->rule_id!=p->rule_id||!s->instance_id||!s->room_id||
       !h||!h->snapshot||!h->transfer)return freeze(s);
    if(now<s->not_before)return HD_ROAM_IDLE;
    if(!h->snapshot(h->context,s->rule_id,s->instance_id,&x)||
       !identity(p,s,&x)||x.room_id!=s->room_id)return freeze(s);
    if(!due(p,now,interval_roll,&next))return freeze(s);
    /* Pace even unsuccessful/no-op scans. No catch-up bursts. */
    s->not_before=next;
    if(!x.near_players||x.in_combat||x.controlled||
       x.zone_live>p->zone_cap||x.rule_live>p->rule_cap)return HD_ROAM_IDLE;
    for(i=0;i<x.exit_count;i++){
        const hd_roam_exit *e=&x.exits[i];
        if(!e->room_id||e->room_id==x.room_id)return freeze(s);
        for(j=0;j<i;j++)if(x.exits[j].room_id==e->room_id)return freeze(s);
        if(e->valid!=1||e->ordinary!=1||e->open!=1||
           e->in_corridor!=1||e->same_zone!=1||e->safe)continue;
        if(!e->room_cap||e->room_cap>20||e->room_cap>p->zone_cap)return freeze(s);
        if(e->room_live>=e->room_cap)continue;
        eligible[n++]=i;
    }
    if(!n)return HD_ROAM_IDLE;
    target=&x.exits[eligible[choice_roll%n]];
    dest=target->room_id;
    moved=h->transfer(h->context,s->rule_id,s->instance_id,s->room_id,dest);
    if(moved!=HD_ROAM_TRANSFER_MOVED&&moved!=HD_ROAM_TRANSFER_UNCHANGED)return freeze(s);
    if(!h->snapshot(h->context,s->rule_id,s->instance_id,&after)||
       !identity(p,s,&after)||after.zone_live>p->zone_cap||
       after.rule_live>p->rule_cap||after.zone_live!=x.zone_live||
       after.rule_live!=x.rule_live)return freeze(s);
    if(moved==HD_ROAM_TRANSFER_UNCHANGED){
        if(after.room_id!=s->room_id||after.room_live!=x.room_live||after.room_cap!=x.room_cap)return freeze(s);
        return HD_ROAM_RETRY;
    }
    if(after.room_id!=dest||after.room_cap!=target->room_cap||
       after.room_live!=(unsigned)target->room_live+1u||after.room_live>after.room_cap)return freeze(s);
    s->room_id=dest;
    return HD_ROAM_MOVED;
}
