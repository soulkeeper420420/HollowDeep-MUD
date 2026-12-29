#define _POSIX_C_SOURCE 200809L
#include "../foundation/region_population.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <fcntl.h>
typedef struct {
    hd_spawn_population p;
    unsigned calls,quantity,template_id;
    uint64_t generation;
    enum hd_attach_result result;
} fake;
static int snapshot(void *ctx,const hd_population_binding *b,hd_spawn_population *p){
    fake *f=ctx;assert(b->room_id);*p=f->p;return 1;
}
static enum hd_attach_result attach(void *ctx,const hd_population_binding *b,uint32_t id,uint8_t n,uint64_t gen){
    fake *f=ctx;assert(b->room_id);f->calls++;f->quantity=n;f->template_id=id;f->generation=gen;
    if(f->result==HD_ATTACH_ALL){f->p.room_live+=n;f->p.zone_live+=n;f->p.rule_live+=n;}
    return f->result;
}
int main(void){
    char path[]="/tmp/hd-pop-test.XXXXXX";
    uint32_t ids[]={2,3};
    int fd;
    hd_clock_entry e;
    fake f={{1,0,0,0,0,1},0,0,0,0,HD_ATTACH_ALL};
    hd_population_host h={&f,snapshot,attach};
    hd_population_binding normal={101,102,1,{1,20,45,4,6,4,2,2,HD_LOCAL,25}};
    hd_population_binding apex={103,0,2,{2,4800,6600,4,6,1,1,1,HD_APEX,0}};
    hd_population_binding permanent={104,0,3,{3,120,180,4,6,1,1,1,HD_PERMANENT,0}};
    hd_population_state n={{1,0},0},a={{2,0},0},p={{3,0},0};
    assert(mkdtemp(path));fd=open(path,O_RDONLY|O_DIRECTORY);assert(fd>=0);
    assert(hd_clock_commission(fd,ids,2,100)==HD_CLOCK_OK);
    assert(hd_population_tick(&normal,&n,&h,fd,0,100,0,0,0)==HD_POP_IDLE&&f.calls==0);
    f.p.safe=1;assert(hd_population_tick(&normal,&n,&h,fd,1,100,0,0,0)==HD_POP_IDLE);f.p.safe=0;
    f.p.players=0;assert(hd_population_tick(&normal,&n,&h,fd,1,100,0,0,0)==HD_POP_IDLE);f.p.players=2;
    f.p.zone_live=5;assert(hd_population_tick(&normal,&n,&h,fd,1,100,0,0,0)==HD_POP_IDLE&&f.calls==0);
    f.p.zone_live=0;assert(hd_population_tick(&normal,&n,&h,fd,1,100,0,24,0)==HD_POP_SPAWNED);
    assert(f.calls==1&&f.quantity==2&&f.template_id==102&&f.generation==0&&n.clock.not_before==120);
    assert(hd_population_tick(&normal,&n,&h,fd,1,119,0,25,0)==HD_POP_IDLE);
    f.result=HD_ATTACH_ABSENT;assert(hd_population_tick(&normal,&n,&h,fd,1,120,0,25,0)==HD_POP_RETRY&&n.clock.not_before==140);
    f.result=HD_ATTACH_UNCERTAIN;assert(hd_population_tick(&normal,&n,&h,fd,1,140,0,25,0)==HD_POP_FROZEN);
    assert(hd_population_tick(&normal,&n,&h,fd,1,200,0,25,0)==HD_POP_FROZEN&&f.calls==3);
    f.p=(hd_spawn_population){2,0,0,0,0,1};f.result=HD_ATTACH_ALL;
    assert(hd_population_tick(&apex,&a,&h,fd,1,100,0,9999,0)==HD_POP_SPAWNED&&f.generation==1);
    assert(hd_population_tick(&apex,&a,&h,fd,1,101,0,9999,0)==HD_POP_IDLE);
    assert(!hd_population_death_gate(&apex,&a,fd,1,200,0,0));
    assert(hd_population_death_gate(&apex,&a,fd,1,200,0,1));
    assert(!hd_population_death_gate(&apex,&a,fd,1,200,0,1));
    assert(hd_clock_read(fd,2,&e)==HD_CLOCK_OK&&e.due==5000);
    f.p=(hd_spawn_population){1,0,0,0,0,1};
    assert(hd_population_tick(&apex,&a,&h,fd,1,4999,0,9999,0)==HD_POP_IDLE);
    f.result=HD_ATTACH_ABSENT;
    assert(hd_population_tick(&permanent,&p,&h,fd,1,250,0,9999,0)==HD_POP_RETRY);
    assert(hd_clock_read(fd,3,&e)==HD_CLOCK_OK&&e.due==263);
    f.result=HD_ATTACH_ALL;
    assert(hd_population_tick(&permanent,&p,&h,fd,1,263,0,9999,0)==HD_POP_SPAWNED&&f.generation==2);
    /* Restart with an unresolved ACTIVE entry never duplicates a permanent. */
    close(fd);fd=open(path,O_RDONLY|O_DIRECTORY);p=(hd_population_state){{3,0},0};
    f.p=(hd_spawn_population){1,0,0,0,0,1};f.result=HD_ATTACH_ALL;
    unsigned calls=f.calls;
    assert(hd_population_tick(&permanent,&p,&h,fd,1,99999,0,9999,0)==HD_POP_IDLE&&f.calls==calls);
    assert(hd_population_tick(&apex,&a,&h,fd,1,5000,0,9999,0)==HD_POP_SPAWNED&&f.generation==2);
    assert(!hd_population_death_gate(&apex,&a,fd,1,5100,0,1));
    /* Unowned live persistent native blocks creation rather than duplicating. */
    assert(hd_population_death_gate(&apex,&a,fd,2,5100,0,1));
    assert(hd_population_tick(&apex,&a,&h,fd,1,10000,0,9999,0)==HD_POP_FROZEN);
    unlinkat(fd,"hd-region-clocks.v1",0);unlinkat(fd,"hd-region-clocks.lock",0);close(fd);assert(!rmdir(path));
    puts("population adapter: disabled/safe, caps, pacing, rare binding, atomic attach, durable claim, independent death gate and restart passed");
}
