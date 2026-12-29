#define _POSIX_C_SOURCE 200809L
#include "region_population_recoverable.h"
#include <assert.h>
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
typedef struct {unsigned tries,death,captures,proofs,live;enum hd_attach_result result;int evidence;} fake;
static int snap(void *v,const hd_population_binding *b,hd_spawn_population *p){
    fake *f=v;(void)b;*p=(hd_spawn_population){1,f->live,f->live,f->live,0,1};return 1;
}
static enum hd_attach_result attach(void *v,const hd_population_binding *b,uint32_t id,uint8_t count,uint64_t gen){
    fake *f=v;assert(id==b->template_id&&count==1&&gen);f->tries++;
    if(f->result==HD_ATTACH_ALL)f->live=1;
    return f->result;
}
static int capture(void *v,const hd_noattach_certificate *c,unsigned char out[32]){
    fake *f=v;f->captures++;assert(c->retry_seconds==13&&c->generation&&c->template_id==501);
    if(!f->evidence)return HD_DEATH_PROOF_UNCERTAIN;
    out[0]=7;return HD_DEATH_PROOF_EXACT;
}
static int proof(void *v,const hd_noattach_certificate *c){fake *f=v;f->proofs++;return f->evidence&&c->evidence[0]==7?1:0;}
static int player(void *v,const hd_death_plan *p,const hd_death_recipient *r){fake *f=v;(void)p;(void)r;f->death++;return 1;}
static int corpse(void *v,const hd_death_plan *p){fake *f=v;(void)p;f->death++;return 1;}
int main(int argc,char **argv){
    int d;hd_clock_entry e;hd_noattach_certificate c;
    uint32_t ids[]={1,2,3};fake f={0};hd_population_host h={&f,snap,attach};
    hd_death_authority death={&f,player,corpse,corpse};hd_population_cancel_host cancel={&f,capture,{&f,proof}};
    hd_population_binding b={501,0,901,{1,4800,6600,4,8,1,1,1,HD_APEX,0}};
    hd_population_state s={{1,0},0};
    assert(argc==2);d=open(argv[1],O_RDONLY|O_DIRECTORY|O_NOFOLLOW);assert(d>=0);
    assert(hd_clock_commission(d,ids,3,100)==HD_CLOCK_OK);
    f.result=HD_ATTACH_ABSENT;f.evidence=1;
    assert(hd_population_recoverable_tick(&b,&s,&h,&death,&cancel,d,0,100)==HD_POP_IDLE&&f.tries==0);
    assert(hd_population_recoverable_tick(&b,&s,&h,&death,&cancel,d,1,100)==HD_POP_RETRY&&f.tries==1&&f.captures==1);
    assert(hd_noattach_read(d,1,1,&c)==HD_DEATH_OK);
    close(d);d=open(argv[1],O_RDONLY|O_DIRECTORY|O_NOFOLLOW);assert(d>=0);
    s=(hd_population_state){{1,0},0};f.result=HD_ATTACH_ALL;
    assert(hd_population_recoverable_tick(&b,&s,&h,&death,&cancel,d,1,112)==HD_POP_IDLE&&f.tries==1);
    assert(hd_population_recoverable_tick(&b,&s,&h,&death,&cancel,d,1,113)==HD_POP_SPAWNED&&f.tries==2&&f.live==1);
    assert(hd_population_recoverable_tick(&b,&s,&h,&death,&cancel,d,1,114)==HD_POP_IDLE&&f.tries==2);
    assert(hd_clock_read(d,1,&e)==HD_CLOCK_OK&&e.state==HD_CLOCK_ACTIVE&&e.generation==2);
    assert(f.death==0);
    b.policy.rule_id=2;s=(hd_population_state){{2,0},0};f.live=0;f.result=HD_ATTACH_UNCERTAIN;
    assert(hd_population_recoverable_tick(&b,&s,&h,&death,&cancel,d,1,100)==HD_POP_FROZEN&&f.captures==1);
    s=(hd_population_state){{2,0},0};f.result=HD_ATTACH_ALL;
    assert(hd_population_recoverable_tick(&b,&s,&h,&death,&cancel,d,1,1000)==HD_POP_IDLE&&f.tries==3);
    assert(hd_noattach_read(d,2,1,&c)==HD_DEATH_NOT_READY);
    b.policy.rule_id=3;s=(hd_population_state){{3,0},0};f.result=HD_ATTACH_ABSENT;f.evidence=0;
    assert(hd_population_recoverable_tick(&b,&s,&h,&death,&cancel,d,1,100)==HD_POP_FROZEN);
    assert(hd_clock_read(d,3,&e)==HD_CLOCK_OK&&e.state==HD_CLOCK_ACTIVE&&e.generation==1);
    assert(f.death==0);close(d);puts("RECOVERABLE_POPULATION_FIXTURE_PASS one retry, no reward, partial and absent-without-evidence fenced");return 0;
}
