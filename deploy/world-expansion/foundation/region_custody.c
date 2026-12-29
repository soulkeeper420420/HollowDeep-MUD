#define _POSIX_C_SOURCE 200809L
#include "region_custody.h"
#include <sys/file.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <inttypes.h>
#define WIRE 208u
#define LOCK "hd-region-custody.lock"
static int nz(const unsigned char *a,size_t n){unsigned x=0;size_t i;for(i=0;i<n;i++)x|=a[i];return x!=0;}
static int valid(const hd_custody_intent *i){
    if(!i||!i->slot||i->slot>HD_CUSTODY_SLOTS_MAX||!nz(i->item,32))return 0;
    if(i->action==HD_CUSTODY_PICKUP)return nz(i->actor,16)&&nz(i->before,32)&&nz(i->after,32)&&memcmp(i->before,i->after,32);
    return i->action==HD_CUSTODY_DISCARD&&!nz(i->actor,16)&&!nz(i->before,32)&&!nz(i->after,32);
}
static int safe(int f){struct stat s;return !fstat(f,&s)&&S_ISREG(s.st_mode)&&s.st_uid==geteuid()&&s.st_nlink==1&&!(s.st_mode&077);}
static int lock(int d){
    int f;struct stat s;if(fstat(d,&s)||!S_ISDIR(s.st_mode)||s.st_uid!=geteuid()||(s.st_mode&077))return -1;
    f=openat(d,LOCK,O_CREAT|O_RDWR|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC,0600);
    if(f<0)return -1;
    if(!safe(f)||flock(f,LOCK_EX)){close(f);return -1;}
    return f;
}
static int names(char a[96],char b[96],const hd_death_plan *p,uint32_t slot){
    int n,m;if(!hd_death_plan_valid(p)||!slot||slot>HD_CUSTODY_SLOTS_MAX)return 0;
    n=snprintf(a,96,"hd-custody-%" PRIu32 "-%" PRIu64 "-%" PRIu32 ".intent",p->rule_id,p->generation,slot);
    m=snprintf(b,96,"hd-custody-%" PRIu32 "-%" PRIu64 "-%" PRIu32 ".settled",p->rule_id,p->generation,slot);
    return n>0&&n<96&&m>0&&m<96;
}
static void p32(unsigned char *p,uint32_t v){unsigned j;for(j=0;j<4;j++)p[j]=(unsigned char)(v>>(8*j));}
static void p64(unsigned char *p,uint64_t v){unsigned j;for(j=0;j<8;j++)p[j]=(unsigned char)(v>>(8*j));}
static uint32_t g32(const unsigned char *p){uint32_t v=0;unsigned j;for(j=0;j<4;j++)v|=(uint32_t)p[j]<<(8*j);return v;}
static uint32_t crc(const unsigned char *p,size_t n){uint32_t c=~0u;size_t k;unsigned j;for(k=0;k<n;k++){c^=p[k];for(j=0;j<8;j++)c=(c>>1)^(0xedb88320u&(0u-(c&1u)));}return ~c;}
static void encode(unsigned char b[WIRE],const hd_death_plan *p,const hd_custody_intent *i){
    memset(b,0,WIRE);memcpy(b,"HDCU1",5);p32(b+8,p->rule_id);p64(b+12,p->generation);
    p32(b+20,i->slot);p32(b+24,i->action);memcpy(b+28,p->plan_id,32);memcpy(b+60,p->corpse,32);
    memcpy(b+92,i->item,32);memcpy(b+124,i->actor,16);memcpy(b+140,i->before,32);memcpy(b+172,i->after,32);
    p32(b+204,crc(b,204));
}
static int decode(const unsigned char b[WIRE],const hd_death_plan *p,uint32_t slot,hd_custody_intent *out){
    unsigned char expected[WIRE];hd_custody_intent i;memset(&i,0,sizeof i);
    i.slot=g32(b+20);i.action=g32(b+24);memcpy(i.item,b+92,32);memcpy(i.actor,b+124,16);
    memcpy(i.before,b+140,32);memcpy(i.after,b+172,32);
    if(i.slot!=slot||!valid(&i))return 0;
    encode(expected,p,&i); /* checks all identity, reserved bytes and CRC */
    if(memcmp(expected,b,WIRE))return 0;
    *out=i;return 1;
}
static int read_wire(int d,const char *name,unsigned char b[WIRE]){
    unsigned char raw[WIRE+1u];size_t n=0;ssize_t k;int f,s=HD_DEATH_OK;
    f=openat(d,name,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    if(f<0)return errno==ENOENT?HD_DEATH_NOT_READY:errno==ELOOP?HD_DEATH_CORRUPT:HD_DEATH_IO;
    if(!safe(f))s=HD_DEATH_CORRUPT;
    while(s==HD_DEATH_OK&&n<sizeof raw){
        k=read(f,raw+n,sizeof raw-n);if(k<0){if(errno==EINTR)continue;s=HD_DEATH_IO;break;}
        if(!k)break;
        n+=(size_t)k;
    }
    if(s==HD_DEATH_OK&&n!=WIRE)s=HD_DEATH_CORRUPT;
    if(close(f)&&s==HD_DEATH_OK)s=HD_DEATH_IO;
    if(s==HD_DEATH_OK)memcpy(b,raw,WIRE);
    return s;
}
static int publish(int d,const char *name,const unsigned char b[WIRE]){
    char tmp[96];int f=-1,j,ok=1;size_t n=0;ssize_t k;
    for(j=0;j<64;j++){snprintf(tmp,sizeof tmp,".hd-custody.%ld.%d.tmp",(long)getpid(),j);
        f=openat(d,tmp,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);if(f>=0||errno!=EEXIST)break;}
    if(f<0)return HD_DEATH_IO;
    while(n<WIRE){k=write(f,b+n,WIRE-n);if(k<0&&errno==EINTR)continue;
        if(k<=0){ok=0;break;}n+=(size_t)k;}
    if(ok&&fsync(f))ok=0;
    if(close(f))ok=0;
    if(!ok){unlinkat(d,tmp,0);return HD_DEATH_IO;}
    if(linkat(d,tmp,d,name,0)){
        int e=errno;unlinkat(d,tmp,0);return e==EEXIST?HD_DEATH_CONFLICT:HD_DEATH_IO;
    }
    if(unlinkat(d,tmp,0)||fsync(d))return HD_DEATH_UNCERTAIN;
    return HD_DEATH_OK;
}
static int lookup(int d,const char *a,const char *b,const hd_death_plan *p,uint32_t slot,
    hd_custody_intent *i,unsigned *state,unsigned char raw[WIRE]){
    unsigned char done[WIRE];int s=read_wire(d,a,raw),t=read_wire(d,b,done);
    if(s==HD_DEATH_NOT_READY)return t==HD_DEATH_NOT_READY?s:HD_DEATH_CORRUPT;
    if(s!=HD_DEATH_OK)return s;
    if(!decode(raw,p,slot,i))return HD_DEATH_CORRUPT;
    if(t==HD_DEATH_OK){if(memcmp(done,raw,WIRE))return HD_DEATH_CORRUPT;*state=HD_CUSTODY_SETTLED;}
    else if(t==HD_DEATH_NOT_READY)*state=HD_CUSTODY_PENDING;
    else return t;
    return fsync(d)?HD_DEATH_UNCERTAIN:HD_DEATH_OK;
}
static int proof(int s){return s==HD_DEATH_PROOF_EXACT?HD_DEATH_OK:s==HD_DEATH_PROOF_ABSENT?HD_DEATH_NOT_READY:s==HD_DEATH_PROOF_CONFLICT?HD_DEATH_CONFLICT:HD_DEATH_UNCERTAIN;}
static int native_proof(int d,const hd_death_plan *p,const hd_custody_intent *i,
    const hd_custody_authority *a,hd_escrow_hash hash,int terminal){
    unsigned char *buf=malloc(HD_ESCROW_PAYLOAD_MAX);size_t n;int s;
    if(!buf)return HD_DEATH_IO;
    s=hd_escrow_read(d,p,buf,HD_ESCROW_PAYLOAD_MAX,&n,hash);
    if(s==HD_DEATH_OK)s=proof(terminal?a->terminal(a->ctx,p,i,buf,n):a->source(a->ctx,p,i,buf,n));
    free(buf);return s;
}
int hd_custody_prepare(int d,const hd_death_plan *p,const hd_custody_intent *i,
    const hd_custody_authority *h,hd_escrow_hash hash){
    char a[96],b[96];hd_custody_intent old;unsigned state;unsigned char raw[WIRE],next[WIRE];int lk,s;
    if(!valid(i)||!h||!h->source||!h->terminal||!hash||!names(a,b,p,i->slot))return HD_DEATH_BLOCKED;
    lk=lock(d);if(lk<0)return HD_DEATH_IO;
    encode(next,p,i);s=lookup(d,a,b,p,i->slot,&old,&state,raw);
    if(s==HD_DEATH_OK)s=!memcmp(raw,next,WIRE)?HD_DEATH_EXISTS:HD_DEATH_CONFLICT;
    else if(s==HD_DEATH_NOT_READY){
        s=native_proof(d,p,i,h,hash,0);
        if(s==HD_DEATH_OK)s=publish(d,a,next);
    }
    close(lk);return s;
}
int hd_custody_read(int d,const hd_death_plan *p,uint32_t slot,hd_custody_intent *out,unsigned *state){
    char a[96],b[96];hd_custody_intent i;unsigned st;unsigned char raw[WIRE];int lk,s;
    if(!out||!state||!names(a,b,p,slot))return HD_DEATH_BLOCKED;
    lk=lock(d);if(lk<0)return HD_DEATH_IO;s=lookup(d,a,b,p,slot,&i,&st,raw);
    if(s==HD_DEATH_OK){*out=i;*state=st;}
    close(lk);return s;
}
int hd_custody_confirm(int d,const hd_death_plan *p,uint32_t slot,
    const hd_custody_authority *h,hd_escrow_hash hash){
    char a[96],b[96];hd_custody_intent i;unsigned state;unsigned char raw[WIRE];int lk,s;
    if(!h||!h->source||!h->terminal||!hash||!names(a,b,p,slot))return HD_DEATH_BLOCKED;
    lk=lock(d);if(lk<0)return HD_DEATH_IO;
    s=lookup(d,a,b,p,slot,&i,&state,raw);
    if(s==HD_DEATH_OK){s=native_proof(d,p,&i,h,hash,1);
        if(s==HD_DEATH_OK)s=state==HD_CUSTODY_SETTLED?HD_DEATH_EXISTS:publish(d,b,raw);}
    close(lk);return s;
}
