#define _POSIX_C_SOURCE 200809L
#include "region_custody.h"
#include "../../treasure-transactions/treasure_gold_policy.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/wait.h>
#include <sys/stat.h>
#include <errno.h>
/* Only fixture custody: files model the native source and a saved recipient
 * receipt. This does not test actual native save/corpse mutation. */
typedef struct {int d;int uncertain;} host;
static const unsigned char payload[]="fixture:slots:1:item;2:discard;3:item;4:uncertain;5:bad;6:concurrent";
static int fail_dir,cut,fault_after_link;
int __real_linkat(int,const char *,int,const char *,int);
int __real_fsync(int);
int __wrap_linkat(int a,const char *b,int c,const char *d,int flags){
    int s;if(cut==1)_exit(81);
    s=__real_linkat(a,b,c,d,flags);if(cut==2&&!s)_exit(82);
    if(fault_after_link&&!s)fail_dir=1;
    return s;
}
int __wrap_fsync(int fd){struct stat st;if(fail_dir&&!fstat(fd,&st)&&S_ISDIR(st.st_mode)){errno=EIO;return -1;}return __real_fsync(fd);}
static void fname(char *b,size_t n,const char *label,unsigned slot){assert(snprintf(b,n,"%s-%u",label,slot)>0);}
static hd_custody_intent intent(unsigned slot,unsigned actor){
    hd_custody_intent i;memset(&i,0,sizeof i);i.slot=slot;i.action=actor?HD_CUSTODY_PICKUP:HD_CUSTODY_DISCARD;
    i.item[0]=(unsigned char)slot;if(actor){i.actor[0]=(unsigned char)actor;i.before[0]=8;i.after[0]=9;}return i;
}
static void put(host *h,const char *name,const void *b,size_t n){
    int f=openat(h->d,name,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);assert(f>=0);
    assert(write(f,b,n)==(ssize_t)n&&!fsync(f)&&!close(f)&&!fsync(h->d));
}
static int source(void *v,const hd_death_plan *p,const hd_custody_intent *i,const unsigned char *b,size_t n){
    host *h=v;char name[24];(void)p;
    if(h->uncertain)return HD_DEATH_PROOF_UNCERTAIN;
    if(n!=sizeof payload||memcmp(b,payload,n)||i->slot>6||i->item[0]!=i->slot||
       (i->slot==2)!=(i->action==HD_CUSTODY_DISCARD))return HD_DEATH_PROOF_CONFLICT;
    fname(name,sizeof name,"source",i->slot);
    return faccessat(h->d,name,F_OK,0)==0?HD_DEATH_PROOF_EXACT:HD_DEATH_PROOF_ABSENT;
}
static int terminal(void *v,const hd_death_plan *p,const hd_custody_intent *i,const unsigned char *b,size_t n){
    host *h=v;char name[24];hd_custody_intent got;int f;unsigned char extra;(void)p;
    if(h->uncertain)return HD_DEATH_PROOF_UNCERTAIN;
    if(n!=sizeof payload||memcmp(b,payload,n))return HD_DEATH_PROOF_CONFLICT;
    fname(name,sizeof name,"source",i->slot);
    if(faccessat(h->d,name,F_OK,0)==0)return HD_DEATH_PROOF_ABSENT;
    fname(name,sizeof name,"receipt",i->slot);f=openat(h->d,name,O_RDONLY|O_NOFOLLOW);
    if(f<0)return errno==ENOENT?HD_DEATH_PROOF_ABSENT:HD_DEATH_PROOF_UNCERTAIN;
    if(read(f,&got,sizeof got)!=(ssize_t)sizeof got||read(f,&extra,1)!=0){close(f);return HD_DEATH_PROOF_CONFLICT;}
    close(f);return memcmp(&got,i,sizeof got)?HD_DEATH_PROOF_CONFLICT:HD_DEATH_PROOF_EXACT;
}
static void deliver(host *h,const hd_custody_intent *i,int remove_source){
    char name[24];fname(name,sizeof name,"receipt",i->slot);put(h,name,i,sizeof *i);
    if(remove_source){fname(name,sizeof name,"source",i->slot);assert(!unlinkat(h->d,name,0)&&!fsync(h->d));}
}
static void reopen(host *h,const char *path){close(h->d);h->d=open(path,O_RDONLY|O_DIRECTORY|O_NOFOLLOW);assert(h->d>=0);}
static int child_code(pid_t c){int w;assert(waitpid(c,&w,0)==c&&WIFEXITED(w));return WEXITSTATUS(w);}
int main(int argc,char **argv){
    const uint32_t rule=1;hd_clock_entry e;hd_death_plan p;hd_custody_intent i,got,j;
    host h={-1,0};hd_custody_authority a={&h,source,terminal};unsigned state,k;char name[24];int f;pid_t child,c2;
    (void)hdgp_parse_manifest;(void)hdgp_claim;
    assert(argc==2);h.d=open(argv[1],O_RDONLY|O_DIRECTORY|O_NOFOLLOW);assert(h.d>=0);
    assert(hd_clock_commission(h.d,&rule,1,100)==HD_CLOCK_OK);
    assert(hd_clock_claim(h.d,1,100,&e)==HD_CLOCK_OK&&hd_clock_death_prepare(h.d,1,1,100,180)==HD_CLOCK_OK);
    memset(&p,0,sizeof p);p.rule_id=1;p.template_id=501;p.room_id=901;p.generation=1;p.due=280;
    p.plan_id[0]=7;p.count=1;p.recipients[0].actor[0]=1;p.recipients[0].before[0]=1;p.recipients[0].after[0]=2;p.recipients[0].xp=1;
    hdgp_sha256(payload,sizeof payload,p.corpse);assert(hd_death_plan_prepare(h.d,&p)==HD_DEATH_OK);
    assert(hd_escrow_prepare(h.d,1,1,payload,sizeof payload,hdgp_sha256)==HD_DEATH_OK);
    for(k=1;k<=6;k++){fname(name,sizeof name,"source",k);put(&h,name,"x",1);}
    i=intent(1,1);j=intent(1,2);assert(hd_custody_prepare(h.d,&p,&i,&a,hdgp_sha256)==HD_DEATH_OK);
    reopen(&h,argv[1]);assert(hd_custody_read(h.d,&p,1,&got,&state)==HD_DEATH_OK&&state==HD_CUSTODY_PENDING&&!memcmp(&got,&i,sizeof i));
    assert(hd_custody_prepare(h.d,&p,&i,&a,hdgp_sha256)==HD_DEATH_EXISTS);
    assert(hd_custody_prepare(h.d,&p,&j,&a,hdgp_sha256)==HD_DEATH_CONFLICT);
    assert(hd_custody_confirm(h.d,&p,1,&a,hdgp_sha256)==HD_DEATH_NOT_READY);
    deliver(&h,&i,0); /* target save succeeded but source removal not proven */
    reopen(&h,argv[1]);assert(hd_custody_confirm(h.d,&p,1,&a,hdgp_sha256)==HD_DEATH_NOT_READY);
    assert(!unlinkat(h.d,"source-1",0)&&!fsync(h.d));
    h.uncertain=1;assert(hd_custody_confirm(h.d,&p,1,&a,hdgp_sha256)==HD_DEATH_UNCERTAIN);h.uncertain=0;
    assert(hd_custody_confirm(h.d,&p,1,&a,hdgp_sha256)==HD_DEATH_OK);
    reopen(&h,argv[1]);assert(hd_custody_read(h.d,&p,1,&got,&state)==HD_DEATH_OK&&state==HD_CUSTODY_SETTLED);
    assert(hd_custody_confirm(h.d,&p,1,&a,hdgp_sha256)==HD_DEATH_EXISTS);
    /* Recheck uncertain terminal evidence even if settled marker is present. */
    h.uncertain=1;assert(hd_custody_confirm(h.d,&p,1,&a,hdgp_sha256)==HD_DEATH_UNCERTAIN);h.uncertain=0;
    i=intent(2,0);assert(hd_custody_prepare(h.d,&p,&i,&a,hdgp_sha256)==HD_DEATH_OK);
    j=intent(2,1);assert(hd_custody_prepare(h.d,&p,&j,&a,hdgp_sha256)==HD_DEATH_CONFLICT);
    deliver(&h,&i,1);assert(hd_custody_confirm(h.d,&p,2,&a,hdgp_sha256)==HD_DEATH_OK);
    /* Source denial/slot mismatch and insufficient proof don't create intent. */
    i=intent(3,1);i.item[0]=2;assert(hd_custody_prepare(h.d,&p,&i,&a,hdgp_sha256)==HD_DEATH_CONFLICT);
    assert(hd_custody_read(h.d,&p,3,&got,&state)==HD_DEATH_NOT_READY);
    i=intent(3,1);h.uncertain=1;assert(hd_custody_prepare(h.d,&p,&i,&a,hdgp_sha256)==HD_DEATH_UNCERTAIN);h.uncertain=0;
    child=fork();assert(child>=0);if(!child){cut=1;(void)hd_custody_prepare(h.d,&p,&i,&a,hdgp_sha256);_exit(99);}
    assert(child_code(child)==81);assert(hd_custody_read(h.d,&p,3,&got,&state)==HD_DEATH_NOT_READY);
    assert(hd_custody_prepare(h.d,&p,&i,&a,hdgp_sha256)==HD_DEATH_OK);deliver(&h,&i,1);
    child=fork();assert(child>=0);if(!child){cut=2;(void)hd_custody_confirm(h.d,&p,3,&a,hdgp_sha256);_exit(99);}
    assert(child_code(child)==82);assert(hd_custody_read(h.d,&p,3,&got,&state)==HD_DEATH_CORRUPT);
    assert(hd_custody_confirm(h.d,&p,3,&a,hdgp_sha256)==HD_DEATH_CORRUPT);
    /* Directory fsync failure before transition is not permission to mutate. */
    i=intent(4,1);fail_dir=1;assert(hd_custody_prepare(h.d,&p,&i,&a,hdgp_sha256)==HD_DEATH_UNCERTAIN);fail_dir=0;
    assert(hd_custody_read(h.d,&p,4,&got,&state)==HD_DEATH_NOT_READY);
    fault_after_link=1;assert(hd_custody_prepare(h.d,&p,&i,&a,hdgp_sha256)==HD_DEATH_UNCERTAIN);
    fault_after_link=0;fail_dir=0;reopen(&h,argv[1]);
    assert(hd_custody_read(h.d,&p,4,&got,&state)==HD_DEATH_OK&&state==HD_CUSTODY_PENDING);
    assert(hd_custody_prepare(h.d,&p,&i,&a,hdgp_sha256)==HD_DEATH_EXISTS);
    deliver(&h,&i,1);
    fault_after_link=1;assert(hd_custody_confirm(h.d,&p,4,&a,hdgp_sha256)==HD_DEATH_UNCERTAIN);
    fault_after_link=0;fail_dir=0;reopen(&h,argv[1]);
    assert(hd_custody_read(h.d,&p,4,&got,&state)==HD_DEATH_OK&&state==HD_CUSTODY_SETTLED);
    assert(hd_custody_confirm(h.d,&p,4,&a,hdgp_sha256)==HD_DEATH_EXISTS);
    {hd_death_plan wrong=p;wrong.plan_id[1]=1;
     assert(hd_custody_read(h.d,&wrong,4,&got,&state)==HD_DEATH_CORRUPT);}
    i=intent(5,1);assert(hd_custody_prepare(h.d,&p,&i,&a,hdgp_sha256)==HD_DEATH_OK);
    f=openat(h.d,"hd-custody-1-1-5.intent",O_WRONLY|O_NOFOLLOW);assert(f>=0&&write(f,"X",1)==1&&!close(f));
    assert(hd_custody_read(h.d,&p,5,&got,&state)==HD_DEATH_CORRUPT);
    i=intent(6,1);j=intent(6,2);child=fork();assert(child>=0);
    if(!child)_exit(hd_custody_prepare(h.d,&p,&i,&a,hdgp_sha256));
    c2=fork();assert(c2>=0);if(!c2)_exit(hd_custody_prepare(h.d,&p,&j,&a,hdgp_sha256));
    {int u=child_code(child),v=child_code(c2);assert((u==HD_DEATH_OK&&v==HD_DEATH_CONFLICT)||(v==HD_DEATH_OK&&u==HD_DEATH_CONFLICT));}
    assert(hd_custody_read(h.d,&p,6,&got,&state)==HD_DEATH_OK&&state==HD_CUSTODY_PENDING);
    close(h.d);puts("CUSTODY_TRANSFER_FIXTURE_PASS competing claim, split pickup, discard, uncertainty, process exits, corruption and immutable claim");return 0;
}
