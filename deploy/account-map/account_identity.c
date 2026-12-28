#define _GNU_SOURCE
#include "account_identity.h"
#include "account_map.h"
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/random.h>
#include <sys/stat.h>
#include <unistd.h>
static int filename(const char *name,char file[40]){
    size_t i;char normalized[20];
    if(!name)return 0;
    for(i=0;i<sizeof normalized;i++){
        unsigned char c=(unsigned char)name[i];if(!c)break;
        if(c>='A'&&c<='Z')c=(unsigned char)(c+('a'-'A'));
        if(c<'a'||c>'z')return 0;
        normalized[i]=(char)c;
    }
    if(i<3||i>=sizeof normalized)return 0;
    normalized[i]=0;snprintf(file,40,"id-%s",normalized);return 1;
}
static int secure_file(int fd){
    struct stat s;return fstat(fd,&s)==0&&S_ISREG(s.st_mode)&&s.st_uid==geteuid()&&s.st_nlink==1&&(s.st_mode&077)==0&&s.st_size==40;
}
static int read_key(int dirfd,const char *file,char key[33]){
    char buf[41];int fd;size_t off=0;ssize_t n;
    fd=openat(dirfd,file,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK);
    if(fd<0)return errno==ENOENT?0:-1;
    if(!secure_file(fd)){close(fd);return -1;}
    while(off<sizeof buf){n=read(fd,buf+off,sizeof buf-off);if(n<0&&errno==EINTR)continue;if(n<=0)break;off+=(size_t)n;}
    if(close(fd)||off!=40||memcmp(buf,"HDID1 ",6)||buf[38]!='\n'||buf[39]!='\n')return -1;
    memcpy(key,buf+6,32);key[32]=0;
    if(!hd_map_key_valid(key)){memset(key,0,33);return -1;}
    return 1;
}
static int new_key(char key[33]){
    unsigned char bytes[16];size_t off=0,i;ssize_t n;
    const char *digits="0123456789abcdef";
    while(off<sizeof bytes){n=getrandom(bytes+off,sizeof bytes-off,0);if(n<0&&errno==EINTR)continue;if(n<=0)return 0;off+=(size_t)n;}
    for(i=0;i<sizeof bytes;i++){key[i*2]=digits[bytes[i]>>4];key[i*2+1]=digits[bytes[i]&15];}
    key[32]=0;return 1;
}
static int write_key(int dirfd,const char *file,const char *key){
    char tmp[64],record[41];int fd,ok;size_t off=0;ssize_t n;
    snprintf(tmp,sizeof tmp,".%s.%ld.tmp",file,(long)getpid());
    snprintf(record,sizeof record,"HDID1 %s\n\n",key);
    fd=openat(dirfd,tmp,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
    if(fd<0)return 0;
    while(off<40){n=write(fd,record+off,40-off);if(n<0&&errno==EINTR)continue;if(n<=0)break;off+=(size_t)n;}
    ok=off==40&&fsync(fd)==0;if(close(fd))ok=0;
    if(!ok||renameat(dirfd,tmp,dirfd,file)<0){unlinkat(dirfd,tmp,0);return 0;}
    return fsync(dirfd)==0;
}
static int rotate(int dirfd,const char *file,char key[33]){
    char candidate[33],old[33];int result=read_key(dirfd,file,old);
    /* Existing malformed identity is an operator-recovery blocker.
       Do not silently detach a previously existing character. */
    if(result<0||!new_key(candidate)||(result==1&&!strcmp(old,candidate))||!write_key(dirfd,file,candidate))return 0;
    memcpy(key,candidate,33);return 1;
}
int hd_map_identity_existing(int dirfd,const char *name,char key[33]){
    char file[40];int result;if(!key)return 0;memset(key,0,33);
    if(!filename(name,file))return 0;
    result=read_key(dirfd,file,key);
    if(result==1)return 1;
    if(result<0)return 0;
    return rotate(dirfd,file,key);
}
int hd_map_identity_new(int dirfd,const char *name,char key[33]){
    char file[40];if(!key)return 0;memset(key,0,33);
    return filename(name,file)&&rotate(dirfd,file,key);
}
int hd_map_identity_retire(int dirfd,const char *name){
    char file[40];if(!filename(name,file))return 0;
    if(unlinkat(dirfd,file,0)<0&&errno!=ENOENT)return 0;
    return fsync(dirfd)==0;
}

/* Read-only generation check: never issue a new identity during export. */
int hd_map_identity_matches(int dirfd,const char *name,const char *key){
    char file[40],current[33];
    return hd_map_key_valid(key)&&filename(name,file)&&
           read_key(dirfd,file,current)==1&&!strcmp(current,key);
}
