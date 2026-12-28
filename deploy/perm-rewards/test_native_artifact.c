#include "native_artifact.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned checks;
#define CHECK(x) do { ++checks; if (!(x)) { fprintf(stderr,"check %u line %d: %s\n",checks,__LINE__,#x); exit(1); } } while(0)
static hd_art_runtime runtime;
static room floor_room;
static object items[4],corpse;
static creature holder,other;
static otag tag;
static hd_perm_native_snapshot snapshot;
typedef struct { enum hd_perm_removal result; unsigned moves,removes; } context;
static context ctx;
/* Fixture discriminator ONLY. Real private classifier must be based on
 * audited native template/instance metadata; do not use special this way. */
static int kind(const object *o,void *unused)
{
    (void)unused;
    return o->special>=100&&o->special<103?o->special-100:HD_ART_ORDINARY;
}
static int placement(const object *o,enum hd_perm_state state,const creature *p,void *unused)
{
    (void)unused;
    if(state==HD_PERM_CORPSE)return o->parent_obj==&corpse&&!o->parent_crt&&!o->parent_rom;
    if(state==HD_PERM_GROUND)return o->parent_rom==&floor_room&&!o->parent_obj&&!o->parent_crt;
    if(state==HD_PERM_HELD)return p&&o->parent_crt==p&&!o->parent_obj&&!o->parent_rom;
    return 0;
}
static enum hd_perm_removal move(object *o,enum hd_perm_state target,creature *p,void *v)
{
    context *c=v;++c->moves;
    if(c->result!=HD_PERM_REMOVED)return c->result;
    o->parent_obj=NULL;o->parent_rom=NULL;o->parent_crt=NULL;
    if(target==HD_PERM_GROUND)o->parent_rom=&floor_room;
    if(target==HD_PERM_HELD)o->parent_crt=p;
    return HD_PERM_REMOVED;
}
static enum hd_perm_removal remove_item(object *o,creature *p,void *v)
{
    context *c=v;++c->removes;
    if(c->result!=HD_PERM_REMOVED)return c->result;
    if(p)p->first_obj=NULL;
    o->parent_obj=NULL;o->parent_rom=NULL;o->parent_crt=NULL;
    return HD_PERM_REMOVED;
}
static void setup(void)
{
    unsigned i;
    memset(&runtime,0,sizeof runtime);memset(items,0,sizeof items);
    memset(&corpse,0,sizeof corpse);memset(&floor_room,0,sizeof floor_room);
    memset(&holder,0,sizeof holder);memset(&other,0,sizeof other);memset(&tag,0,sizeof tag);
    holder.type=other.type=PLAYER;holder.hpcur=other.hpcur=10; holder.fd=1;other.fd=2;
    for(i=0;i<3;i++){items[i].special=(short)(100+i);items[i].parent_obj=&corpse;}
    strcpy(items[0].name,"test artifact");strcpy(items[3].name,items[0].name);
    ctx=(context){HD_PERM_REMOVED,0,0};
    CHECK(hd_art_init(&runtime,1,1,kind,placement,&ctx));
}
int main(void)
{
    hd_perm_id id,old,id2;
    unsigned i;
    setup();
    CHECK(!hd_art_init(&runtime,2,1,kind,placement,&ctx));
    CHECK(hd_art_begin(&runtime,0,&id));old=id;
    CHECK(!hd_art_begin(&runtime,0,&id2));CHECK(hd_art_begin(&runtime,1,&id2));
    CHECK(hd_art_bind_corpse(&runtime,id,&items[0]));
    CHECK(hd_art_bind_corpse(&runtime,id2,&items[1]));
    CHECK(!hd_art_bind_corpse(&runtime,id,&items[0]));
    CHECK(hd_art_save_classify(&items[0],&runtime)==HD_NATIVE_TEMPORARY);
    CHECK(hd_art_save_classify(&items[3],&runtime)==HD_NATIVE_ORDINARY);
    CHECK(!hd_art_gate(&runtime,&items[0],&holder,11,22,HD_PERM_EQUIP));
    CHECK(hd_art_move_ground(&runtime,id,&items[0],move));
    CHECK(!hd_art_move_ground(&runtime,id,&items[0],move));
    CHECK(hd_art_pickup(&runtime,id,&items[0],&holder,11,22,move));
    CHECK(!hd_art_pickup(&runtime,id,&items[0],&other,12,23,move));
    CHECK(ctx.moves==2);
    for(i=HD_PERM_EQUIP;i<=HD_PERM_STEAL;i++)
        CHECK(hd_art_gate(&runtime,&items[0],&holder,11,22,(enum hd_perm_action)i)==(i<=HD_PERM_USE));
    CHECK(!hd_art_gate(&runtime,&items[0],&other,11,22,HD_PERM_EQUIP));
    CHECK(!hd_art_gate(&runtime,&items[0],&holder,11,23,HD_PERM_EQUIP));
    F_SET(&holder,PALIAS);CHECK(!hd_art_gate(&runtime,&items[0],&holder,11,22,HD_PERM_EQUIP));F_CLR(&holder,PALIAS);
    CHECK(hd_art_gate(&runtime,&items[3],&holder,11,22,HD_PERM_SAVE));
    CHECK(!hd_perm_native_storage_allowed(&items[0],hd_art_save_classify,&runtime));
    tag.obj=&items[0];holder.first_obj=&tag;
    CHECK(hd_perm_native_snapshot_build(&holder,&snapshot,hd_art_save_classify,&runtime));
    CHECK(snapshot.omitted==1&&snapshot.roots==0);
    CHECK(!hd_art_expire(&runtime,id,&items[0],&other,11,22,remove_item));
    CHECK(runtime.leases.slots[0].state==HD_PERM_BLOCKED);
    /* New test boot, clean physical state only. Direct corpse loot. */
    setup();CHECK(hd_art_begin(&runtime,0,&id));CHECK(hd_art_bind_corpse(&runtime,id,&items[0]));
    CHECK(hd_art_pickup(&runtime,id,&items[0],&holder,11,22,move));
    tag.obj=&items[0];holder.first_obj=&tag;
    CHECK(!hd_art_expire(&runtime,id,&items[0],&holder,11,23,remove_item));
    ctx.result=HD_PERM_NOT_REMOVED;CHECK(!hd_art_expire(&runtime,id,&items[0],&holder,11,22,remove_item));
    CHECK(hd_art_gate(&runtime,&items[0],&holder,11,22,HD_PERM_EQUIP));
    ctx.result=HD_PERM_REMOVED;CHECK(hd_art_expire(&runtime,id,&items[0],&holder,11,22,remove_item));
    CHECK(!holder.first_obj&&!runtime.instances[0]&&runtime.leases.slots[0].state==HD_PERM_IDLE);
    old=id;CHECK(hd_art_begin(&runtime,0,&id));CHECK(id.serial>old.serial);
    items[0].parent_obj=&corpse;CHECK(hd_art_bind_corpse(&runtime,id,&items[0]));
    CHECK(!hd_art_expire(&runtime,old,&items[0],NULL,0,0,remove_item));
    CHECK(!hd_art_move_ground(&runtime,old,&items[0],move));
    CHECK(hd_art_expire(&runtime,id,&items[0],NULL,0,0,remove_item));
    setup();CHECK(hd_art_begin(&runtime,0,&id));CHECK(hd_art_abort_uncreated(&runtime,id,HD_PERM_REMOVED));
    CHECK(hd_art_begin(&runtime,0,&id));CHECK(!hd_art_abort_uncreated(&runtime,id,HD_PERM_UNCERTAIN));
    CHECK(!hd_art_begin(&runtime,0,&id));
    setup();CHECK(hd_art_begin(&runtime,0,&id));
    CHECK(!hd_art_bind_corpse(&runtime,id,&items[3]));CHECK(runtime.leases.slots[0].state==HD_PERM_BLOCKED);
    CHECK(hd_art_save_classify(&items[3],&runtime)==HD_NATIVE_UNKNOWN);
    setup();CHECK(hd_art_begin(&runtime,0,&id));CHECK(hd_art_bind_corpse(&runtime,id,&items[0]));
    ctx.result=HD_PERM_UNCERTAIN;CHECK(!hd_art_move_ground(&runtime,id,&items[0],move));
    CHECK(!hd_art_begin(&runtime,0,&id2));CHECK(hd_art_save_classify(&items[0],&runtime)==HD_NATIVE_UNKNOWN);
    setup();CHECK(hd_art_begin(&runtime,0,&id));CHECK(hd_art_bind_corpse(&runtime,id,&items[0]));
    items[3]=items[0]; /* forged clone inherits marker but lacks exact instance */
    CHECK(hd_art_save_classify(&items[3],&runtime)==HD_NATIVE_UNKNOWN);
    CHECK(!hd_art_gate(&runtime,&items[3],&holder,11,22,HD_PERM_SAVE));
    CHECK(!hd_perm_native_storage_allowed(&items[3],hd_art_save_classify,&runtime));
    printf("%u native artifact lifecycle checks passed\n",checks);
    return 0;
}
