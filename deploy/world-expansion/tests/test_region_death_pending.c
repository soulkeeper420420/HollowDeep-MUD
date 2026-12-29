#define _POSIX_C_SOURCE 200809L
#include "../foundation/region_population.h"
#include <assert.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <unistd.h>
typedef struct {unsigned attaches;} fake;
static int snap(void *ctx,const hd_population_binding *b,hd_spawn_population *out){
    (void)ctx;(void)b;*out=(hd_spawn_population){1,0,0,0,0,1};return 1;
}
static enum hd_attach_result attach(void *ctx,const hd_population_binding *b,uint32_t id,uint8_t n,uint64_t gen){
    fake *f=ctx;(void)b;(void)id;assert(n==1&&gen);++f->attaches;return HD_ATTACH_ALL;
}
int main(void){
    char path[]="/tmp/hd-death-pending.XXXXXX";
    uint32_t ids[]={7,8};
    uint64_t due=0;
    hd_clock_entry e;
    hd_population_binding b={100,0,20,{7,4800,6600,4,8,1,1,1,HD_APEX,0}};
    hd_population_state state={{7,0},0};
    fake f={0};hd_population_host h={&f,snap,attach};
    int dir,ss,child,ws;
    assert(mkdtemp(path));dir=open(path,O_RDONLY|O_DIRECTORY);assert(dir>=0);
    assert(hd_clock_commission(dir,ids,2,100)==HD_CLOCK_OK);
    assert(hd_population_tick(&b,&state,&h,dir,1,100,0,9999,0)==HD_POP_SPAWNED&&f.attaches==1);
    assert(!hd_population_death_prepare(&b,&state,dir,1,200,0,0,&due));
    assert(hd_population_death_prepare(&b,&state,dir,1,200,0,1,&due)&&due==5000);
    assert(!hd_population_death_prepare(&b,&state,dir,1,300,900,1,&due)&&due==5000);
    assert(hd_clock_read(dir,7,&e)==HD_CLOCK_OK&&e.state==HD_CLOCK_DEATH_PENDING&&e.generation==1&&e.due==5000);
    /* Simulate crash after intent and a fresh process open, before native
     * canonical durable receipt. No reward authority here; remain shut. */
    close(dir);dir=open(path,O_RDONLY|O_DIRECTORY);state=(hd_population_state){{7,0},0};
    assert(hd_population_tick(&b,&state,&h,dir,1,999999,0,9999,0)==HD_POP_IDLE&&f.attaches==1);
    assert(hd_clock_claim(dir,7,999999,&e)==HD_CLOCK_BLOCKED);
    assert(hd_clock_death(dir,7,1,400,4800)==HD_CLOCK_BLOCKED);
    assert(hd_clock_cancel_absent(dir,7,1,400,13)==HD_CLOCK_BLOCKED);
    assert(!hd_population_death_confirm(&b,&state,dir,1,5000,0,1));
    assert(!hd_population_death_confirm(&b,&state,dir,1,5000,1,0));
    assert(!hd_population_death_confirm(&b,&state,dir,1,5001,1,1));
    assert(!hd_population_death_confirm(&b,&state,dir,2,5000,1,1));
    assert(hd_clock_read(dir,7,&e)==HD_CLOCK_OK&&e.state==HD_CLOCK_DEATH_PENDING);
    assert(hd_clock_claim(dir,8,100,&e)==HD_CLOCK_OK); /* unrelated clock */
    child=fork();assert(child>=0);
    if(child==0){int z=hd_clock_death_prepare(dir,8,1,300,120);_exit(z==HD_CLOCK_OK?0:z==HD_CLOCK_BLOCKED?1:2);}
    ss=hd_clock_death_prepare(dir,8,1,300,120);assert(ss==HD_CLOCK_OK||ss==HD_CLOCK_BLOCKED);
    assert(waitpid(child,&ws,0)==child&&WIFEXITED(ws));
    assert((ss==HD_CLOCK_OK&&WEXITSTATUS(ws)==1)||(ss==HD_CLOCK_BLOCKED&&WEXITSTATUS(ws)==0));
    /* Test host provides assumed verified receipt/absence, not real reward. */
    assert(hd_population_death_confirm(&b,&state,dir,1,5000,1,1));
    assert(!hd_population_death_confirm(&b,&state,dir,1,5000,1,1));
    assert(hd_clock_read(dir,7,&e)==HD_CLOCK_OK&&e.state==HD_CLOCK_WAIT&&e.due==5000);
    assert(hd_population_tick(&b,&state,&h,dir,1,4999,0,9999,0)==HD_POP_IDLE&&f.attaches==1);
    assert(hd_population_tick(&b,&state,&h,dir,1,5000,0,9999,0)==HD_POP_SPAWNED&&f.attaches==2);
    assert(!hd_population_death_confirm(&b,&state,dir,1,5000,1,1));
    assert(!hd_population_death_prepare(&b,&state,dir,1,5100,0,1,&due));
    assert(hd_clock_read(dir,8,&e)==HD_CLOCK_OK&&e.state==HD_CLOCK_DEATH_PENDING&&e.due==420);
    unlinkat(dir,"hd-region-clocks.v1",0);unlinkat(dir,"hd-region-clocks.lock",0);close(dir);assert(!rmdir(path));
    puts("durable pending death: crash/reopen, no duplicate delivery authority, exact receipt and absence gates, independent timers, concurrent prepare and original due passed");
    return 0;
}
