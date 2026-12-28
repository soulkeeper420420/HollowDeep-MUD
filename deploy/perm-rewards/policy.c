#include "policy.h"

static int bit(unsigned x){return x<=1u;}
static int valid_kind(uint32_t kind){return kind<HD_PERM_ARTIFACT_COUNT;}

enum hd_perm_bonus hd_perm_roll(const hd_perm_kill *k,unsigned roll,
                               unsigned choice,unsigned mask)
{
    if(!k||!bit(k->true_permanent)||!bit(k->registered_origin)||!bit(k->fresh_death)||
       !bit(k->same_room)||!bit(k->credited_adventurer)||!bit(k->ordinary_combat)||
       !bit(k->excluded_actor)||!k->true_permanent||!k->registered_origin||
       !k->fresh_death||!k->same_room||!k->credited_adventurer||!k->ordinary_combat||
       k->excluded_actor||roll<1u||roll>HD_PERM_ROLL_MAX||
       !valid_kind(choice)||(mask&~7u))return HD_PERM_NONE;
    if(roll<=HD_PERM_ARTIFACT_BP)
        return (mask&(1u<<choice))?HD_PERM_ARTIFACT:HD_PERM_NONE;
    if(roll<=HD_PERM_ARTIFACT_BP+HD_PERM_FIREWORK_BP)return HD_PERM_FIREWORK;
    if(roll<=HD_PERM_ARTIFACT_BP+HD_PERM_FIREWORK_BP+HD_PERM_CANDY_BP)return HD_PERM_CANDY;
    return HD_PERM_NONE;
}
int hd_perm_valid(const hd_perm_lease *s)
{
    if(!s||!s->epoch||!valid_kind(s->kind))return 0;
    switch(s->state){
    case HD_PERM_IDLE: return !s->owner&&!s->generation;
    case HD_PERM_CORPSE:case HD_PERM_GROUND:
        return !!s->serial&&!s->owner&&!s->generation;
    case HD_PERM_HELD:return !!s->serial&&!!s->owner&&!!s->generation;
    case HD_PERM_BLOCKED:return !!s->serial&&(!!s->owner==!!s->generation);
    default:return 0;
    }
}
static int match(const hd_perm_lease *s,hd_perm_id id)
{
    return hd_perm_valid(s)&&id.epoch==s->epoch&&id.serial!=0&&
        id.serial==s->serial&&id.kind==s->kind;
}
int hd_perm_reserve(hd_perm_lease *s,hd_perm_id id)
{
    if(!hd_perm_valid(s)||s->state!=HD_PERM_IDLE||id.epoch!=s->epoch||
       id.serial<=s->serial||id.kind!=s->kind)return 0;
    s->serial=id.serial;s->state=HD_PERM_CORPSE;return 1;
}
int hd_perm_release(hd_perm_lease *s,hd_perm_id id)
{
    if(!match(s,id)||s->state!=HD_PERM_CORPSE)return 0;
    s->state=HD_PERM_GROUND;return 1;
}
int hd_perm_pickup(hd_perm_lease *s,hd_perm_id id,uint64_t owner,uint64_t generation)
{
    if(!match(s,id)||s->state!=HD_PERM_GROUND||!owner||!generation)return 0;
    s->owner=owner;s->generation=generation;s->state=HD_PERM_HELD;return 1;
}
int hd_perm_allowed(const hd_perm_lease *s,hd_perm_id id,uint64_t owner,
                    uint64_t generation,enum hd_perm_action action)
{
    if(!match(s,id)||s->state!=HD_PERM_HELD||!owner||!generation||
        owner!=s->owner||generation!=s->generation)return 0;
    return action==HD_PERM_EQUIP||action==HD_PERM_UNEQUIP||action==HD_PERM_USE;
}
int hd_perm_retire(hd_perm_lease *s,hd_perm_id id,uint64_t owner,uint64_t generation,
                   enum hd_perm_removal outcome)
{
    if(!match(s,id)||s->state==HD_PERM_IDLE||s->state==HD_PERM_BLOCKED||
       s->owner!=owner||s->generation!=generation||
       (outcome!=HD_PERM_REMOVED&&outcome!=HD_PERM_NOT_REMOVED&&outcome!=HD_PERM_UNCERTAIN))
        return 0;
    if(outcome==HD_PERM_NOT_REMOVED)return 0;
    if(outcome==HD_PERM_UNCERTAIN){s->state=HD_PERM_BLOCKED;return 0;}
    s->state=HD_PERM_IDLE;s->owner=0;s->generation=0;return 1;
}
int hd_perm_new_epoch(hd_perm_lease *s,uint64_t epoch,int proof)
{
    if(!hd_perm_valid(s)||!epoch||epoch==s->epoch||proof!=1)return 0;
    s->epoch=epoch;s->serial=0;s->owner=0;s->generation=0;s->state=HD_PERM_IDLE;
    return 1;
}


int hd_perm_registry_init(hd_perm_registry *registry,uint64_t epoch,int proof)
{
    hd_perm_registry next={0};
    unsigned i;
    if(!registry||!epoch||proof!=1)return 0;
    for(i=0;i<HD_PERM_ARTIFACT_COUNT;i++){
        next.slots[i].epoch=epoch;
        next.slots[i].kind=i;
    }
    *registry=next;
    return 1;
}
int hd_perm_registry_valid(const hd_perm_registry *registry)
{
    unsigned i;
    if(!registry)return 0;
    for(i=0;i<HD_PERM_ARTIFACT_COUNT;i++)
        if(!hd_perm_valid(&registry->slots[i])||registry->slots[i].kind!=i||
           registry->slots[i].epoch!=registry->slots[0].epoch)return 0;
    return 1;
}
unsigned hd_perm_available_mask(const hd_perm_registry *registry)
{
    unsigned i,mask=0;
    if(!hd_perm_registry_valid(registry))return 0;
    for(i=0;i<HD_PERM_ARTIFACT_COUNT;i++)
        if(registry->slots[i].state==HD_PERM_IDLE)mask|=1u<<i;
    return mask;
}
int hd_perm_registry_reserve(hd_perm_registry *registry,hd_perm_id id)
{
    if(!hd_perm_registry_valid(registry)||!valid_kind(id.kind))return 0;
    return hd_perm_reserve(&registry->slots[id.kind],id);
}
int hd_perm_registry_new_epoch(hd_perm_registry *registry,uint64_t epoch,int proof)
{
    if(!hd_perm_registry_valid(registry)||epoch==registry->slots[0].epoch)return 0;
    return hd_perm_registry_init(registry,epoch,proof);
}
