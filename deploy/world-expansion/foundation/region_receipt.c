#define _POSIX_C_SOURCE 200809L
#include "region_receipt.h"
#include "region_clock_store.h"
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#include <stdio.h>
#include <errno.h>
#include <inttypes.h>
/* fixed endian wire format, no struct padding or native pointer data */
#define HEADER 100u
#define ROW 96u
#define TAIL 4u
#define MAX_WIRE (HEADER+ROW*HD_DEATH_RECIPIENTS_MAX+TAIL)
#define LOCK "hd-region-receipts.lock"
static int nonzero(const unsigned char *p,size_t n){size_t i;unsigned x=0;for(i=0;i<n;i++)x|=p[i];return x!=0;}
int hd_death_plan_valid(const hd_death_plan *p){
    size_t i;
    if(!p||!p->rule_id||!p->template_id||!p->room_id||!p->generation||p->due<90||
       !p->count||p->count>HD_DEATH_RECIPIENTS_MAX||!nonzero(p->plan_id,sizeof p->plan_id)||
       !nonzero(p->corpse,sizeof p->corpse))return 0;
    for(i=0;i<p->count;i++){
        const hd_death_recipient *r=&p->recipients[i];
        if(!nonzero(r->actor,sizeof r->actor)||!nonzero(r->before,sizeof r->before)||
           !nonzero(r->after,sizeof r->after)||(i&&memcmp(p->recipients[i-1].actor,r->actor,sizeof r->actor)>=0)||
           (r->xp>INT32_MAX||r->gold>INT32_MAX))return 0;
        /* If a positive delta exists, the canonical serialized state must differ. */
        if((r->xp||r->gold)&&!memcmp(r->before,r->after,sizeof r->before))return 0;
    }
    return 1;
}
static void put32(unsigned char *p,uint32_t v){unsigned i;for(i=0;i<4;i++)p[i]=(unsigned char)(v>>(i*8));}
static void put64(unsigned char *p,uint64_t v){unsigned i;for(i=0;i<8;i++)p[i]=(unsigned char)(v>>(i*8));}
static uint32_t get32(const unsigned char *p){unsigned i;uint32_t v=0;for(i=0;i<4;i++)v|=(uint32_t)p[i]<<(i*8);return v;}
static uint64_t get64(const unsigned char *p){unsigned i;uint64_t v=0;for(i=0;i<8;i++)v|=(uint64_t)p[i]<<(i*8);return v;}
static uint32_t crc32(const unsigned char *p,size_t n){uint32_t c=~0u;size_t i;unsigned j;for(i=0;i<n;i++){c^=p[i];for(j=0;j<8;j++)c=(c>>1)^(0xedb88320u&(0u-(c&1u)));}return ~c;}
static size_t encode(const hd_death_plan *p,unsigned char *raw){
    size_t i,n=HEADER+ROW*p->count+TAIL;unsigned char *d;
    memset(raw,0,n);memcpy(raw,"HDRD1",5);raw[5]=(unsigned char)p->count;
    put32(raw+8,p->rule_id);put32(raw+12,p->template_id);put32(raw+16,p->room_id);
    put64(raw+20,p->generation);put64(raw+28,p->due);memcpy(raw+36,p->plan_id,32);memcpy(raw+68,p->corpse,32);
    for(i=0;i<p->count;i++){const hd_death_recipient *r=&p->recipients[i];d=raw+HEADER+i*ROW;
        memcpy(d,r->actor,16);memcpy(d+16,r->before,32);memcpy(d+48,r->after,32);put64(d+80,r->xp);put64(d+88,r->gold);}
    put32(raw+n-TAIL,crc32(raw,n-TAIL));return n;
}
static int decode(const unsigned char *raw,size_t n,hd_death_plan *p){
    hd_death_plan t;size_t i;const unsigned char *d;
    if(n<HEADER+ROW+TAIL||n>MAX_WIRE||memcmp(raw,"HDRD1",5)||!raw[5]||raw[5]>HD_DEATH_RECIPIENTS_MAX||
       raw[6]||raw[7]||n!=HEADER+ROW*(size_t)raw[5]+TAIL||get32(raw+n-TAIL)!=crc32(raw,n-TAIL))return 0;
    memset(&t,0,sizeof t);t.count=raw[5];t.rule_id=get32(raw+8);t.template_id=get32(raw+12);t.room_id=get32(raw+16);
    t.generation=get64(raw+20);t.due=get64(raw+28);memcpy(t.plan_id,raw+36,32);memcpy(t.corpse,raw+68,32);
    for(i=0;i<t.count;i++){hd_death_recipient *r=&t.recipients[i];d=raw+HEADER+i*ROW;
        memcpy(r->actor,d,16);memcpy(r->before,d+16,32);memcpy(r->after,d+48,32);r->xp=get64(d+80);r->gold=get64(d+88);}
    if(!hd_death_plan_valid(&t))return 0;
    *p=t;return 1;
}
static int private_file(int f){struct stat s;return fstat(f,&s)==0&&S_ISREG(s.st_mode)&&s.st_nlink==1&&s.st_uid==geteuid()&&!(s.st_mode&077);}
static int lockdir(int dir){struct stat s;int f;if(fstat(dir,&s)||!S_ISDIR(s.st_mode)||s.st_uid!=geteuid()||(s.st_mode&077))return -1;
    f=openat(dir,LOCK,O_CREAT|O_RDWR|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK,0600);
    if(f<0)return -1;
    if(!private_file(f)||flock(f,LOCK_EX)){close(f);return -1;}return f;}
