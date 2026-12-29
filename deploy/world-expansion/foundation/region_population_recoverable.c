#include "region_population_recoverable.h"
#include <string.h>
static enum hd_population_result stop(hd_population_state *s){if(s)s->frozen=1;return HD_POP_FROZEN;}
enum hd_population_result hd_population_recoverable_tick(
    const hd_population_binding *b,hd_population_state *s,const hd_population_host *h,
    const hd_death_authority *a,const hd_population_cancel_host *cancel,int dir,int enabled,uint64_t now){
    hd_spawn_population p={0};hd_spawn_clock next;hd_spawn_decision d;hd_clock_entry e;
    hd_noattach_certificate c;enum hd_attach_result result;int st;
    if(!enabled)return HD_POP_IDLE;
    if(!s||s->frozen||!hd_population_binding_valid(b)||!h||!h->snapshot||!h->attach||
       !a||!a->player||!a->corpse||!a->absent||!cancel||!cancel->capture||!cancel->authority.never_attached||
       (b->policy.kind!=HD_PERMANENT&&b->policy.kind!=HD_APEX)||b->policy.rare_permyriad||
       b->rare_template_id||s->clock.rule_id!=b->policy.rule_id)return stop(s);
    if(!h->snapshot(h->context,b,&p)||!p.valid||p.rule_live>1)return stop(s);
    if(!p.players||p.safe)return HD_POP_IDLE;
    if(hd_clock_read(dir,b->policy.rule_id,&e)!=HD_CLOCK_OK)return stop(s);
    /* Never auto-cancel ACTIVE on restart merely from an empty room. */
    if(e.state==HD_CLOCK_ACTIVE||e.state==HD_CLOCK_DEATH_PENDING)return HD_POP_IDLE;
    if(p.rule_live)return stop(s);
    next=s->clock;next.not_before=e.due;
    d=hd_spawn_due(&b->policy,&next,&p,now,0,0);
    if(!d.quantity)return HD_POP_IDLE;
    if(d.quantity!=1||d.rare)return stop(s);
    st=hd_death_guarded_claim_recoverable(dir,b->policy.rule_id,now,a,&cancel->authority,&e);
    if(st==HD_DEATH_BLOCKED)return HD_POP_IDLE;
    if(st!=HD_DEATH_OK)return stop(s);
    result=h->attach(h->context,b,b->template_id,1,e.generation);
    if(result==HD_ATTACH_ALL)return HD_POP_SPAWNED;
    if(result!=HD_ATTACH_ABSENT)return stop(s);
    memset(&c,0,sizeof c);c.rule_id=b->policy.rule_id;c.template_id=b->template_id;c.room_id=b->room_id;
    c.generation=e.generation;c.observed_at=now;c.retry_seconds=13;
    /* Only an independently durable exact never-published attempt certificate
     * makes an absent return eligible. A partial/uncertain return never does. */
    if(cancel->capture(cancel->ctx,&c,c.evidence)!=HD_DEATH_PROOF_EXACT||
       hd_noattach_cancel(dir,&c,&cancel->authority)!=HD_DEATH_OK)return stop(s);
    return HD_POP_RETRY;
}
