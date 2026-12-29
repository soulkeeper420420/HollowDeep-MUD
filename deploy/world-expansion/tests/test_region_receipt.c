#define _POSIX_C_SOURCE 200809L
#include "region_receipt.h"
#include <assert.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <inttypes.h>
/* Synthetic disk authority: player state AND exact receipt are in one file.
 * This is NOT the native player save codec or production corpse authority.
 * Digests here are deliberately synthetic test tokens, not crypto hashes. */
typedef struct {
    unsigned char plan[32],actor[16],before[32],after[32];
    uint32_t rule,kind;
    uint64_t gen,due,xp,gold,saved_xp,saved_gold;
} record;
typedef struct {int dir,absent,uncertain;unsigned reads,corpse_reads,absence_reads;} host;
static unsigned fail_dir_n,dir_calls;
static int crash_link; /* 1 before link; 2 after link, before temp cleanup */
int __real_fsync(int);
int __real_linkat(int,const char *,int,const char *,int);
int __wrap_fsync(int f){
    struct stat st;if(!fstat(f,&st)&&S_ISDIR(st.st_mode)&&++dir_calls==fail_dir_n){errno=EIO;return -1;}
    return __real_fsync(f);
}
int __wrap_linkat(int a,const char *b,int c,const char *d,int flags){
    int s;if(crash_link==1)_exit(71);
    s=__real_linkat(a,b,c,d,flags);if(crash_link==2&&s==0)_exit(72);return s;
}
static hd_death_plan make(uint32_t rule,uint64_t gen,uint64_t due){
    hd_death_plan p;size_t i;
    memset(&p,0,sizeof p);p.rule_id=rule;p.template_id=501;p.room_id=901;p.generation=gen;p.due=due;
    p.plan_id[0]=7;p.plan_id[1]=(unsigned char)rule;p.plan_id[2]=(unsigned char)gen;p.corpse[0]=9;p.count=2;
    for(i=0;i<2;i++){hd_death_recipient *r=&p.recipients[i];r->actor[0]=(unsigned char)(i+1);r->before[0]=11;r->after[0]=12;r->after[1]=(unsigned char)i;r->xp=100;r->gold=0;}
    assert(hd_death_plan_valid(&p));return p;
}
static record expected(const hd_death_plan *p,const hd_death_recipient *r){
    record t;memset(&t,0,sizeof t);memcpy(t.plan,p->plan_id,32);t.rule=p->rule_id;t.gen=p->generation;t.due=p->due;
    if(r){t.kind=1;memcpy(t.actor,r->actor,16);memcpy(t.before,r->before,32);memcpy(t.after,r->after,32);
        t.xp=r->xp;t.gold=r->gold;t.saved_xp=1000+r->xp;t.saved_gold=500+r->gold;}
    else {t.kind=2;memcpy(t.after,p->corpse,32);}
    return t;
}
static void path(char *out,size_t n,const hd_death_plan *p,const hd_death_recipient *r){
    int z=snprintf(out,n,"mock-%" PRIu32 "-%" PRIu64 "-%u",p->rule_id,p->generation,r?(unsigned)r->actor[0]:0u);assert(z>0&&(size_t)z<n);
}
static int check(host *h,const hd_death_plan *p,const hd_death_recipient *r){
    char file[80];record t,e=expected(p,r);int f;unsigned char extra;ssize_t n;
    path(file,sizeof file,p,r);f=openat(h->dir,file,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    if(f<0)return errno==ENOENT?HD_DEATH_PROOF_ABSENT:HD_DEATH_PROOF_UNCERTAIN;
    n=read(f,&t,sizeof t);
    if(n!=(ssize_t)sizeof t||read(f,&extra,1)!=0){close(f);return HD_DEATH_PROOF_CONFLICT;}
    close(f);return !memcmp(&t,&e,sizeof e)?HD_DEATH_PROOF_EXACT:HD_DEATH_PROOF_CONFLICT;
}
static int player(void *x,const hd_death_plan *p,const hd_death_recipient *r){host *h=x;h->reads++;return h->uncertain?HD_DEATH_PROOF_UNCERTAIN:check(h,p,r);}
static int corpse(void *x,const hd_death_plan *p){host *h=x;h->corpse_reads++;return check(h,p,NULL);}
static int absent(void *x,const hd_death_plan *p){host *h=x;(void)p;h->absence_reads++;return h->absent?HD_DEATH_PROOF_EXACT:HD_DEATH_PROOF_ABSENT;}
/* Commit once, atomic snapshot plus receipt. Existing exact outcome is
 * idempotent; never increments a stale snapshot or adds a separate receipt. */
static void grant(host *h,const hd_death_plan *p,const hd_death_recipient *r){
    char file[80],tmp[100];record e=expected(p,r);int f,s;
    s=check(h,p,r);if(s==HD_DEATH_PROOF_EXACT)return;assert(s==HD_DEATH_PROOF_ABSENT);
    path(file,sizeof file,p,r);assert(snprintf(tmp,sizeof tmp,".%s.tmp",file)>0);
    f=openat(h->dir,tmp,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);assert(f>=0);
    assert(write(f,&e,sizeof e)==(ssize_t)sizeof e);assert(!fsync(f));assert(!close(f));
    assert(!renameat(h->dir,tmp,h->dir,file));assert(!fsync(h->dir));
}
static void state(int d,uint32_t id,unsigned st,uint64_t gen,uint64_t due){hd_clock_entry e;assert(hd_clock_read(d,id,&e)==HD_CLOCK_OK);assert(e.state==st&&e.generation==gen&&e.due==due);}
static void prepare_clock(int d,uint32_t rule,const hd_death_authority *a){hd_clock_entry e;assert(hd_death_guarded_claim(d,rule,100,a,&e)==HD_DEATH_OK&&e.generation==1);
    assert(hd_clock_death_prepare(d,rule,1,100,180)==HD_CLOCK_OK);}
static void all(host *h,const hd_death_plan *p){size_t i;for(i=0;i<p->count;i++)grant(h,p,&p->recipients[i]);grant(h,p,NULL);}
static int child_status(pid_t p){int w;assert(waitpid(p,&w,0)==p&&WIFEXITED(w));return WEXITSTATUS(w);}
int main(int argc,char **argv){
    int d;host h;hd_death_authority a;hd_clock_entry e;hd_death_plan p,q,r;pid_t c,c2;
    const uint32_t rules[]={1,2,3,4,5,6,7,8,9,10};char file[80];unsigned char bad=0;
    assert(argc==2);d=open(argv[1],O_DIRECTORY|O_RDONLY|O_NOFOLLOW|O_CLOEXEC);assert(d>=0);
    memset(&h,0,sizeof h);h.dir=d;h.absent=1;
    a=(hd_death_authority){&h,player,corpse,absent};
    assert(hd_clock_commission(d,rules,10,100)==HD_CLOCK_OK);
    /* Exact party and corpse evidence after actual process exit during delivery. */
    prepare_clock(d,1,&a);p=make(1,1,280);
    assert(hd_death_plan_confirm(d,1,1,&a)==HD_DEATH_NOT_READY);
    assert(hd_death_plan_prepare(d,&p)==HD_DEATH_OK);
    assert(hd_death_plan_prepare(d,&p)==HD_DEATH_EXISTS);
    q=p;q.recipients[1].xp++;assert(hd_death_plan_prepare(d,&q)==HD_DEATH_CONFLICT);
    q=p;q.recipients[1]=q.recipients[0];assert(!hd_death_plan_valid(&q));
    q=p;q.due=281;assert(hd_death_plan_prepare(d,&q)==HD_DEATH_BLOCKED);
    assert(hd_death_plan_read(d,1,1,&r)==HD_DEATH_OK&&r.count==2&&r.due==280);
    assert(hd_death_plan_confirm(d,1,1,&a)==HD_DEATH_NOT_READY);
    c=fork();assert(c>=0);if(!c){grant(&h,&p,&p.recipients[0]);_exit(73);}
    assert(child_status(c)==73);state(d,1,HD_CLOCK_DEATH_PENDING,1,280);
    assert(check(&h,&p,&p.recipients[0])==HD_DEATH_PROOF_EXACT);
    assert(hd_death_plan_confirm(d,1,1,&a)==HD_DEATH_NOT_READY);
    assert(hd_death_guarded_claim(d,1,9999,&a,&e)==HD_DEATH_BLOCKED);
    grant(&h,&p,&p.recipients[0]); /* exact idempotence; no second credit */
    grant(&h,&p,&p.recipients[1]);
    assert(hd_death_plan_confirm(d,1,1,&a)==HD_DEATH_NOT_READY); /* no corpse */
    grant(&h,&p,NULL);h.absent=0;
    assert(hd_death_plan_confirm(d,1,1,&a)==HD_DEATH_NOT_READY);
    h.absent=1;h.uncertain=1;
    assert(hd_death_plan_confirm(d,1,1,&a)==HD_DEATH_UNCERTAIN);h.uncertain=0;
    assert(hd_death_plan_confirm(d,1,1,&a)==HD_DEATH_OK);state(d,1,HD_CLOCK_WAIT,1,280);
    assert(hd_death_plan_confirm(d,1,1,&a)==HD_DEATH_BLOCKED);
    assert(hd_death_guarded_claim(d,1,279,&a,&e)==HD_DEATH_BLOCKED);
    assert(hd_death_guarded_claim(d,1,280,&a,&e)==HD_DEATH_OK&&e.generation==2);
    assert(hd_death_guarded_claim(d,1,9999,&a,&e)==HD_DEATH_BLOCKED);
    puts("split party commit/restart, exact corpse and absence, single next generation OK");
    /* visible WAIT after injected directory sync failure cannot bypass proof */
    prepare_clock(d,2,&a);p=make(2,1,280);assert(hd_death_plan_prepare(d,&p)==HD_DEATH_OK);all(&h,&p);
    dir_calls=0;fail_dir_n=2;
    assert(hd_death_plan_confirm(d,2,1,&a)==HD_DEATH_UNCERTAIN);fail_dir_n=0;
    state(d,2,HD_CLOCK_WAIT,1,280);
    path(file,sizeof file,&p,NULL);assert(!unlinkat(d,file,0));
    assert(hd_death_guarded_claim(d,2,280,&a,&e)==HD_DEATH_NOT_READY);
    grant(&h,&p,NULL);assert(hd_death_guarded_claim(d,2,280,&a,&e)==HD_DEATH_OK&&e.generation==2);
    puts("uncertain clock confirmation: visible WAIT still required exact authoritative proof");
    /* manifest directory fsync fail, visible but never fresh reward permission */
    prepare_clock(d,3,&a);p=make(3,1,280);dir_calls=0;fail_dir_n=1;
    assert(hd_death_plan_prepare(d,&p)==HD_DEATH_UNCERTAIN);fail_dir_n=0;
    assert(hd_death_plan_prepare(d,&p)==HD_DEATH_EXISTS);
    assert(hd_death_plan_confirm(d,3,1,&a)==HD_DEATH_NOT_READY);state(d,3,HD_CLOCK_DEATH_PENDING,1,280);
    /* two processes cannot both create the same manifest */
    prepare_clock(d,4,&a);p=make(4,1,280);
    c=fork();assert(c>=0);if(!c)_exit(hd_death_plan_prepare(d,&p));
    c2=fork();assert(c2>=0);if(!c2)_exit(hd_death_plan_prepare(d,&p));
    {int a1=child_status(c),a2=child_status(c2);assert((a1==HD_DEATH_OK&&a2==HD_DEATH_EXISTS)||(a2==HD_DEATH_OK&&a1==HD_DEATH_EXISTS));}
    /* process crashes before manifest link: no manifest, PENDING remains */
    prepare_clock(d,5,&a);p=make(5,1,280);
    c=fork();assert(c>=0);if(!c){crash_link=1;(void)hd_death_plan_prepare(d,&p);_exit(99);}
    assert(child_status(c)==71);assert(hd_death_plan_read(d,5,1,&q)==HD_DEATH_NOT_READY);state(d,5,HD_CLOCK_DEATH_PENDING,1,280);
    /* process crashes after immutable link, before temp unlink: reject nlink>1 */
    prepare_clock(d,6,&a);p=make(6,1,280);
    c=fork();assert(c>=0);if(!c){crash_link=2;(void)hd_death_plan_prepare(d,&p);_exit(99);}
    assert(child_status(c)==72);assert(hd_death_plan_read(d,6,1,&q)==HD_DEATH_CORRUPT);
    assert(hd_death_plan_confirm(d,6,1,&a)==HD_DEATH_CORRUPT);state(d,6,HD_CLOCK_DEATH_PENDING,1,280);
    puts("immutable manifest: fsync uncertainty, concurrent prepare, before/after publish crashes OK");
    /* corrupt data and conflicting evidence never unlock */
    prepare_clock(d,7,&a);p=make(7,1,280);assert(hd_death_plan_prepare(d,&p)==HD_DEATH_OK);all(&h,&p);
    path(file,sizeof file,&p,&p.recipients[1]);
    {int f=openat(d,file,O_RDWR|O_NOFOLLOW);assert(f>=0&&write(f,&bad,1)==1&&!close(f));}
    assert(hd_death_plan_confirm(d,7,1,&a)==HD_DEATH_CONFLICT);
    {int f=openat(d,"hd-death-7-1.v1",O_RDWR|O_NOFOLLOW);assert(f>=0&&write(f,&bad,1)==1&&!close(f));}
    assert(hd_death_plan_read(d,7,1,&q)==HD_DEATH_CORRUPT);
    assert(hd_death_plan_confirm(d,7,1,&a)==HD_DEATH_CORRUPT);
    /* No manifest for prior WAIT is not assumed to mean no rewards. */
    assert(hd_death_guarded_claim(d,8,100,&a,&e)==HD_DEATH_OK);
    assert(hd_clock_cancel_absent(d,8,1,100,13)==HD_CLOCK_OK);
    assert(hd_death_guarded_claim(d,8,113,&a,&e)==HD_DEATH_NOT_READY);
    /* Reject path aliasing and unsafe permissions, including a symlink to
     * another exact manifest. Identity and file ownership remain independent. */
    prepare_clock(d,9,&a);p=make(9,1,280);
    assert(!symlinkat("hd-death-1-1.v1",d,"hd-death-9-1.v1"));
    assert(hd_death_plan_prepare(d,&p)==HD_DEATH_CORRUPT);
    assert(hd_death_plan_confirm(d,9,1,&a)==HD_DEATH_CORRUPT);
    assert(!unlinkat(d,"hd-death-9-1.v1",0));
    assert(hd_death_plan_prepare(d,&p)==HD_DEATH_OK);
    assert(!fchmodat(d,"hd-death-9-1.v1",0644,0));
    assert(hd_death_plan_read(d,9,1,&q)==HD_DEATH_CORRUPT);
    prepare_clock(d,10,&a);p=make(10,1,280);
    q=p;q.count=HD_DEATH_RECIPIENTS_MAX+1;assert(!hd_death_plan_valid(&q));
    q=p;memset(q.plan_id,0,sizeof q.plan_id);assert(!hd_death_plan_valid(&q));
    q=p;q.recipients[1].gold=UINT64_MAX;assert(!hd_death_plan_valid(&q));
    q=p;memcpy(q.recipients[1].after,q.recipients[1].before,32);assert(!hd_death_plan_valid(&q));
    p.count=HD_DEATH_RECIPIENTS_MAX;
    for(size_t i=0;i<p.count;i++){hd_death_recipient *v=&p.recipients[i];memset(v,0,sizeof *v);v->actor[0]=(unsigned char)(i+1);v->before[0]=1;v->after[0]=2;v->xp=1;}
    assert(hd_death_plan_prepare(d,&p)==HD_DEATH_OK);
    assert(hd_death_plan_read(d,10,1,&q)==HD_DEATH_OK&&q.count==HD_DEATH_RECIPIENTS_MAX);
    puts("conflicting/corrupt receipts, unsafe paths, maximum party and unexplained WAIT fail closed");
    close(d);puts("REGIONAL_DEATH_RECEIPT_COORDINATOR_SYNTHETIC_PASS");return 0;
}
