#include "native_delivery.h"
#include <stddef.h>
#include <stdlib.h>
#include <string.h>

static const char *const marks[HD_CATALOG_COUNT]={
    "hdperm-aetherwake","hdperm-wyrmglass","hdperm-stormglass","hdperm-candy","hdperm-firework"
};
#define MAGIC "HDPREW1"
#define OWNER_SIZE 20u
static uint64_t get64(const unsigned char *p)
{
    uint64_t x=0;unsigned i;for(i=0;i<8;i++)x|=(uint64_t)p[i]<<(8*i);return x;
}
static void put64(unsigned char *p,uint64_t x)
{
    unsigned i;for(i=0;i<8;i++)p[i]=(unsigned char)(x>>(8*i));
}
static unsigned char checksum(const unsigned char *p)
{
    unsigned char x=149;unsigned i;
    for(i=0;i<HD_REWARD_TAG_SIZE-1;i++)x=(unsigned char)(x*31u+p[i]);
    return x;
}
static int key_kind(const object *o)
{
    unsigned i;
    if(!o)return HD_REWARD_BAD_MARK;
    for(i=0;i<HD_CATALOG_COUNT;i++)if(!strncmp(o->key[2],marks[i],sizeof o->key[2]))return (int)i;
    return !strncmp(o->key[2],"hdperm-",7)?HD_REWARD_BAD_MARK:HD_REWARD_NOT_MARKED;
}
static int valid_owner(const creature *p)
{
    return p&&p->type==PLAYER&&p->class>0&&p->class<CARETAKER&&p->fd>=0&&p->fd<PMAX&&
        p->hpcur>0&&!F_ISSET(p,PALIAS)&&p->parent_rom&&p->rom_num==p->parent_rom->rom_num&&
        memchr(p->name,0,OWNER_SIZE)&&p->name[0]>='A'&&p->name[0]<='Z';
}
static int same_name(const object *o,const creature *p)
{
    return p&&memchr(p->name,0,OWNER_SIZE)&&
        !strncmp(o->use_output+HD_REWARD_TAG_OFFSET+24,p->name,15);
}
static int build_marker(object *o,enum hd_perm_catalog_kind kind,uint64_t serial,uint64_t epoch,const creature *p)
{
    unsigned char *z;size_t n;
    if(!o||(unsigned)kind>=HD_CATALOG_COUNT||!p||!memchr(p->name,0,15))return 0;
    n=strlen(p->name);if(n<3||n>14)return 0;
    if(kind<HD_PERM_ARTIFACT_COUNT ? (!serial||!epoch) : (serial||epoch))return 0;
    strcpy(o->key[2],marks[kind]);
    z=(unsigned char *)o->use_output+HD_REWARD_TAG_OFFSET;
    memset(z,0,HD_REWARD_TAG_SIZE);
    memcpy(z,MAGIC,7);z[7]=(unsigned char)kind;
    put64(z+8,serial);put64(z+16,epoch);memcpy(z+24,p->name,n);z[39]=checksum(z);
    return 1;
}
int hd_reward_marker_kind(const object *o,uint64_t *serial,uint64_t *epoch)
{
    int k;const unsigned char *z;uint64_t s,e;
    if(serial)*serial=0;
    if(epoch)*epoch=0;
    if(!o)return HD_REWARD_BAD_MARK;
    k=key_kind(o);z=(const unsigned char *)o->use_output+HD_REWARD_TAG_OFFSET;
    if(k==HD_REWARD_NOT_MARKED)return !memcmp(z,MAGIC,7)?HD_REWARD_BAD_MARK:k;
    if(k<0||memcmp(z,MAGIC,7)||z[7]!=(unsigned)k||checksum(z)!=z[39]||
       !memchr(z+24,0,15)||!z[24]||o->first_obj||
       !memchr(o->use_output,0,HD_REWARD_TAG_OFFSET))return HD_REWARD_BAD_MARK;
    s=get64(z+8);e=get64(z+16);
    if(k<(int)HD_PERM_ARTIFACT_COUNT ? (!s||!e) : (s||e))return HD_REWARD_BAD_MARK;
    if(k>=HD_CATALOG_CANDY&&(o->type!=MISC||o->wearflag||o->shotscur!=1||o->shotsmax!=1||
        o->special||o->value||o->magicpower))return HD_REWARD_BAD_MARK;
    if(serial)*serial=s;
    if(epoch)*epoch=e;
    return k;
}
enum hd_perm_native_kind hd_reward_save_classify(const object *o,void *ctx)
{
    int k=hd_reward_marker_kind(o,NULL,NULL);(void)ctx;
    if(k==HD_REWARD_BAD_MARK)return HD_NATIVE_UNKNOWN;
    return k>=0&&k<(int)HD_PERM_ARTIFACT_COUNT?HD_NATIVE_TEMPORARY:HD_NATIVE_ORDINARY;
}
int hd_reward_transfer_allowed(const object *o){return hd_reward_marker_kind(o,NULL,NULL)==HD_REWARD_NOT_MARKED;}
static int callbacks(const hd_reward_ops *o)
{
    return o&&o->roll&&o->bind&&o->capacity&&o->placement&&o->eligible&&
        o->award_common&&o->consume_common&&o->attach_temporary&&o->remove_temporary;
}
int hd_reward_runtime_init(hd_reward_runtime *r,const hd_reward_ops *ops,void *ctx,uint64_t epoch,int proof)
{
    unsigned i;
    if(!r||r->initialized||!epoch||proof!=1||!callbacks(ops))return 0;
    for(i=0;i<HD_PERM_ARTIFACT_COUNT;i++)if(r->slots[i].state!=HD_REWARD_SLOT_EMPTY||
        r->slots[i].serial||r->slots[i].item||r->slots[i].owner)return 0;
    r->ops=*ops;r->context=ctx;r->boot_epoch=epoch;r->busy=0;r->initialized=1;return 1;
}
static int active(const hd_reward_runtime *r,const creature *p,const object *o,int k,uint64_t s,uint64_t e)
{
    const hd_reward_slot *slot=&r->slots[k];
    return slot->state==HD_REWARD_SLOT_ACTIVE&&slot->item==o&&slot->owner==p&&slot->serial==s&&
        r->boot_epoch==e&&same_name(o,p);
}
int hd_reward_artifact_access(const hd_reward_runtime *r,const creature *p,const object *o)
{
    uint64_t s,e;int k=hd_reward_marker_kind(o,&s,&e);
    if(k==HD_REWARD_NOT_MARKED)return 1;
    if(k<0||k>=(int)HD_PERM_ARTIFACT_COUNT||!r||!r->initialized||
        !valid_owner(p)||!active(r,p,o,k,s,e))return 0;
    return r->ops.placement(p,o,r->context)==1;
}
static void empty(hd_reward_slot *slot)
{
    slot->state=HD_REWARD_SLOT_EMPTY;slot->item=NULL;slot->owner=NULL;
}
static void blocked(hd_reward_slot *s)
{
    s->state=HD_REWARD_SLOT_BLOCKED;s->owner=NULL; /* never dereference stale player */
}
static void expire_one(hd_reward_runtime *r,unsigned k)
{
    hd_reward_slot *s=&r->slots[k];object *o=s->item;creature *p=s->owner;
    enum hd_reward_transaction rc;uint64_t serial,epoch;
    if(s->state!=HD_REWARD_SLOT_ACTIVE)return;
    if(!p||!o||hd_reward_marker_kind(o,&serial,&epoch)!=(int)k||
        !active(r,p,o,(int)k,serial,epoch)||
        r->ops.placement(p,o,r->context)!=1){blocked(s);return;}
    /* Keep slot unavailable during the native removal. The free hook may
     * clear it synchronously; no dereference of o after callback. */
    s->state=HD_REWARD_SLOT_RESERVED;
    rc=r->ops.remove_temporary(p,o,r->context);
    if(rc!=HD_REWARD_COMMITTED){blocked(s);return;}
    empty(s);
    if(r->ops.notice)r->ops.notice(p,(enum hd_perm_catalog_kind)k,1,r->context);
}
void hd_reward_owner_end(hd_reward_runtime *r,creature *p)
{
    unsigned k;
    if(!r||!r->initialized||!p||r->busy)return;
    r->busy=1;
    for(k=0;k<HD_PERM_ARTIFACT_COUNT;k++)
        if(r->slots[k].state==HD_REWARD_SLOT_ACTIVE&&r->slots[k].owner==p)expire_one(r,k);
    r->busy=0;
}
void hd_reward_destroyed(hd_reward_runtime *r,const object *o)
{
    unsigned i;
    if(!r||!r->initialized||!o)return;
    for(i=0;i<HD_PERM_ARTIFACT_COUNT;i++)if(r->slots[i].item==o){
        /* A quarantined or uncertain placement is NOT made available merely
         * because one possibly duplicated object was destroyed. */
        if(r->slots[i].state==HD_REWARD_SLOT_BLOCKED)r->slots[i].item=NULL;
        else if(r->slots[i].state==HD_REWARD_SLOT_ACTIVE)empty(&r->slots[i]);
        else if(r->slots[i].state==HD_REWARD_SLOT_RESERVED)r->slots[i].item=NULL;
    }
}
enum hd_reward_award_result hd_reward_deliver(hd_reward_runtime *r,creature *p)
{
    hd_perm_kill kill={1,1,1,1,1,1,0};
    enum hd_perm_bonus bonus;enum hd_perm_catalog_kind kind;
    unsigned roll,choice=0,available=0,i;uint64_t serial=0,epoch=0;
    hd_reward_slot *s=NULL;object *o=NULL;enum hd_reward_transaction tx;
    enum hd_reward_award_result result=HD_REWARD_AWARD_REFUSED;
    if(!r||!r->initialized||r->busy||!valid_owner(p))return result;
    r->busy=1;
    for(i=0;i<HD_PERM_ARTIFACT_COUNT;i++)
        if(r->slots[i].state==HD_REWARD_SLOT_EMPTY&&r->slots[i].serial<UINT64_MAX)available|=1u<<i;
    roll=r->ops.roll(1,HD_PERM_ROLL_MAX,r->context);
    if(!roll||roll>HD_PERM_ROLL_MAX)goto done;
    if(roll<=HD_PERM_ARTIFACT_BP){
        choice=r->ops.roll(0,HD_PERM_ARTIFACT_COUNT-1,r->context);
        if(choice>=HD_PERM_ARTIFACT_COUNT)goto done;
    }
    bonus=hd_perm_roll(&kill,roll,choice,available);
    if(bonus==HD_PERM_NONE){result=HD_REWARD_AWARD_NONE;goto done;}
    if(bonus==HD_PERM_ARTIFACT){
        s=&r->slots[choice];serial=s->serial+1;epoch=r->boot_epoch;
        s->state=HD_REWARD_SLOT_RESERVED;s->serial=serial;
        kind=(enum hd_perm_catalog_kind)choice;
    }else kind=bonus==HD_PERM_CANDY?HD_CATALOG_CANDY:HD_CATALOG_FIREWORK;
    o=calloc(1,sizeof *o);
    if(!o||!hd_perm_catalog_object(kind,o)||!build_marker(o,kind,serial,epoch,p)||
        r->ops.bind(o,p,r->context)!=1||hd_reward_marker_kind(o,NULL,NULL)!=(int)kind||
        r->ops.capacity(p,o,r->context)!=1)goto clean;
    if(s){
        s->owner=p;s->item=o;
        tx=r->ops.attach_temporary(p,o,r->context);
    }else tx=r->ops.award_common(p,o,r->context);
    if(tx==HD_REWARD_NO_COMMIT)goto clean;
    /* Ownership on uncertain outcome belongs to the native transaction,
     * not this caller. Never retry, refund, reroll, or free it. */
    if(tx!=HD_REWARD_COMMITTED){
        o=NULL;if(s)blocked(s);result=HD_REWARD_AWARD_UNCERTAIN;goto done;
    }
    if(s){
        if(s->item!=o||r->ops.placement(p,o,r->context)!=1){blocked(s);o=NULL;result=HD_REWARD_AWARD_UNCERTAIN;goto done;}
        s->state=HD_REWARD_SLOT_ACTIVE;
    }
    o=NULL;result=HD_REWARD_AWARD_DELIVERED;
    if(r->ops.notice)r->ops.notice(p,kind,0,r->context);
    goto done;
clean:
    free(o);if(s)empty(s);
done:
    r->busy=0;return result;
}
static enum hd_perm_consumable classify(const object *o,void *ctx)
{
    int k=hd_reward_marker_kind(o,NULL,NULL);(void)ctx;
    if(k==HD_REWARD_NOT_MARKED)return HD_CONSUMABLE_OTHER;
    if(k==HD_CATALOG_CANDY)return HD_CONSUMABLE_CANDY;
    if(k==HD_CATALOG_FIREWORK)return HD_CONSUMABLE_FIREWORK;
    return HD_CONSUMABLE_INVALID;
}
static int eligible(const creature *p,enum hd_perm_consumable k,int actor,void *ctx)
{
    hd_reward_runtime *r=ctx;return valid_owner(p)&&r->ops.eligible(p,k,actor,r->context)==1;
}
static int consume(creature *p,object *item,void *ctx)
{
    hd_reward_runtime *r=ctx;
    return same_name(item,p)&&r->ops.consume_common(p,item,r->context)==HD_REWARD_COMMITTED;
}
enum hd_perm_use_result hd_reward_native_use(hd_reward_runtime *r,creature *p,object *o,int target)
{
    enum hd_perm_use_result result;int k=hd_reward_marker_kind(o,NULL,NULL);
    if(k==HD_REWARD_NOT_MARKED)return HD_REWARD_NOT_HANDLED;
    /* Artifact equipment follows the normal, independently gated native
     * equip route; it is not a candy or a firework. */
    if(k>=0&&k<(int)HD_PERM_ARTIFACT_COUNT)
        return hd_reward_artifact_access(r,p,o)?HD_REWARD_NOT_HANDLED:HD_REWARD_REFUSED;
    if(!r||!r->initialized||r->busy||k<0||!p||!same_name(o,p))return HD_REWARD_REFUSED;
    r->busy=1;result=hd_perm_use_consumable(p,o,target,classify,eligible,consume,r);r->busy=0;
    return result;
}