static int name(char *dest,size_t n,uint32_t rule,uint64_t gen){int r=snprintf(dest,n,"hd-death-%" PRIu32 "-%" PRIu64 ".v1",rule,gen);return r>0&&(size_t)r<n;}
static int readall(int fd,unsigned char *buf,size_t cap,size_t *len){size_t n=0;ssize_t z;while(n<cap){z=read(fd,buf+n,cap-n);if(z<0){if(errno==EINTR)continue;return 0;}if(!z){*len=n;return 1;}n+=(size_t)z;}*len=n;return 1;}
static int read_plan(int dir,const char *file,hd_death_plan *p){
    int f,status;unsigned char raw[MAX_WIRE+1];size_t n;
    f=openat(dir,file,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    if(f<0)return errno==ENOENT?HD_DEATH_NOT_READY:(errno==ELOOP?HD_DEATH_CORRUPT:HD_DEATH_IO);
    if(!private_file(f))status=HD_DEATH_CORRUPT;
    else if(!readall(f,raw,sizeof raw,&n))status=HD_DEATH_IO;
    else if(!decode(raw,n,p))status=HD_DEATH_CORRUPT;
    else status=HD_DEATH_OK;
    if(close(f)&&status==HD_DEATH_OK)status=HD_DEATH_IO;
    return status;
}
static int writeall(int f,const unsigned char *p,size_t n){ssize_t z;while(n){z=write(f,p,n);if(z<0){if(errno==EINTR)continue;return 0;}if(!z)return 0;p+=z;n-=(size_t)z;}return 1;}
/* All callers hold lock. The name was proven absent; never replace a manifest. */
static int commit_bytes(int dir,const char *file,const unsigned char *raw,size_t n){
    char tmp[96];int f=-1,i,ok;
    for(i=0;i<64;i++){snprintf(tmp,sizeof tmp,".hd-death.%ld.%d.tmp",(long)getpid(),i);
        f=openat(dir,tmp,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0600);if(f>=0||errno!=EEXIST)break;}
    if(f<0)return HD_DEATH_IO;
    ok=writeall(f,raw,n)&&!fsync(f);if(close(f))ok=0;
    if(!ok){unlinkat(dir,tmp,0);return HD_DEATH_IO;}
    /* linkat is create-only even in the presence of an out-of-contract writer.
     * Crash between link and unlink conservatively leaves nlink>1 -> blocked. */
    if(linkat(dir,tmp,dir,file,0)){int e=errno;unlinkat(dir,tmp,0);return e==EEXIST?HD_DEATH_CONFLICT:HD_DEATH_IO;}
    if(unlinkat(dir,tmp,0)||fsync(dir))return HD_DEATH_UNCERTAIN;
    return HD_DEATH_OK;
}
static int commit(int dir,const char *file,const hd_death_plan *p){
    unsigned char raw[MAX_WIRE];size_t n=encode(p,raw);return commit_bytes(dir,file,raw,n);
}
#define NOATTACH_WIRE 76u
static int noattach_name(char *dest,size_t n,uint32_t id,uint64_t gen){
    int r=snprintf(dest,n,"hd-noattach-%" PRIu32 "-%" PRIu64 ".v1",id,gen);
    return id&&gen&&r>0&&(size_t)r<n;
}
static int noattach_valid(const hd_noattach_certificate *c){
    return c&&c->rule_id&&c->template_id&&c->room_id&&c->generation&&c->observed_at&&
        c->retry_seconds>=13&&c->retry_seconds<=300&&c->observed_at<=UINT64_MAX-c->retry_seconds&&nonzero(c->evidence,32);
}
static uint64_t noattach_due(const hd_noattach_certificate *c){return c->observed_at+c->retry_seconds;}
static void noattach_encode(unsigned char b[NOATTACH_WIRE],const hd_noattach_certificate *c){
    memset(b,0,NOATTACH_WIRE);memcpy(b,"HDNA1",5);put32(b+8,c->rule_id);put32(b+12,c->template_id);put32(b+16,c->room_id);
    put64(b+20,c->generation);put64(b+28,c->observed_at);put32(b+36,c->retry_seconds);memcpy(b+40,c->evidence,32);
    put32(b+72,crc32(b,72));
}
static int noattach_read_locked(int dir,uint32_t id,uint64_t gen,hd_noattach_certificate *out){
    char file[96];unsigned char raw[NOATTACH_WIRE+1],exact[NOATTACH_WIRE];size_t n;
    hd_noattach_certificate c;int f,s;
    if(!noattach_name(file,sizeof file,id,gen))return HD_DEATH_BLOCKED;
    f=openat(dir,file,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    if(f<0)return errno==ENOENT?HD_DEATH_NOT_READY:errno==ELOOP?HD_DEATH_CORRUPT:HD_DEATH_IO;
    if(!private_file(f))s=HD_DEATH_CORRUPT;
    else if(!readall(f,raw,sizeof raw,&n))s=HD_DEATH_IO;
    else if(n!=NOATTACH_WIRE)s=HD_DEATH_CORRUPT;
    else{
        memset(&c,0,sizeof c);c.rule_id=get32(raw+8);c.template_id=get32(raw+12);c.room_id=get32(raw+16);
        c.generation=get64(raw+20);c.observed_at=get64(raw+28);c.retry_seconds=get32(raw+36);memcpy(c.evidence,raw+40,32);
        noattach_encode(exact,&c);
        s=noattach_valid(&c)&&c.rule_id==id&&c.generation==gen&&!memcmp(raw,exact,NOATTACH_WIRE)?HD_DEATH_OK:HD_DEATH_CORRUPT;
    }
    if(close(f)&&s==HD_DEATH_OK)s=HD_DEATH_IO;
    if(s==HD_DEATH_OK)*out=c;
    return s;
}
static int noattach_must_be_absent(int dir,uint32_t id,uint64_t gen){
    hd_noattach_certificate c;int s=noattach_read_locked(dir,id,gen,&c);
    return s==HD_DEATH_NOT_READY?HD_DEATH_OK:s==HD_DEATH_OK?HD_DEATH_CONFLICT:s;
}
int hd_noattach_read(int dir,uint32_t id,uint64_t gen,hd_noattach_certificate *out){
    int lk,s;char death[96];hd_death_plan p;hd_noattach_certificate c;
    if(!out||!id||!gen||!name(death,sizeof death,id,gen))return HD_DEATH_BLOCKED;
    lk=lockdir(dir);if(lk<0)return HD_DEATH_IO;
    s=noattach_read_locked(dir,id,gen,&c);
    if(s==HD_DEATH_OK){s=read_plan(dir,death,&p);s=s==HD_DEATH_NOT_READY?HD_DEATH_OK:s==HD_DEATH_OK?HD_DEATH_CONFLICT:s;}
    if(s==HD_DEATH_OK&&fsync(dir))s=HD_DEATH_UNCERTAIN;
    if(s==HD_DEATH_OK)*out=c;
    close(lk);return s;
}
static int clock_status(int s){switch(s){case HD_CLOCK_OK:return HD_DEATH_OK;case HD_CLOCK_BLOCKED:return HD_DEATH_BLOCKED;case HD_CLOCK_CORRUPT:return HD_DEATH_CORRUPT;case HD_CLOCK_UNCERTAIN:return HD_DEATH_UNCERTAIN;default:return HD_DEATH_IO;}}
static int exact_pending(int dir,const hd_death_plan *p){hd_clock_entry e;int s=hd_clock_read(dir,p->rule_id,&e);if(s!=HD_CLOCK_OK)return clock_status(s);return e.state==HD_CLOCK_DEATH_PENDING&&e.generation==p->generation&&e.due==p->due?HD_DEATH_OK:HD_DEATH_BLOCKED;}
int hd_death_plan_prepare(int dir,const hd_death_plan *p){
    char file[96];int lk,s;hd_death_plan old;unsigned char a[MAX_WIRE],b[MAX_WIRE];size_t an,bn;
    if(!hd_death_plan_valid(p)||!name(file,sizeof file,p->rule_id,p->generation))return HD_DEATH_BLOCKED;
    lk=lockdir(dir);if(lk<0)return HD_DEATH_IO;
    s=exact_pending(dir,p);
    if(s==HD_DEATH_OK)s=noattach_must_be_absent(dir,p->rule_id,p->generation);
    if(s==HD_DEATH_OK){s=read_plan(dir,file,&old);
        if(s==HD_DEATH_NOT_READY)s=commit(dir,file,p);
        else if(s==HD_DEATH_OK){an=encode(p,a);bn=encode(&old,b);s=an==bn&&!memcmp(a,b,an)?HD_DEATH_EXISTS:HD_DEATH_CONFLICT;}}
    close(lk);return s;
}
int hd_death_plan_read(int dir,uint32_t id,uint64_t gen,hd_death_plan *p){char file[96];hd_death_plan t;int lk,s;if(!id||!gen||!p||!name(file,sizeof file,id,gen))return HD_DEATH_BLOCKED;
    lk=lockdir(dir);if(lk<0)return HD_DEATH_IO;s=read_plan(dir,file,&t);
    if(s==HD_DEATH_OK){if(t.rule_id!=id||t.generation!=gen)s=HD_DEATH_CORRUPT;else s=noattach_must_be_absent(dir,id,gen);}
    if(s==HD_DEATH_OK)*p=t;
    close(lk);return s;}
static int proof(int s){switch(s){case HD_DEATH_PROOF_EXACT:return HD_DEATH_OK;case HD_DEATH_PROOF_ABSENT:return HD_DEATH_NOT_READY;case HD_DEATH_PROOF_CONFLICT:return HD_DEATH_CONFLICT;default:return HD_DEATH_UNCERTAIN;}}
static int check_proofs(const hd_death_authority *a,const hd_death_plan *p){
    int s=HD_DEATH_OK;size_t i;
    for(i=0;s==HD_DEATH_OK&&i<p->count;i++)s=proof(a->player(a->ctx,p,&p->recipients[i]));
    if(s==HD_DEATH_OK)s=proof(a->corpse(a->ctx,p));
    if(s==HD_DEATH_OK)s=proof(a->absent(a->ctx,p));
    return s;
}
static int authority_valid(const hd_death_authority *a){return a&&a->player&&a->corpse&&a->absent;}
int hd_death_plan_confirm(int dir,uint32_t id,uint64_t gen,const hd_death_authority *a){
    char file[96];hd_death_plan p;int lk,s;
    if(!id||!gen||!authority_valid(a)||!name(file,sizeof file,id,gen))return HD_DEATH_BLOCKED;
    lk=lockdir(dir);if(lk<0)return HD_DEATH_IO;
    s=read_plan(dir,file,&p);
    if(s==HD_DEATH_OK&&(p.rule_id!=id||p.generation!=gen))s=HD_DEATH_CORRUPT;
    if(s==HD_DEATH_OK)s=exact_pending(dir,&p);
    if(s==HD_DEATH_OK)s=noattach_must_be_absent(dir,id,gen);
    /* A visible manifest after a directory-fsync fault is not by itself durable.
     * Resync directory before trusting it; file contents were fsynced before link. */
    if(s==HD_DEATH_OK&&fsync(dir))s=HD_DEATH_UNCERTAIN;
    if(s==HD_DEATH_OK)s=check_proofs(a,&p);
    /* Clock API validates exact pending identity and original due again. */
    if(s==HD_DEATH_OK)s=clock_status(hd_clock_death_confirm(dir,id,gen,p.due));
    close(lk);return s;
}
int hd_noattach_cancel(int dir,const hd_noattach_certificate *c,const hd_noattach_authority *a){
    char file[96],death[96];hd_noattach_certificate old;hd_death_plan p;hd_clock_entry e;
    unsigned char raw[NOATTACH_WIRE],previous[NOATTACH_WIRE];int lk,s,existing=0;
    if(!noattach_valid(c)||!a||!a->never_attached||!noattach_name(file,sizeof file,c->rule_id,c->generation)||
       !name(death,sizeof death,c->rule_id,c->generation))return HD_DEATH_BLOCKED;
    lk=lockdir(dir);if(lk<0)return HD_DEATH_IO;
    s=clock_status(hd_clock_read(dir,c->rule_id,&e));
    if(s==HD_DEATH_OK&&(e.generation!=c->generation||
       (e.state!=HD_CLOCK_ACTIVE&&(e.state!=HD_CLOCK_WAIT||e.due!=noattach_due(c)))))s=HD_DEATH_BLOCKED;
    if(s==HD_DEATH_OK){
        s=read_plan(dir,death,&p);
        s=s==HD_DEATH_NOT_READY?HD_DEATH_OK:s==HD_DEATH_OK?HD_DEATH_CONFLICT:s;
    }
    if(s==HD_DEATH_OK){
        s=noattach_read_locked(dir,c->rule_id,c->generation,&old);
        noattach_encode(raw,c);
        if(s==HD_DEATH_OK){noattach_encode(previous,&old);existing=1;s=!memcmp(raw,previous,NOATTACH_WIRE)?HD_DEATH_OK:HD_DEATH_CONFLICT;}
        else if(s==HD_DEATH_NOT_READY)s=e.state==HD_CLOCK_ACTIVE?HD_DEATH_OK:HD_DEATH_BLOCKED;
    }
    if(s==HD_DEATH_OK)s=proof(a->never_attached(a->ctx,c));
    if(s==HD_DEATH_OK){if(existing){if(fsync(dir))s=HD_DEATH_UNCERTAIN;}
        else s=commit_bytes(dir,file,raw,NOATTACH_WIRE);}
    if(s==HD_DEATH_OK)s=e.state==HD_CLOCK_WAIT?HD_DEATH_EXISTS:
        clock_status(hd_clock_cancel_absent(dir,c->rule_id,c->generation,c->observed_at,c->retry_seconds));
    close(lk);return s;
}
int hd_death_guarded_claim_recoverable(int dir,uint32_t id,uint64_t now,const hd_death_authority *a,
    const hd_noattach_authority *na,hd_clock_entry *out){
    char file[96];hd_death_plan p;hd_noattach_certificate c;hd_clock_entry e;int lk,s,ns;
    if(!id||!out||!authority_valid(a))return HD_DEATH_BLOCKED;
    lk=lockdir(dir);if(lk<0)return HD_DEATH_IO;
    s=clock_status(hd_clock_read(dir,id,&e));
    if(s==HD_DEATH_OK&&(e.state!=HD_CLOCK_WAIT||now<e.due||e.generation==UINT64_MAX))s=HD_DEATH_BLOCKED;
    if(s==HD_DEATH_OK&&fsync(dir))s=HD_DEATH_UNCERTAIN;
    if(s==HD_DEATH_OK&&e.generation){
        if(!name(file,sizeof file,id,e.generation))s=HD_DEATH_BLOCKED;
        else{
            s=read_plan(dir,file,&p);ns=noattach_read_locked(dir,id,e.generation,&c);
            if(s==HD_DEATH_OK){
                if(p.rule_id!=id||p.generation!=e.generation||p.due!=e.due||ns==HD_DEATH_OK)s=HD_DEATH_CONFLICT;
                else if(ns!=HD_DEATH_NOT_READY)s=ns;
                else s=check_proofs(a,&p);
            }else if(s==HD_DEATH_NOT_READY&&ns==HD_DEATH_OK){
                if(noattach_due(&c)!=e.due)s=HD_DEATH_CONFLICT;
                else if(!na||!na->never_attached)s=HD_DEATH_NOT_READY;
                else s=proof(na->never_attached(na->ctx,&c));
            }else if(s==HD_DEATH_NOT_READY&&ns!=HD_DEATH_NOT_READY)s=ns;
        }
    }
    if(s==HD_DEATH_OK)s=clock_status(hd_clock_claim(dir,id,now,out));
    close(lk);return s;
}
int hd_death_guarded_claim(int dir,uint32_t id,uint64_t now,const hd_death_authority *a,hd_clock_entry *out){
    return hd_death_guarded_claim_recoverable(dir,id,now,a,NULL,out);
}
