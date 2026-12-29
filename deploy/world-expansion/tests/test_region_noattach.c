#define _POSIX_C_SOURCE 200809L
#include "region_receipt.h"
#include <assert.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
/* Synthetic native attempt evidence, not actual native absence proof. */
typedef struct {int status;unsigned death_checks,never_checks;} host;
static int cut,directory_failure,dir_calls;
int __real_linkat(int,const char *,int,const char *,int);
int __real_fsync(int);
int __wrap_linkat(int a,const char *b,int c,const char *d,int flags){
    int s;if(cut==1)_exit(91);
    s=__real_linkat(a,b,c,d,flags);if(cut==2&&!s)_exit(92);return s;
}
int __wrap_fsync(int f){struct stat st;if(!fstat(f,&st)&&S_ISDIR(st.st_mode)&&++dir_calls==directory_failure){errno=EIO;return -1;}return __real_fsync(f);}
static int never(void *v,const hd_noattach_certificate *c){
    host *h=v;h->never_checks++;return c->evidence[0]==7?h->status:HD_DEATH_PROOF_CONFLICT;
}
static int player(void *v,const hd_death_plan *p,const hd_death_recipient *r){host *h=v;(void)p;(void)r;h->death_checks++;return 1;}
static int corpse(void *v,const hd_death_plan *p){host *h=v;h->death_checks++;return p->corpse[0]==2?1:0;}
static int absent(void *v,const hd_death_plan *p){host *h=v;(void)p;h->death_checks++;return 1;}
static hd_noattach_certificate cert(uint32_t rule,uint64_t gen){
    hd_noattach_certificate c;memset(&c,0,sizeof c);c.rule_id=rule;c.template_id=501;c.room_id=901;
    c.generation=gen;c.observed_at=200;c.retry_seconds=13;c.evidence[0]=7;return c;
}
static void state(int dir,unsigned rule,unsigned kind,uint64_t gen,uint64_t due){
    hd_clock_entry e;assert(hd_clock_read(dir,rule,&e)==HD_CLOCK_OK&&e.state==kind&&e.generation==gen&&e.due==due);
}
static int childcode(pid_t c){int w;assert(waitpid(c,&w,0)==c&&WIFEXITED(w));return WEXITSTATUS(w);}
static void reopen(int *d,const char *path){close(*d);*d=open(path,O_RDONLY|O_DIRECTORY|O_NOFOLLOW);assert(*d>=0);}
int main(int argc,char **argv){
    int d;unsigned i,k;const uint32_t ids[]={1,2,3,4,5,6,7,8,9,10};
    hd_noattach_certificate c,q;hd_death_plan p;hd_clock_entry e;pid_t child,c2;
    host h={HD_DEATH_PROOF_EXACT,0,0};hd_death_authority death={&h,player,corpse,absent};hd_noattach_authority na={&h,never};
    assert(argc==2);d=open(argv[1],O_RDONLY|O_DIRECTORY|O_NOFOLLOW);assert(d>=0);
    assert(hd_clock_commission(d,ids,10,100)==HD_CLOCK_OK);
    for(i=1;i<=10;i++)assert(hd_death_guarded_claim_recoverable(d,i,100,&death,&na,&e)==HD_DEATH_OK&&e.generation==1);
    c=cert(1,1);h.status=HD_DEATH_PROOF_UNCERTAIN;
    assert(hd_noattach_cancel(d,&c,&na)==HD_DEATH_UNCERTAIN);state(d,1,HD_CLOCK_ACTIVE,1,0);
    assert(hd_noattach_read(d,1,1,&q)==HD_DEATH_NOT_READY);
    h.status=HD_DEATH_PROOF_ABSENT;assert(hd_noattach_cancel(d,&c,&na)==HD_DEATH_NOT_READY);
    h.status=HD_DEATH_PROOF_EXACT;assert(hd_noattach_cancel(d,&c,&na)==HD_DEATH_OK);
    assert(hd_death_plan_read(d,1,1,&p)==HD_DEATH_NOT_READY);state(d,1,HD_CLOCK_WAIT,1,213);
    reopen(&d,argv[1]);assert(hd_noattach_read(d,1,1,&q)==HD_DEATH_OK&&q.observed_at==200&&q.retry_seconds==13);
    assert(hd_noattach_cancel(d,&c,&na)==HD_DEATH_EXISTS);
    q=c;q.retry_seconds=14;assert(hd_noattach_cancel(d,&q,&na)==HD_DEATH_BLOCKED);
    assert(hd_death_guarded_claim_recoverable(d,1,212,&death,&na,&e)==HD_DEATH_BLOCKED);
    assert(hd_death_guarded_claim(d,1,213,&death,&e)==HD_DEATH_NOT_READY);
    h.status=HD_DEATH_PROOF_CONFLICT;assert(hd_death_guarded_claim_recoverable(d,1,213,&death,&na,&e)==HD_DEATH_CONFLICT);
    h.status=HD_DEATH_PROOF_EXACT;assert(hd_death_guarded_claim_recoverable(d,1,213,&death,&na,&e)==HD_DEATH_OK&&e.generation==2);
    assert(hd_death_guarded_claim_recoverable(d,1,999,&death,&na,&e)==HD_DEATH_BLOCKED);
    assert(hd_noattach_cancel(d,&c,&na)==HD_DEATH_BLOCKED);
    assert(h.death_checks==0); /* failed attach never enters death/payout/loot proof */
    /* Certificate creation or clock rename uncertain, then exact recovery. */
    for(i=2;i<=3;i++){
        c=cert(i,1);dir_calls=0;directory_failure=(int)i-1;
        assert(hd_noattach_cancel(d,&c,&na)==HD_DEATH_UNCERTAIN);directory_failure=0;
        state(d,i,i==2?HD_CLOCK_ACTIVE:HD_CLOCK_WAIT,1,i==2?0:213);
        reopen(&d,argv[1]);assert(hd_noattach_read(d,i,1,&q)==HD_DEATH_OK);
        assert(hd_noattach_cancel(d,&q,&na)==(i==2?HD_DEATH_OK:HD_DEATH_EXISTS));
        state(d,i,HD_CLOCK_WAIT,1,213);
        assert(hd_death_guarded_claim_recoverable(d,i,213,&death,&na,&e)==HD_DEATH_OK&&e.generation==2);
    }
    for(i=4;i<=5;i++){
        c=cert(i,1);child=fork();assert(child>=0);
        if(!child){cut=(int)i-3;(void)hd_noattach_cancel(d,&c,&na);_exit(99);}
        assert(childcode(child)==87+(int)i);state(d,i,HD_CLOCK_ACTIVE,1,0);
        assert(hd_noattach_read(d,i,1,&q)==(i==4?HD_DEATH_NOT_READY:HD_DEATH_CORRUPT));
        if(i==5)assert(hd_noattach_cancel(d,&c,&na)==HD_DEATH_CORRUPT);
    }
    /* Legacy naked cancellation cannot be adopted as new authoritative evidence. */
    c=cert(6,1);assert(hd_clock_cancel_absent(d,6,1,200,13)==HD_CLOCK_OK);
    assert(hd_noattach_cancel(d,&c,&na)==HD_DEATH_BLOCKED);
    assert(hd_death_guarded_claim_recoverable(d,6,213,&death,&na,&e)==HD_DEATH_NOT_READY);
    /* Real death with deliberate signature miss remains a real reward path. */
    assert(hd_clock_death_prepare(d,7,1,200,180)==HD_CLOCK_OK);
    c=cert(7,1);assert(hd_noattach_cancel(d,&c,&na)==HD_DEATH_BLOCKED);
    memset(&p,0,sizeof p);p.rule_id=7;p.template_id=501;p.room_id=901;p.generation=1;p.due=380;p.plan_id[0]=7;
    p.corpse[0]=2;p.count=1;p.recipients[0].actor[0]=1;p.recipients[0].before[0]=1;p.recipients[0].after[0]=2;p.recipients[0].xp=1;
    assert(hd_death_plan_prepare(d,&p)==HD_DEATH_OK);k=h.never_checks;
    assert(hd_death_plan_confirm(d,7,1,&death)==HD_DEATH_OK);
    assert(hd_death_guarded_claim_recoverable(d,7,380,&death,&na,&e)==HD_DEATH_OK&&e.generation==2);
    assert(h.death_checks==6&&h.never_checks==k);
    /* Two equivalent certifications serialize and only one retry generation. */
    c=cert(8,1);child=fork();assert(child>=0);if(!child)_exit(hd_noattach_cancel(d,&c,&na));
    c2=fork();assert(c2>=0);if(!c2)_exit(hd_noattach_cancel(d,&c,&na));
    {int u=childcode(child),v=childcode(c2);assert((u==HD_DEATH_OK&&v==HD_DEATH_EXISTS)||(v==HD_DEATH_OK&&u==HD_DEATH_EXISTS));}
    assert(hd_death_guarded_claim_recoverable(d,8,213,&death,&na,&e)==HD_DEATH_OK&&e.generation==2);
    /* Corrupt record cannot authorize retry even after visible WAIT. */
    c=cert(9,1);assert(hd_noattach_cancel(d,&c,&na)==HD_DEATH_OK);
    {int f=openat(d,"hd-noattach-9-1.v1",O_WRONLY|O_NOFOLLOW);assert(f>=0&&write(f,"!",1)==1&&!close(f));}
    assert(hd_death_guarded_claim_recoverable(d,9,213,&death,&na,&e)==HD_DEATH_CORRUPT);
    state(d,9,HD_CLOCK_WAIT,1,213);
    /* Direct legacy death call after interrupted certificate cannot conjure
     * a canonical death event or allow the cancellation to overwrite PENDING. */
    c=cert(10,1);dir_calls=0;directory_failure=1;
    assert(hd_noattach_cancel(d,&c,&na)==HD_DEATH_UNCERTAIN);directory_failure=0;
    assert(hd_clock_death_prepare(d,10,1,200,180)==HD_CLOCK_OK);
    p.rule_id=10;p.plan_id[0]=10;
    assert(hd_death_plan_prepare(d,&p)==HD_DEATH_CONFLICT);
    assert(hd_noattach_cancel(d,&c,&na)==HD_DEATH_BLOCKED);
    assert(hd_death_guarded_claim_recoverable(d,10,999,&death,&na,&e)==HD_DEATH_BLOCKED);
    state(d,10,HD_CLOCK_DEATH_PENDING,1,380);close(d);
    puts("NOATTACH_RECOVERY_FIXTURE_PASS exact durable cancellation, one retry, no reward checks, real no-drop control, restart and faults");return 0;
}
