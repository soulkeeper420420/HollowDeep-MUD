#include "region_population.h"
#include <stddef.h>
static int persistent(const hd_population_binding *b) {
    return b->policy.kind==HD_PERMANENT||b->policy.kind==HD_APEX;
}
int hd_population_binding_valid(const hd_population_binding *b) {
    if(!b||!b->room_id||!b->template_id||!hd_spawn_rule_valid(&b->policy))return 0;
    /* Rare variants must be independently commissioned, not untracked clones. */
    return b->policy.rare_permyriad?
        b->rare_template_id&&b->rare_template_id!=b->template_id:
        !b->rare_template_id;
}
static enum hd_population_result freeze(hd_population_state *s) {
    if(s)s->frozen=1;
    return HD_POP_FROZEN;
}
enum hd_population_result hd_population_tick(
    const hd_population_binding *b,hd_population_state *s,
    const hd_population_host *host,int dirfd,int enabled,uint64_t now,
    uint32_t pack_roll,uint32_t rare_roll,uint32_t interval_roll) {
    hd_spawn_population p={0};
    hd_spawn_clock next;
    hd_spawn_decision d;
    hd_clock_entry e;
    uint64_t generation=0;
    enum hd_attach_result attached;
    int st,is_persistent;
    if(!enabled)return HD_POP_IDLE;
    if(!hd_population_binding_valid(b)||!s||!host||!host->snapshot||
       !host->attach||s->frozen||s->clock.rule_id!=b->policy.rule_id||
       rare_roll>=10000)return freeze(s);
    if(!host->snapshot(host->context,b,&p)||!p.valid)return freeze(s);
    if(!p.players||p.safe)return HD_POP_IDLE;
    is_persistent=persistent(b);
    next=s->clock;
    if(is_persistent) {
        st=hd_clock_read(dirfd,b->policy.rule_id,&e);
        if(st!=HD_CLOCK_OK)return freeze(s);
        /* ACTIVE remains blocked after a restart: no blind resurrection. */
        if(e.state==HD_CLOCK_ACTIVE||e.state==HD_CLOCK_DEATH_PENDING)return HD_POP_IDLE;
        if(p.rule_live)return freeze(s); /* unowned persistent entity */
        next.not_before=e.due;
    }
    d=hd_spawn_due(&b->policy,&next,&p,now,pack_roll,rare_roll);
    if(!d.quantity)return HD_POP_IDLE;
    if(is_persistent) {
        st=hd_clock_claim(dirfd,b->policy.rule_id,now,&e);
        if(st==HD_CLOCK_BLOCKED)return HD_POP_IDLE;
        if(st!=HD_CLOCK_OK)return freeze(s);
        generation=e.generation;
    } else if(!hd_spawn_advance(&b->policy,&next,now,interval_roll)) {
        return freeze(s);
    }
    attached=host->attach(host->context,b,d.rare?b->rare_template_id:b->template_id,
                          d.quantity,generation);
    if(attached==HD_ATTACH_ALL) {
        if(!is_persistent)s->clock=next;
        return HD_POP_SPAWNED;
    }
    if(attached!=HD_ATTACH_ABSENT)return freeze(s);
    /* Proven absent, not transient error/unknown partial attachment. */
    if(is_persistent) {
        if(hd_clock_cancel_absent(dirfd,b->policy.rule_id,generation,now,13)!=HD_CLOCK_OK)
            return freeze(s);
    } else {
        /* Failed load still paced rather than trying every update. */
        s->clock=next;
    }
    return HD_POP_RETRY;
}
int hd_population_death_gate(const hd_population_binding *b,
    hd_population_state *s,int dirfd,uint64_t generation,uint64_t now,
    uint32_t interval_roll,int native_death_verified) {
    hd_spawn_clock next;
    uint32_t interval;
    int st;
    if(!s||s->frozen||!native_death_verified||!hd_population_binding_valid(b)||
       !persistent(b)||!generation||s->clock.rule_id!=b->policy.rule_id)return 0;
    next=(hd_spawn_clock){b->policy.rule_id,0};
    if(!hd_spawn_advance(&b->policy,&next,now,interval_roll)){
        freeze(s);return 0;
    }
    interval=(uint32_t)(next.not_before-now);
    st=hd_clock_death(dirfd,b->policy.rule_id,generation,now,interval);
    if(st==HD_CLOCK_OK)return 1;
    /* Duplicate/stale generation is denied; IO/corruption requires recovery. */
    if(st!=HD_CLOCK_BLOCKED)freeze(s);
    return 0;
}

int hd_population_death_prepare(const hd_population_binding *b,hd_population_state *s,
    int dirfd,uint64_t generation,uint64_t now,uint32_t interval_roll,
    int native_death_verified,uint64_t *due) {
    hd_spawn_clock next;uint32_t interval;int st;
    if(!s||s->frozen||!due||native_death_verified!=1||!hd_population_binding_valid(b)||
       !persistent(b)||!generation||s->clock.rule_id!=b->policy.rule_id)return 0;
    next=(hd_spawn_clock){b->policy.rule_id,0};
    if(!hd_spawn_advance(&b->policy,&next,now,interval_roll)){freeze(s);return 0;}
    interval=(uint32_t)(next.not_before-now);
    st=hd_clock_death_prepare(dirfd,b->policy.rule_id,generation,now,interval);
    if(st==HD_CLOCK_OK){*due=next.not_before;return 1;}
    if(st!=HD_CLOCK_BLOCKED)freeze(s);
    return 0;
}
int hd_population_death_confirm(const hd_population_binding *b,hd_population_state *s,
    int dirfd,uint64_t generation,uint64_t due,int exact_receipt_verified,
    int native_absence_verified) {
    int st;
    if(!s||s->frozen||exact_receipt_verified!=1||native_absence_verified!=1||
       !hd_population_binding_valid(b)||!persistent(b)||!generation||!due||
       s->clock.rule_id!=b->policy.rule_id)return 0;
    st=hd_clock_death_confirm(dirfd,b->policy.rule_id,generation,due);
    if(st==HD_CLOCK_OK)return 1;
    if(st!=HD_CLOCK_BLOCKED)freeze(s);
    return 0;
}
