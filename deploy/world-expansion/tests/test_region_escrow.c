#define _POSIX_C_SOURCE 200809L
#include "region_escrow.h"
#include "../../treasure-transactions/treasure_gold_policy.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <sys/stat.h>
#include <sys/wait.h>
static unsigned char data[HD_ESCROW_PAYLOAD_MAX],out[HD_ESCROW_PAYLOAD_MAX];
static int cut,dirfault;
int __real_linkat(int,const char *,int,const char *,int);
int __real_fsync(int);
int __wrap_linkat(int a,const char *b,int c,const char *d,int flags){
    int s;if(cut==1)_exit(71);
    s=__real_linkat(a,b,c,d,flags);if(cut==2&&!s)_exit(72);return s;
}
int __wrap_fsync(int fd){
    struct stat st;if(dirfault&&!fstat(fd,&st)&&S_ISDIR(st.st_mode)){errno=EIO;return -1;}
    return __real_fsync(fd);
}
static hd_death_plan create(int d,uint32_t rule,const unsigned char *p,size_t n){
    hd_death_plan plan;hd_clock_entry e;memset(&plan,0,sizeof plan);
    assert(hd_clock_claim(d,rule,100,&e)==HD_CLOCK_OK);
    assert(hd_clock_death_prepare(d,rule,1,100,180)==HD_CLOCK_OK);
    plan.rule_id=rule;plan.template_id=501;plan.room_id=901;plan.generation=1;plan.due=280;
    plan.plan_id[0]=(unsigned char)rule;plan.count=1;plan.recipients[0].actor[0]=1;
    plan.recipients[0].before[0]=2;plan.recipients[0].after[0]=3;plan.recipients[0].xp=1;
    hdgp_sha256(p,n,plan.corpse);assert(hd_death_plan_prepare(d,&plan)==HD_DEATH_OK);return plan;
}
static int player(void *ctx,const hd_death_plan *p,const hd_death_recipient *r){(void)ctx;(void)p;(void)r;return 1;}
static int absent(void *ctx,const hd_death_plan *p){(void)ctx;(void)p;return 1;}
static int corpse(void *ctx,const hd_death_plan *p){
    int d=*(int *)ctx;size_t n=0;
    /* Actual coordinator holds receipt lock here; read must never reenter it.
     * In real host this payload read must ALSO check authoritative custody. */
    return hd_escrow_read(d,p,out,sizeof out,&n,hdgp_sha256)==HD_DEATH_OK?1:0;
}
static void wait_code(pid_t child,int code){int w;assert(waitpid(child,&w,0)==child&&WIFEXITED(w)&&WEXITSTATUS(w)==code);}
int main(int argc,char **argv){
    int d,f;pid_t child;size_t n,i;hd_death_plan p,q;hd_clock_entry e;
    const uint32_t rules[]={1,2,3,4,5,6,7,8};
    const unsigned char nodrop[]="fixture:explicit-no-drop";
    const unsigned char altered[]="fixture:altered";
    (void)hdgp_parse_manifest;(void)hdgp_claim;
    assert(argc==2);d=open(argv[1],O_RDONLY|O_DIRECTORY|O_NOFOLLOW);assert(d>=0);
    assert(hd_clock_commission(d,rules,8,100)==HD_CLOCK_OK);
    hd_death_authority a={&d,player,corpse,absent};
    p=create(d,1,nodrop,sizeof nodrop);
    n=123;out[0]=0xee;
    assert(hd_escrow_read(d,&p,out,sizeof out,&n,hdgp_sha256)==HD_DEATH_NOT_READY&&n==123&&out[0]==0xee);
    assert(hd_escrow_prepare(d,1,1,altered,sizeof altered,hdgp_sha256)==HD_DEATH_CONFLICT);
    assert(hd_escrow_prepare(d,1,1,nodrop,0,hdgp_sha256)==HD_DEATH_BLOCKED);
    assert(hd_escrow_prepare(d,1,1,nodrop,sizeof nodrop,hdgp_sha256)==HD_DEATH_OK);
    assert(hd_escrow_prepare(d,1,1,nodrop,sizeof nodrop,hdgp_sha256)==HD_DEATH_EXISTS);
    assert(hd_escrow_read(d,&p,out,sizeof nodrop-1,&n,hdgp_sha256)==HD_DEATH_BLOCKED&&n==123&&out[0]==0xee);
    assert(hd_escrow_read(d,&p,out,sizeof out,&n,hdgp_sha256)==HD_DEATH_OK&&n==sizeof nodrop&&!memcmp(out,nodrop,n));
    assert(hd_death_plan_confirm(d,1,1,&a)==HD_DEATH_OK);
    assert(hd_escrow_prepare(d,1,1,nodrop,sizeof nodrop,hdgp_sha256)==HD_DEATH_BLOCKED);
    assert(hd_death_guarded_claim(d,1,280,&a,&e)==HD_DEATH_OK&&e.generation==2);
    /* Maximum payload is exactly recovered through process reopen. */
    for(i=0;i<sizeof data;i++)data[i]=(unsigned char)(i*31u+(i>>8));
    p=create(d,2,data,sizeof data);assert(hd_escrow_prepare(d,2,1,data,sizeof data,hdgp_sha256)==HD_DEATH_OK);
    close(d);d=open(argv[1],O_RDONLY|O_DIRECTORY|O_NOFOLLOW);assert(d>=0);
    assert(hd_death_plan_read(d,2,1,&q)==HD_DEATH_OK);
    assert(hd_escrow_read(d,&q,out,sizeof out,&n,hdgp_sha256)==HD_DEATH_OK&&n==sizeof data&&!memcmp(data,out,n));
    f=openat(d,"hd-escrow-2-1.v1",O_WRONLY|O_NOFOLLOW);assert(f>=0);
    assert(write(f,altered,1)==1&&!close(f));
    assert(hd_escrow_read(d,&q,out,sizeof out,&n,hdgp_sha256)==HD_DEATH_CORRUPT);
    /* Crash before link: no payload; after link: unsafe nlink; no automatic replacement. */
    for(i=3;i<=4;i++){
        p=create(d,(uint32_t)i,nodrop,sizeof nodrop);
        child=fork();assert(child>=0);
        if(!child){cut=(int)i-2;(void)hd_escrow_prepare(d,(uint32_t)i,1,nodrop,sizeof nodrop,hdgp_sha256);_exit(99);}
        wait_code(child,68+(int)i);
        assert(hd_escrow_read(d,&p,out,sizeof out,&n,hdgp_sha256)==(i==3?HD_DEATH_NOT_READY:HD_DEATH_CORRUPT));
        assert(hd_death_plan_confirm(d,(uint32_t)i,1,&a)==HD_DEATH_NOT_READY);
    }
    p=create(d,5,nodrop,sizeof nodrop);
    dirfault=1;assert(hd_escrow_prepare(d,5,1,nodrop,sizeof nodrop,hdgp_sha256)==HD_DEATH_UNCERTAIN);
    assert(hd_escrow_read(d,&p,out,sizeof out,&n,hdgp_sha256)==HD_DEATH_UNCERTAIN);
    dirfault=0;assert(hd_escrow_prepare(d,5,1,nodrop,sizeof nodrop,hdgp_sha256)==HD_DEATH_EXISTS);
    assert(hd_escrow_read(d,&p,out,sizeof out,&n,hdgp_sha256)==HD_DEATH_OK);
    p=create(d,6,nodrop,sizeof nodrop);
    assert(!symlinkat("hd-escrow-1-1.v1",d,"hd-escrow-6-1.v1"));
    assert(hd_escrow_read(d,&p,out,sizeof out,&n,hdgp_sha256)==HD_DEATH_CORRUPT);
    assert(hd_escrow_prepare(d,6,1,nodrop,sizeof nodrop,hdgp_sha256)==HD_DEATH_CORRUPT);
    p=create(d,7,nodrop,sizeof nodrop);
    assert(hd_escrow_prepare(d,7,1,nodrop,sizeof nodrop,hdgp_sha256)==HD_DEATH_OK);
    assert(!fchmodat(d,"hd-escrow-7-1.v1",0644,0));
    assert(hd_escrow_read(d,&p,out,sizeof out,&n,hdgp_sha256)==HD_DEATH_CORRUPT);
    p=create(d,8,nodrop,sizeof nodrop);
    assert(hd_escrow_prepare(d,8,1,nodrop,sizeof nodrop,hdgp_sha256)==HD_DEATH_OK);
    f=openat(d,"hd-escrow-8-1.v1",O_WRONLY|O_APPEND|O_NOFOLLOW);assert(f>=0);
    assert(write(f,data,sizeof data)==(ssize_t)sizeof data&&!close(f));
    assert(hd_escrow_read(d,&p,out,sizeof out,&n,hdgp_sha256)==HD_DEATH_CORRUPT);
    close(d);puts("ESCROW_PAYLOAD_FIXTURE_PASS exact bytes, SHA, capacity, no-drop, proof callback, process exits, sync failure, corruption, permissions");return 0;
}
