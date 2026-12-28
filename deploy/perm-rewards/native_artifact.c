#include "native_artifact.h"
#include <stddef.h>
#include <string.h>

static int valid(hd_art_runtime *r)
{
    return r && r->kind && r->placement && hd_perm_registry_valid(&r->leases);
}
static hd_perm_lease *lease(hd_art_runtime *r,hd_perm_id id)
{
    hd_perm_lease *s;
    if(!valid(r)||id.kind>=HD_PERM_ARTIFACT_COUNT)return NULL;
    s=&r->leases.slots[id.kind];
    return id.epoch==s->epoch&&id.serial&&id.serial==s->serial?s:NULL;
}
static int recognized(hd_art_runtime *r,const object *o)
{
    unsigned i;
    int kind;
    if(!valid(r)||!o)return HD_ART_UNKNOWN;
    kind=r->kind(o,r->context);
    for(i=0;i<HD_PERM_ARTIFACT_COUNT;i++)if(r->instances[i]==o){
        if(kind!=(int)i||r->leases.slots[i].state==HD_PERM_IDLE||
            r->leases.slots[i].state==HD_PERM_BLOCKED||o->first_obj)return HD_ART_UNKNOWN;
        return kind;
    }
    return kind==HD_ART_ORDINARY?HD_ART_ORDINARY:HD_ART_UNKNOWN;
}
static int same(hd_art_runtime *r,hd_perm_id id,object *o)
{
    return lease(r,id)&&o&&r->instances[id.kind]==o&&recognized(r,o)==(int)id.kind;
}
static int block(hd_perm_lease *s,hd_perm_id id)
{
    (void)hd_perm_retire(s,id,s->owner,s->generation,HD_PERM_UNCERTAIN);
    return 0;
}
int hd_art_init(hd_art_runtime *r,uint64_t epoch,int empty,hd_art_kind kind,hd_art_placement placement,void *ctx)
{
    if(!r||r->kind||r->placement||!kind||!placement||!hd_perm_registry_init(&r->leases,epoch,empty))return 0;
    memset(r->instances,0,sizeof r->instances);
    r->kind=kind;r->placement=placement;r->context=ctx;
    return 1;
}
int hd_art_begin(hd_art_runtime *r,unsigned kind,hd_perm_id *out)
{
    hd_perm_lease *s;
    if(out)*out=(hd_perm_id){0,0,0};
    if(!valid(r)||!out||kind>=HD_PERM_ARTIFACT_COUNT||r->instances[kind])return 0;
    s=&r->leases.slots[kind];
    if(s->serial==UINT64_MAX)return 0;
    *out=(hd_perm_id){s->epoch,s->serial+1,kind};
    if(!hd_perm_registry_reserve(&r->leases,*out)){*out=(hd_perm_id){0,0,0};return 0;}
    return 1;
}
int hd_art_bind_corpse(hd_art_runtime *r,hd_perm_id id,object *o)
{
    hd_perm_lease *s=lease(r,id);
    unsigned i;
    if(!s||s->state!=HD_PERM_CORPSE||r->instances[id.kind]||!o)return 0;
    /* Once a factory supplies an object, uncertainty blocks the slot.
     * Never release that slot on failed metadata or placement verification. */
    for(i=0;i<HD_PERM_ARTIFACT_COUNT;i++)if(r->instances[i]==o)return block(s,id);
    r->instances[id.kind]=o;
    if(o->first_obj||r->kind(o,r->context)!=(int)id.kind||
       r->placement(o,HD_PERM_CORPSE,NULL,r->context)!=1)return block(s,id);
    return 1;
}
int hd_art_abort_uncreated(hd_art_runtime *r,hd_perm_id id,enum hd_perm_removal outcome)
{
    hd_perm_lease *s=lease(r,id);
    if(!s||s->state!=HD_PERM_CORPSE||r->instances[id.kind])return 0;
    return hd_perm_retire(s,id,0,0,outcome);
}
int hd_art_move_ground(hd_art_runtime *r,hd_perm_id id,object *o,hd_art_move move)
{
    hd_perm_lease *s=lease(r,id);
    enum hd_perm_removal result;
    if(!s||!same(r,id,o)||s->state!=HD_PERM_CORPSE||!move)return 0;
    if(r->placement(o,HD_PERM_CORPSE,NULL,r->context)!=1)return block(s,id);
    result=move(o,HD_PERM_GROUND,NULL,r->context);
    if(result==HD_PERM_NOT_REMOVED)return 0;
    if(result!=HD_PERM_REMOVED||r->placement(o,HD_PERM_GROUND,NULL,r->context)!=1)return block(s,id);
    return hd_perm_release(s,id);
}
int hd_art_pickup(hd_art_runtime *r,hd_perm_id id,object *o,creature *p,uint64_t owner,uint64_t gen,hd_art_move move)
{
    hd_perm_lease *s=lease(r,id);
    enum hd_perm_removal result;
    if(!s||!same(r,id,o)||(s->state!=HD_PERM_CORPSE&&s->state!=HD_PERM_GROUND)||
       !p||p->type!=PLAYER||p->hpcur<=0||p->fd<0||p->fd>=PMAX||
       F_ISSET(p,PALIAS)||!owner||!gen||!move)return 0;
    if(r->placement(o,s->state,NULL,r->context)!=1)return block(s,id);
    result=move(o,HD_PERM_HELD,p,r->context);
    if(result==HD_PERM_NOT_REMOVED)return 0;
    if(result!=HD_PERM_REMOVED||r->placement(o,HD_PERM_HELD,p,r->context)!=1)return block(s,id);
    /* Direct corpse loot uses the same HELD lease transition without
     * creating a physical floor copy. */
    if(s->state==HD_PERM_CORPSE&&!hd_perm_release(s,id))return block(s,id);
    return hd_perm_pickup(s,id,owner,gen);
}
int hd_art_gate(hd_art_runtime *r,const object *o,const creature *p,uint64_t owner,uint64_t gen,enum hd_perm_action action)
{
    int k=recognized(r,o);
    const hd_perm_lease *s;
    hd_perm_id id;
    if(k==HD_ART_ORDINARY)return 1;
    if(k<0||!p||p->type!=PLAYER||p->hpcur<=0||p->fd<0||p->fd>=PMAX||F_ISSET(p,PALIAS))return 0;
    s=&r->leases.slots[k];
    id=(hd_perm_id){s->epoch,s->serial,s->kind};
    return hd_perm_allowed(s,id,owner,gen,action)&&
        r->placement(o,HD_PERM_HELD,p,r->context)==1;
}
enum hd_perm_native_kind hd_art_save_classify(const object *o,void *ctx)
{
    int k=recognized(ctx,o);
    return k==HD_ART_ORDINARY?HD_NATIVE_ORDINARY:k>=0?HD_NATIVE_TEMPORARY:HD_NATIVE_UNKNOWN;
}
int hd_art_expire(hd_art_runtime *r,hd_perm_id id,object *o,creature *p,uint64_t owner,uint64_t gen,hd_art_remove remove)
{
    hd_perm_lease *s=lease(r,id);
    enum hd_perm_removal result;
    if(!s||!same(r,id,o)||!remove||s->owner!=owner||s->generation!=gen||
       (s->state==HD_PERM_HELD?!p:p!=NULL))return 0;
    if(r->placement(o,s->state,p,r->context)!=1)return block(s,id);
    result=remove(o,p,r->context);
    if(result==HD_PERM_NOT_REMOVED)return 0;
    if(result!=HD_PERM_REMOVED)return block(s,id);
    /* Removal can free o; do not dereference it again. */
    if(!hd_perm_retire(s,id,owner,gen,HD_PERM_REMOVED))return 0;
    r->instances[id.kind]=NULL;
    return 1;
}
