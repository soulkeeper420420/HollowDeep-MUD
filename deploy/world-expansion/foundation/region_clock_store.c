#define _POSIX_C_SOURCE 200809L
#include "region_clock_store.h"
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <stdlib.h>
#include <inttypes.h>
#include <limits.h>

#define LEDGER "hd-region-clocks.v1"
#define LOCK "hd-region-clocks.lock"
#define MAX_CLOCKS 128
typedef struct { size_t n; hd_clock_entry e[MAX_CLOCKS]; } table;
static int private_regular(int fd) {
    struct stat s;
    return fstat(fd,&s)==0 && S_ISREG(s.st_mode) && s.st_nlink==1 &&
           s.st_uid==geteuid() && (s.st_mode&077)==0;
}
static int lockdir(int dir) {
    struct stat s;
    int fd;
    if(fstat(dir,&s)!=0 || !S_ISDIR(s.st_mode) || s.st_uid!=geteuid() ||
       (s.st_mode&077)!=0) return -1;
    fd=openat(dir,LOCK,O_CREAT|O_RDWR|O_CLOEXEC|O_NOFOLLOW,0600);
    if(fd<0)return -1;
    if(!private_regular(fd) || flock(fd,LOCK_EX)!=0){close(fd);return -1;}
    return fd;
}
static int unsigned_token(const char *s,uint64_t *out) {
    uint64_t n=0;
    if(!s||!*s)return 0;
    for(;*s;s++) {
        unsigned v;
        if(*s<'0'||*s>'9')return 0;
        v=(unsigned)(*s-'0');
        if(n>(UINT64_MAX-v)/10)return 0;
        n=n*10+v;
    }
    *out=n;return 1;
}
static int read_table(int dir,table *t) {
    int fd,status=HD_CLOCK_CORRUPT;
    FILE *f;
    char line[128],*s,*save;
    uint64_t count,value[4];
    size_t i,j;
    fd=openat(dir,LEDGER,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if(fd<0)return errno==ENOENT?HD_CLOCK_BLOCKED:HD_CLOCK_IO;
    if(!private_regular(fd)){close(fd);return HD_CLOCK_CORRUPT;}
    f=fdopen(fd,"r");if(!f){close(fd);return HD_CLOCK_IO;}
    if(!fgets(line,sizeof line,f) || strcmp(line,"HDRCLOCK1\n"))goto end;
    if(!fgets(line,sizeof line,f) || !strchr(line,'\n'))goto end;
    *strchr(line,'\n')=0;
    if(!unsigned_token(line,&count)||!count||count>MAX_CLOCKS)goto end;
    t->n=(size_t)count;
    for(i=0;i<t->n;i++){
        if(!fgets(line,sizeof line,f)||!strchr(line,'\n'))goto end;
        *strchr(line,'\n')=0;
        for(j=0,s=strtok_r(line," ",&save);s&&j<4;j++,s=strtok_r(NULL," ",&save)){
            if(!unsigned_token(s,&value[j]))goto end;
        }
        if(j!=4||s||!value[0]||value[0]>UINT32_MAX||
           (i&&value[0]<=t->e[i-1].rule_id)||
           (value[2]!=HD_CLOCK_WAIT&&value[2]!=HD_CLOCK_ACTIVE&&value[2]!=HD_CLOCK_DEATH_PENDING)||
           (value[2]==HD_CLOCK_ACTIVE&&(!value[1]||value[3]))||
           (value[2]==HD_CLOCK_DEATH_PENDING&&(!value[1]||value[3]<90)))goto end;
        t->e[i]=(hd_clock_entry){(uint32_t)value[0],value[1],value[3],(unsigned)value[2]};
    }
    if(fgetc(f)!=EOF||ferror(f))goto end;
    status=HD_CLOCK_OK;
end:
    if(fclose(f)!=0 && status==HD_CLOCK_OK)status=HD_CLOCK_IO;
    return status;
}
/* Under private directory lock. No replacement of arbitrary files. */
static int commit(int dir,const table *t) {
    char temp[96];
    FILE *f;
    size_t i;
    int fd=-1,attempt,ok=1;
    for(attempt=0;attempt<64;attempt++){
        snprintf(temp,sizeof temp,".hd-region-clocks.%ld.%d.tmp",(long)getpid(),attempt);
        fd=openat(dir,temp,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
        if(fd>=0||errno!=EEXIST)break;
    }
    if(fd<0)return HD_CLOCK_IO;
    f=fdopen(fd,"w");
    if(!f){close(fd);unlinkat(dir,temp,0);return HD_CLOCK_IO;}
    if(fprintf(f,"HDRCLOCK1\n%zu\n",t->n)<0)ok=0;
    for(i=0;i<t->n&&ok;i++){
        const hd_clock_entry *e=&t->e[i];
        if(fprintf(f,"%" PRIu32 " %" PRIu64 " %u %" PRIu64 "\n",e->rule_id,e->generation,e->state,e->due)<0)ok=0;
    }
    if(fflush(f)!=0||fsync(fd)!=0)ok=0;
    if(fclose(f)!=0)ok=0;
    if(!ok){unlinkat(dir,temp,0);return HD_CLOCK_IO;}
    if(renameat(dir,temp,dir,LEDGER)!=0){unlinkat(dir,temp,0);return HD_CLOCK_IO;}
    /* Rename may be visible, but durability is unconfirmed on directory-fsync
     * failure. Distinct result makes the native reward/spawn adapter fail shut. */
    if(fsync(dir)!=0)return HD_CLOCK_UNCERTAIN;
    return HD_CLOCK_OK;
}
static hd_clock_entry *find(table *t,uint32_t id) {
    size_t j;
    for(j=0;j<t->n;j++) if(t->e[j].rule_id==id)return &t->e[j];
    return NULL;
}
int hd_clock_commission(int dir,const uint32_t *ids,size_t count,uint64_t now) {
    table t;size_t j;int lk,st;
    if(!ids||!count||count>MAX_CLOCKS)return HD_CLOCK_BLOCKED;
    for(j=0;j<count;j++)if(!ids[j]||(j&&ids[j]<=ids[j-1]))return HD_CLOCK_BLOCKED;
    lk=lockdir(dir);if(lk<0)return HD_CLOCK_IO;
    st=read_table(dir,&t);
    if(st!=HD_CLOCK_BLOCKED){close(lk);return st==HD_CLOCK_OK?HD_CLOCK_BLOCKED:st;}
    t.n=count;
    for(j=0;j<count;j++)t.e[j]=(hd_clock_entry){ids[j],0,now,HD_CLOCK_WAIT};
    st=commit(dir,&t);close(lk);return st;
}
int hd_clock_read(int dir,uint32_t id,hd_clock_entry *out) {
    table t;hd_clock_entry *e;int lk,st;
    if(!out||!id)return HD_CLOCK_BLOCKED;
    lk=lockdir(dir);if(lk<0)return HD_CLOCK_IO;
    st=read_table(dir,&t);
    if(st==HD_CLOCK_OK){e=find(&t,id);if(!e)st=HD_CLOCK_BLOCKED;else *out=*e;}
    close(lk);return st;
}
int hd_clock_claim(int dir,uint32_t id,uint64_t now,hd_clock_entry *out) {
    table t;hd_clock_entry *e;int lk,st;
    if(!out||!id)return HD_CLOCK_BLOCKED;
    lk=lockdir(dir);if(lk<0)return HD_CLOCK_IO;
    st=read_table(dir,&t);
    if(st==HD_CLOCK_OK){
        e=find(&t,id);
        if(!e||e->state!=HD_CLOCK_WAIT||now<e->due||e->generation==UINT64_MAX)st=HD_CLOCK_BLOCKED;
        else {e->state=HD_CLOCK_ACTIVE;e->generation++;e->due=0;st=commit(dir,&t);if(st==HD_CLOCK_OK)*out=*e;}
    }
    close(lk);return st;
}
static int finish(int dir,uint32_t id,uint64_t gen,uint64_t now,uint32_t interval,int death) {
    table t;hd_clock_entry *e;int lk,st;
    if(!id||!gen||!interval||now>UINT64_MAX-interval||
       (death?(interval<90||interval>30u*86400u):(interval<13||interval>300)))return HD_CLOCK_BLOCKED;
    lk=lockdir(dir);if(lk<0)return HD_CLOCK_IO;
    st=read_table(dir,&t);
    if(st==HD_CLOCK_OK){
        e=find(&t,id);
        if(!e||e->state!=HD_CLOCK_ACTIVE||e->generation!=gen)st=HD_CLOCK_BLOCKED;
        else{e->state=HD_CLOCK_WAIT;e->due=now+interval;st=commit(dir,&t);}
    }
    close(lk);return st;
}
int hd_clock_cancel_absent(int dir,uint32_t id,uint64_t gen,uint64_t now,uint32_t retry){
    return finish(dir,id,gen,now,retry,0);
}
int hd_clock_death(int dir,uint32_t id,uint64_t gen,uint64_t now,uint32_t interval){
    return finish(dir,id,gen,now,interval,1);
}

int hd_clock_death_prepare(int dir,uint32_t id,uint64_t gen,uint64_t now,uint32_t interval) {
    table t;hd_clock_entry *e;int lk,st;
    if(!id||!gen||interval<90||interval>30u*86400u||now>UINT64_MAX-interval)return HD_CLOCK_BLOCKED;
    lk=lockdir(dir);if(lk<0)return HD_CLOCK_IO;
    st=read_table(dir,&t);
    if(st==HD_CLOCK_OK){
        e=find(&t,id);
        if(!e||e->state!=HD_CLOCK_ACTIVE||e->generation!=gen)st=HD_CLOCK_BLOCKED;
        else {e->state=HD_CLOCK_DEATH_PENDING;e->due=now+interval;st=commit(dir,&t);}
    }
    close(lk);return st;
}
int hd_clock_death_confirm(int dir,uint32_t id,uint64_t gen,uint64_t due) {
    table t;hd_clock_entry *e;int lk,st;
    if(!id||!gen||!due)return HD_CLOCK_BLOCKED;
    lk=lockdir(dir);if(lk<0)return HD_CLOCK_IO;
    st=read_table(dir,&t);
    if(st==HD_CLOCK_OK){
        e=find(&t,id);
        if(!e||e->state!=HD_CLOCK_DEATH_PENDING||e->generation!=gen||e->due!=due)st=HD_CLOCK_BLOCKED;
        else {e->state=HD_CLOCK_WAIT;st=commit(dir,&t);}
    }
    close(lk);return st;
}
