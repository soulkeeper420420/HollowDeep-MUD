#include "../foundation/region_roam.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
typedef struct {
    hd_roam_snapshot x;
    enum hd_roam_transfer result;
    unsigned calls;
    uint8_t wrong_after,wrong_count;
} fake;
static int snap(void *v,uint32_t id,uint64_t inst,hd_roam_snapshot *out){
    fake *f=v;assert(id==7&&inst==42);*out=f->x;return 1;
}
static enum hd_roam_transfer move(void *v,uint32_t id,uint64_t inst,uint16_t from,uint16_t to){
    fake *f=v;assert(id==7&&inst==42&&from==f->x.room_id);
    ++f->calls;
    if(f->result==HD_ROAM_TRANSFER_MOVED){
        for(size_t i=0;i<f->x.exit_count;i++)if(f->x.exits[i].room_id==to){
            f->x.room_cap=f->x.exits[i].room_cap;
            f->x.room_live=(uint16_t)(f->x.exits[i].room_live+1+f->wrong_count);
        }
        f->x.room_id=f->wrong_after?99:to;
    }
    return f->result;
}
static hd_roam_exit edge(uint16_t id){
    return (hd_roam_exit){id,0,4,1,1,1,1,1,0};
}
static fake base(void){
    fake f;memset(&f,0,sizeof f);
    f.x.rule_id=7;f.x.instance_id=42;f.x.room_id=10;f.x.room_live=1;f.x.room_cap=4;f.x.zone_live=3;f.x.rule_live=1;
    f.x.valid=f.x.alive=f.x.source_in_corridor=f.x.near_players=1;
    f.x.exit_count=1;f.x.exits[0]=edge(11);f.result=HD_ROAM_TRANSFER_MOVED;return f;
}
int main(void){
    hd_roam_policy p={7,26,52,55,2};
    hd_roam_state s={0};fake f=base();hd_roam_host h={&f,snap,move};
    assert(hd_roam_start(&p,&s,42,10,100,0)&&s.not_before==126);
    assert(!hd_roam_start(&p,&s,42,10,100,0));
    assert(hd_roam_tick(&p,&s,&h,0,126,0,0)==HD_ROAM_IDLE&&f.calls==0);
    assert(hd_roam_tick(&p,&s,&h,1,125,0,0)==HD_ROAM_IDLE&&f.calls==0);
    f.x.in_combat=1;
    assert(hd_roam_tick(&p,&s,&h,1,126,0,0)==HD_ROAM_IDLE&&s.not_before==152&&f.calls==0);
    f.x.in_combat=0;f.x.controlled=1;
    assert(hd_roam_tick(&p,&s,&h,1,152,0,0)==HD_ROAM_IDLE&&f.calls==0);
    f.x.controlled=0;f.x.near_players=0;
    assert(hd_roam_tick(&p,&s,&h,1,178,0,0)==HD_ROAM_IDLE&&f.calls==0);
    f.x.near_players=1;
    f.x.exit_count=6;
    for(unsigned i=0;i<6;i++)f.x.exits[i]=edge((uint16_t)(11+i));
    f.x.exits[0].safe=1;f.x.exits[1].ordinary=0;f.x.exits[2].open=0;
    f.x.exits[3].in_corridor=0;f.x.exits[4].same_zone=0;f.x.exits[5].room_live=4;
    assert(hd_roam_tick(&p,&s,&h,1,204,0,0)==HD_ROAM_IDLE&&f.calls==0);
    f.x.exit_count=2;f.x.exits[0]=edge(11);f.x.exits[1]=edge(12);f.x.exits[0].room_live=4;
    f.result=HD_ROAM_TRANSFER_UNCHANGED;
    assert(hd_roam_tick(&p,&s,&h,1,230,0,0)==HD_ROAM_RETRY&&f.calls==1&&s.room_id==10);
    f.result=HD_ROAM_TRANSFER_MOVED;
    assert(hd_roam_tick(&p,&s,&h,1,256,0,0)==HD_ROAM_MOVED&&f.calls==2&&s.room_id==12);
    assert(hd_roam_tick(&p,&s,&h,1,256,0,0)==HD_ROAM_IDLE&&f.calls==2);
    f.x.exits[0]=edge(10);f.x.exit_count=1;f.x.zone_live=56;
    assert(hd_roam_tick(&p,&s,&h,1,282,0,0)==HD_ROAM_IDLE&&f.calls==2);
    f.x.zone_live=3;f.result=HD_ROAM_TRANSFER_UNCERTAIN;
    assert(hd_roam_tick(&p,&s,&h,1,308,0,0)==HD_ROAM_FROZEN&&f.calls==3);
    assert(hd_roam_tick(&p,&s,&h,1,500,0,0)==HD_ROAM_FROZEN&&f.calls==3);
    f=base();s=(hd_roam_state){0};assert(hd_roam_start(&p,&s,42,10,100,0));
    f.x.exit_count=2;f.x.exits[1]=f.x.exits[0];
    assert(hd_roam_tick(&p,&s,&h,1,126,0,0)==HD_ROAM_FROZEN&&f.calls==0);
    f=base();s=(hd_roam_state){0};assert(hd_roam_start(&p,&s,42,10,100,0));
    f.wrong_after=1;
    assert(hd_roam_tick(&p,&s,&h,1,126,0,0)==HD_ROAM_FROZEN&&f.calls==1);
    f=base();s=(hd_roam_state){0};assert(hd_roam_start(&p,&s,42,10,100,0));
    f.wrong_count=1;
    assert(hd_roam_tick(&p,&s,&h,1,126,0,0)==HD_ROAM_FROZEN&&f.calls==1);
    f=base();s=(hd_roam_state){0};assert(!hd_roam_start(&p,&s,42,10,UINT64_MAX,0));
    assert(hd_roam_start(&p,&s,42,10,100,0));
    f.x.safe=1;
    assert(hd_roam_tick(&p,&s,&h,1,126,0,0)==HD_ROAM_FROZEN&&f.calls==0);
    puts("roaming contract: pacing, safe/optional/cross-zone exclusion, combat, full target, unchanged retry, duplicate exits, uncertain transfer and post-move identity passed");
    return 0;
}
