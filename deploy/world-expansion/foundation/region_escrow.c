#define _POSIX_C_SOURCE 200809L
#include "region_escrow.h"
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <stdlib.h>
#include <stdio.h>
#include <inttypes.h>
#include <errno.h>
#include <string.h>

#define LOCK "hd-region-escrow.lock"
static int private_file(int fd){
    struct stat st;
    return !fstat(fd,&st)&&S_ISREG(st.st_mode)&&st.st_uid==geteuid()&&
        st.st_nlink==1&&!(st.st_mode&077);
}
static int lock(int dir){
    int f;struct stat st;
    if(fstat(dir,&st)||!S_ISDIR(st.st_mode)||st.st_uid!=geteuid()||(st.st_mode&077))return -1;
    f=openat(dir,LOCK,O_RDWR|O_CREAT|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK,0600);
    if(f<0)return -1;
    if(!private_file(f)||flock(f,LOCK_EX)){close(f);return -1;}
    return f;
}
static int path(char out[96],uint32_t rule,uint64_t gen){
    int n=snprintf(out,96,"hd-escrow-%" PRIu32 "-%" PRIu64 ".v1",rule,gen);
    return rule&&gen&&n>0&&n<96;
}
static int digest_ok(const hd_death_plan *p,const unsigned char *raw,size_t n,hd_escrow_hash hash){
    unsigned char digest[32];
    if(!raw||!n||n>HD_ESCROW_PAYLOAD_MAX||!hash)return 0;
    hash(raw,n,digest);return !memcmp(digest,p->corpse,32);
}
static int read_payload(int dir,const char *name,const hd_death_plan *p,
    unsigned char *buf,size_t *used,hd_escrow_hash hash){
    int f,s=HD_DEATH_OK;size_t n=0;ssize_t k;
    f=openat(dir,name,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK);
    if(f<0)return errno==ENOENT?HD_DEATH_NOT_READY:errno==ELOOP?HD_DEATH_CORRUPT:HD_DEATH_IO;
    if(!private_file(f))s=HD_DEATH_CORRUPT;
    while(s==HD_DEATH_OK&&n<=HD_ESCROW_PAYLOAD_MAX){
        k=read(f,buf+n,HD_ESCROW_PAYLOAD_MAX+1u-n);
        if(k<0){if(errno==EINTR)continue;s=HD_DEATH_IO;break;}
        if(!k)break;
        n+=(size_t)k;
    }
    if(s==HD_DEATH_OK&&!digest_ok(p,buf,n,hash))s=HD_DEATH_CORRUPT;
    if(close(f)&&s==HD_DEATH_OK)s=HD_DEATH_IO;
    if(s==HD_DEATH_OK)*used=n;
    return s;
}
static int write_all(int fd,const unsigned char *p,size_t n){
    ssize_t k;while(n){k=write(fd,p,n);if(k<0){if(errno==EINTR)continue;return 0;}
        if(!k)return 0;
        p+=k;n-=(size_t)k;
    }return 1;
}
static int publish(int dir,const char *name,const unsigned char *raw,size_t n){
    char tmp[96];int f=-1,i,ok;
    for(i=0;i<64;i++){
        snprintf(tmp,sizeof tmp,".hd-escrow.%ld.%d.tmp",(long)getpid(),i);
        f=openat(dir,tmp,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
        if(f>=0||errno!=EEXIST)break;
    }
    if(f<0)return HD_DEATH_IO;
    ok=write_all(f,raw,n)&&!fsync(f);if(close(f))ok=0;
    if(!ok){unlinkat(dir,tmp,0);return HD_DEATH_IO;}
    if(linkat(dir,tmp,dir,name,0)){
        int err=errno;unlinkat(dir,tmp,0);return err==EEXIST?HD_DEATH_CONFLICT:HD_DEATH_IO;
    }
    /* A crash before unlink leaves two hard links; readers fail closed. */
    if(unlinkat(dir,tmp,0)||fsync(dir))return HD_DEATH_UNCERTAIN;
    return HD_DEATH_OK;
}
int hd_escrow_prepare(int dir,uint32_t rule,uint64_t generation,const unsigned char *payload,
    size_t n,hd_escrow_hash hash){
    char name[96];hd_death_plan p;hd_clock_entry c;unsigned char *old;size_t len;
    int lk,s;
    if(!payload||!n||n>HD_ESCROW_PAYLOAD_MAX||!hash||!path(name,rule,generation))return HD_DEATH_BLOCKED;
    s=hd_death_plan_read(dir,rule,generation,&p);
    if(s!=HD_DEATH_OK)return s;
    lk=lock(dir);if(lk<0)return HD_DEATH_IO;
    if(s==HD_DEATH_OK&&(hd_clock_read(dir,rule,&c)!=HD_CLOCK_OK||c.state!=HD_CLOCK_DEATH_PENDING||
        c.generation!=generation||c.due!=p.due))s=HD_DEATH_BLOCKED;
    if(s==HD_DEATH_OK&&!digest_ok(&p,payload,n,hash))s=HD_DEATH_CONFLICT;
    if(s==HD_DEATH_OK){
        old=malloc(HD_ESCROW_PAYLOAD_MAX+1u);
        if(!old)s=HD_DEATH_IO;
        else{
            s=read_payload(dir,name,&p,old,&len,hash);
            if(s==HD_DEATH_NOT_READY)s=publish(dir,name,payload,n);
            else if(s==HD_DEATH_OK)s=len==n&&!memcmp(old,payload,n)?HD_DEATH_EXISTS:HD_DEATH_CONFLICT;
            free(old);
        }
    }
    close(lk);return s;
}
int hd_escrow_read(int dir,const hd_death_plan *p,unsigned char *out,
    size_t cap,size_t *used,hd_escrow_hash hash){
    char name[96];unsigned char *buf;size_t n=0;int lk,s;
    if(!out||!used||!hash||!hd_death_plan_valid(p)||!path(name,p->rule_id,p->generation))return HD_DEATH_BLOCKED;
    lk=lock(dir);if(lk<0)return HD_DEATH_IO;
    buf=malloc(HD_ESCROW_PAYLOAD_MAX+1u);
    if(!buf)s=HD_DEATH_IO;
    else{
        s=read_payload(dir,name,p,buf,&n,hash);
        if(s==HD_DEATH_OK&&n>cap)s=HD_DEATH_BLOCKED;
        if(s==HD_DEATH_OK&&fsync(dir))s=HD_DEATH_UNCERTAIN;
        if(s==HD_DEATH_OK){memcpy(out,buf,n);*used=n;}
        free(buf);
    }
    close(lk);return s;
}
