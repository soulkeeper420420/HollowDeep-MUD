#include "policy.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned checks;
#define CHECK(x) do{++checks;if(!(x)){fprintf(stderr,"Perm policy failure %d: %s\n",__LINE__,#x);exit(1);}}while(0)
int main(void)
{
    hd_perm_kill k={1,1,1,1,1,1,0}, bad;
    unsigned totals[4],r,c,mask,i;
    hd_perm_lease l={101,0,0,0,0,HD_PERM_IDLE},before;
    hd_perm_id id={101,1,0},stale,wrong;
    hd_perm_registry registry={0};
    for(c=0;c<3;c++)for(mask=0;mask<=7;mask++){
        memset(totals,0,sizeof totals);
        for(r=1;r<=HD_PERM_ROLL_MAX;r++)totals[hd_perm_roll(&k,r,c,mask)]++;
        CHECK(totals[HD_PERM_ARTIFACT]==((mask&(1u<<c))?25u:0u));
        CHECK(totals[HD_PERM_FIREWORK]==300u);
        CHECK(totals[HD_PERM_CANDY]==500u);
        CHECK(totals[HD_PERM_NONE]==10000u-totals[HD_PERM_ARTIFACT]-800u);
    }
    bad=k;bad.true_permanent=0;
    for(r=1;r<=HD_PERM_ROLL_MAX;r++)CHECK(hd_perm_roll(&bad,r,0,7)==HD_PERM_NONE);
    bad=k;bad.registered_origin=0;CHECK(hd_perm_roll(&bad,1,0,7)==HD_PERM_NONE);
    bad=k;bad.fresh_death=0;CHECK(hd_perm_roll(&bad,26,0,7)==HD_PERM_NONE);
    bad=k;bad.same_room=0;CHECK(hd_perm_roll(&bad,326,0,7)==HD_PERM_NONE);
    bad=k;bad.credited_adventurer=0;CHECK(hd_perm_roll(&bad,1,0,7)==HD_PERM_NONE);
    bad=k;bad.ordinary_combat=0;CHECK(hd_perm_roll(&bad,1,0,7)==HD_PERM_NONE);
    bad=k;bad.excluded_actor=1;CHECK(hd_perm_roll(&bad,1,0,7)==HD_PERM_NONE);
    bad=k;bad.true_permanent=2;CHECK(hd_perm_roll(&bad,1,0,7)==HD_PERM_NONE);
    CHECK(hd_perm_roll(&k,0,0,7)==HD_PERM_NONE);
    CHECK(hd_perm_roll(&k,10001,0,7)==HD_PERM_NONE);
    CHECK(hd_perm_roll(&k,1,3,7)==HD_PERM_NONE);
    CHECK(hd_perm_roll(&k,1,0,8)==HD_PERM_NONE);
    CHECK(hd_perm_roll(NULL,1,0,7)==HD_PERM_NONE);
    CHECK(hd_perm_valid(&l));
    CHECK(hd_perm_reserve(&l,id));
    CHECK(l.state==HD_PERM_CORPSE);
    before=l;CHECK(!hd_perm_reserve(&l,id));CHECK(!memcmp(&l,&before,sizeof l));
    CHECK(!hd_perm_pickup(&l,id,7,2));
    CHECK(!hd_perm_allowed(&l,id,7,2,HD_PERM_SAVE));
    CHECK(hd_perm_release(&l,id));
    CHECK(!hd_perm_release(&l,id));
    CHECK(!hd_perm_pickup(&l,id,0,2));
    CHECK(hd_perm_pickup(&l,id,7,2));
    CHECK(l.state==HD_PERM_HELD && l.owner==7);
    CHECK(!hd_perm_pickup(&l,id,8,3));
    for(i=HD_PERM_EQUIP;i<=HD_PERM_STEAL;i++){
        CHECK(hd_perm_allowed(&l,id,7,2,(enum hd_perm_action)i)==(i<=HD_PERM_USE));
        CHECK(!hd_perm_allowed(&l,id,7,3,(enum hd_perm_action)i));
        CHECK(!hd_perm_allowed(&l,id,8,2,(enum hd_perm_action)i));
    }
    CHECK(!hd_perm_allowed(&l,id,7,2,(enum hd_perm_action)999));
    before=l;
    CHECK(!hd_perm_retire(&l,id,7,3,HD_PERM_REMOVED));
    CHECK(!hd_perm_retire(&l,id,7,2,HD_PERM_NOT_REMOVED));
    CHECK(!memcmp(&l,&before,sizeof l));
    CHECK(hd_perm_retire(&l,id,7,2,HD_PERM_REMOVED));
    CHECK(l.state==HD_PERM_IDLE&&l.serial==1&&l.owner==0);
    stale=id;id.serial=2;
    CHECK(!hd_perm_reserve(&l,stale));
    CHECK(hd_perm_reserve(&l,id));
    CHECK(!hd_perm_release(&l,stale));
    wrong=id;wrong.kind=1;CHECK(!hd_perm_release(&l,wrong));
    CHECK(hd_perm_retire(&l,id,0,0,HD_PERM_REMOVED)); /* corpse decay confirmed removed */
    id.serial=3;CHECK(hd_perm_reserve(&l,id));CHECK(hd_perm_release(&l,id));
    CHECK(hd_perm_retire(&l,id,0,0,HD_PERM_REMOVED)); /* ground cleanup confirmed */
    id.serial=4;CHECK(hd_perm_reserve(&l,id));CHECK(hd_perm_release(&l,id));
    CHECK(hd_perm_pickup(&l,id,7,2));
    CHECK(!hd_perm_retire(&l,id,7,2,HD_PERM_UNCERTAIN));CHECK(l.state==HD_PERM_BLOCKED);
    CHECK(!hd_perm_allowed(&l,id,7,2,HD_PERM_USE));
    id.serial=5;CHECK(!hd_perm_reserve(&l,id));
    CHECK(!hd_perm_new_epoch(&l,102,0));
    CHECK(!hd_perm_new_epoch(&l,101,1));
    CHECK(hd_perm_new_epoch(&l,102,1));CHECK(l.state==HD_PERM_IDLE&&l.serial==0);
    CHECK(!hd_perm_reserve(&l,id));id.epoch=102;id.serial=1;
    CHECK(hd_perm_reserve(&l,id));CHECK(hd_perm_release(&l,id));
    CHECK(hd_perm_pickup(&l,id,7,3));CHECK(!hd_perm_allowed(&l,id,7,2,HD_PERM_EQUIP));
    CHECK(!hd_perm_allowed(&l,id,7,3,HD_PERM_SAVE));
    CHECK(hd_perm_new_epoch(&l,103,1)); /* startup only after no-save proof */
    CHECK(l.state==HD_PERM_IDLE&&l.owner==0);
    CHECK(!hd_perm_registry_init(&registry,1,0));
    CHECK(!hd_perm_registry_valid(&registry));
    CHECK(hd_perm_available_mask(&registry)==0);
    CHECK(hd_perm_registry_init(&registry,500,1));
    CHECK(hd_perm_available_mask(&registry)==7);
    for(i=0;i<HD_PERM_ARTIFACT_COUNT;i++){
        id.epoch=500;id.kind=i;id.serial=1;
        CHECK(hd_perm_registry_reserve(&registry,id));
        CHECK(!hd_perm_registry_reserve(&registry,id));
        CHECK(!hd_perm_registry_reserve(&registry,(hd_perm_id){500,2,i}));
        CHECK(!(hd_perm_available_mask(&registry)&(1u<<i)));
        CHECK(hd_perm_roll(&k,1,i,hd_perm_available_mask(&registry))==HD_PERM_NONE);
        CHECK(hd_perm_registry_valid(&registry));
    }
    CHECK(hd_perm_available_mask(&registry)==0);
    CHECK(hd_perm_retire(&registry.slots[1],(hd_perm_id){500,1,1},0,0,HD_PERM_REMOVED));
    CHECK(hd_perm_available_mask(&registry)==2);
    CHECK(hd_perm_registry_reserve(&registry,(hd_perm_id){500,2,1}));
    CHECK(hd_perm_available_mask(&registry)==0);
    CHECK(!hd_perm_registry_new_epoch(&registry,500,1));
    CHECK(!hd_perm_registry_new_epoch(&registry,501,0));
    CHECK(hd_perm_registry_new_epoch(&registry,501,1));
    CHECK(hd_perm_available_mask(&registry)==7);
    registry.slots[1].kind=0;
    CHECK(!hd_perm_registry_valid(&registry)&&hd_perm_available_mask(&registry)==0);
    CHECK(!hd_perm_registry_reserve(&registry,(hd_perm_id){501,1,0}));
    printf("Permanent bonus and temporary artifact policy: %u checks passed\n",checks);
    return 0;
}
