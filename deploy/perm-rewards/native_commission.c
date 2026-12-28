#include "native_commission.h"
#include <stddef.h>
#ifdef HD_PERM_COMMISSION_TRACE
#include <stdio.h>
#endif

static void count(uint64_t *v) { if (*v != UINT64_MAX) ++*v; }
static hd_perm_origin_record *find(hd_perm_commission *c,const creature *victim)
{
    unsigned i;
    uintptr_t address=(uintptr_t)victim;
    if(!c||!address||!c->origins.records||!c->origins.capacity||
        c->origins.capacity>HD_PERM_ORIGIN_MAX)return NULL;
    for(i=0;i<c->origins.capacity;i++)
        if(c->origins.records[i].instance==address)return &c->origins.records[i];
    return NULL;
}
static hd_perm_origin_id id_of(const hd_perm_origin_record *r)
{
    hd_perm_origin_id id={0,0};
    if(r){id.instance=r->instance;id.generation=r->generation;}
    return id;
}
static int unique_template(const room *r,int slot,int template_id)
{
    unsigned i,matches=0;
    if(!r||slot<0||slot>=10||template_id<=0||
       r->perm_mon[slot].misc!=template_id)return 0;
    /* Legacy native batching counts duplicate templates using names.
     * A real unique slot must exist across all ten entries, even if another
     * same-template slot is on cooldown. No guessing from a live name. */
    for(i=0;i<10;i++)if(r->perm_mon[i].misc==template_id)++matches;
    return matches==1;
}
int hd_perm_commission_init(hd_perm_commission *c,hd_perm_origin_record *records,unsigned capacity)
{
    if(!c)return 0;
    return hd_perm_origin_init(&c->origins,records,capacity);
}
int hd_perm_commission_register(hd_perm_commission *c,const room *r,const creature *m,int slot,int template_id)
{
    hd_perm_origin_id id;
    if(!c)return 0;
    if(!unique_template(r,slot,template_id)){count(&c->counts.ambiguous);return 0;}
    if(!hd_perm_origin_register(&c->origins,r,m,slot,template_id,1,&id)){
        count(&c->counts.refused);return 0;
    }
    count(&c->counts.registered);return 1;
}
void hd_perm_commission_combat(hd_perm_commission *c,creature *victim,creature *actor,hd_perm_native_die_fn native_die)
{
    hd_perm_commission_scope previous,scoped={{0,0},NULL};
    hd_perm_origin_record *record;
    if(!native_die)return;
    if(!c){native_die(victim,actor);return;}
    previous=c->scope;
    record=find(c,victim);
    /* A true lethal damage caller must have already made HP nonpositive.
     * The downstream die() can set HP to zero even for instant-death calls. */
    if(record&&!record->claimed&&victim&&actor&&victim->type==MONSTER&&
       victim->hpcur<=0&&actor->type==PLAYER&&actor!=victim){
        scoped.origin=id_of(record);scoped.actor=actor;
    }
    c->scope=scoped;
    native_die(victim,actor);
    /* A deferred/refused death or nested unrelated death cannot leave a
     * ticket available for a later administrative/instant kill. */
    c->scope=previous;
}
static unsigned no_reward(unsigned lo,unsigned hi,void *ctx)
{
    (void)lo;(void)hi;(void)ctx;
    /* The origin policy requires a roll callback after a verified claim.
     * Fixed no-reward path: no real RNG call, no issuance, no side effect. */
    return HD_PERM_ROLL_MAX;
}
int hd_perm_commission_claim(hd_perm_commission *c,const creature *victim,const creature *actor,int credited)
{
    hd_perm_origin_record *r=find(c,victim);
    hd_perm_origin_id id;
    hd_perm_death_result result;
    int scoped,excluded;
    if(!r||!victim||victim->type!=MONSTER||victim->hpcur>0)return 0;
    if(r->claimed){count(&c->counts.duplicate);return 0;}
    id=id_of(r);
    scoped=(c->scope.origin.instance==id.instance&&
            c->scope.origin.generation==id.generation&&c->scope.actor==actor&&actor!=NULL);
    excluded=!unique_template(victim->parent_rom,r->slot,r->template_id);
    result=hd_perm_origin_death(&c->origins,id,victim->parent_rom,victim,actor,1,
                                 scoped,credited==1,excluded,0,no_reward,NULL);
    if(r->claimed)count(&c->counts.terminal);
    if(result.eligible&&result.bonus==HD_PERM_NONE){count(&c->counts.eligible);return 1;}
    return 0;
}
void hd_perm_commission_retire(hd_perm_commission *c,const creature *victim)
{
    hd_perm_origin_record *r=find(c,victim);
    if(r&&hd_perm_origin_retire(&c->origins,id_of(r),1))count(&c->counts.retired);
}

#ifndef HD_PERM_COMMISSION_CAPACITY
#define HD_PERM_COMMISSION_CAPACITY 4096u
#endif
static hd_perm_commission realm;
static hd_perm_origin_record realm_records[HD_PERM_COMMISSION_CAPACITY];
static void trace(void)
{
#ifdef HD_PERM_COMMISSION_TRACE
    /* Dedicated disposable fixture only; aggregate diagnostics. */
    fprintf(stderr,"HD_PERM_COMMISSION registered=%llu ambiguous=%llu refused=%llu terminal=%llu eligible=%llu duplicate=%llu retired=%llu\n",
       (unsigned long long)realm.counts.registered,(unsigned long long)realm.counts.ambiguous,
       (unsigned long long)realm.counts.refused,(unsigned long long)realm.counts.terminal,
       (unsigned long long)realm.counts.eligible,(unsigned long long)realm.counts.duplicate,
       (unsigned long long)realm.counts.retired);
    fflush(stderr);
#endif
}
void hd_perm_commission_native_spawn(const room *r,const creature *m,int slot,int template_id)
{
    if(!realm.origins.records&&!hd_perm_commission_init(&realm,realm_records,HD_PERM_COMMISSION_CAPACITY))return;
    (void)hd_perm_commission_register(&realm,r,m,slot,template_id);trace();
}
void hd_perm_commission_native_combat(creature *victim,creature *actor,hd_perm_native_die_fn native_die)
{
    hd_perm_commission_combat(&realm,victim,actor,native_die);
}
void hd_perm_commission_native_terminal(const creature *victim,const creature *actor,int credited)
{
    uint64_t before=realm.counts.terminal,dup=realm.counts.duplicate;
    (void)hd_perm_commission_claim(&realm,victim,actor,credited);
    if(before!=realm.counts.terminal||dup!=realm.counts.duplicate)trace();
}
void hd_perm_commission_native_free(const creature *victim)
{
    uint64_t before=realm.counts.retired;
    hd_perm_commission_retire(&realm,victim);
    if(before!=realm.counts.retired)trace();
}
#ifdef HD_PERM_COMMISSION_TRACE
hd_perm_commission_counts hd_perm_commission_native_counts(void){return realm.counts;}
#endif
