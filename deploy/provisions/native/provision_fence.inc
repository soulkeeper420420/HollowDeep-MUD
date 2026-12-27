/* Persistent claim intent. All transitions use one O_EXCL durable marker.
 * A failed/uncertain transaction leaves it behind across process restarts. */
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <string.h>
#define HD_PROVISION_PENDING "provisions.pending"
struct hpv_fence {int dir,fd;struct stat initial;};
static int hpv_sync(int fd) {int r;do r=fsync(fd);while(r<0&&errno==EINTR);return r;}
static int hpv_pending(const char *directory) {
    struct stat st;int d=open(directory,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC),r,e;
    if(d<0)return -1;
    r=fstatat(d,HD_PROVISION_PENDING,&st,AT_SYMLINK_NOFOLLOW);e=errno;close(d);
    return r==0?1:e==ENOENT?0:-1;
}
static int hpv_begin(const char *directory,const char *record,struct hpv_fence *f) {
    size_t used=0,n=strlen(record);ssize_t got;
    f->fd=-1;f->dir=-1;
    if(!n||n>512U)return -1;
    f->dir=open(directory,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    if(f->dir<0)return -1;
    f->fd=openat(f->dir,HD_PROVISION_PENDING,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
    if(f->fd<0)goto failed;
    if(fstat(f->fd,&f->initial)||!S_ISREG(f->initial.st_mode)||f->initial.st_nlink!=1)goto failed;
    while(used<n) {
        got=write(f->fd,record+used,n-used);
        if(got<0&&errno==EINTR)continue;
        if(got<=0)goto failed;
        used+=(size_t)got;
    }
    if(hpv_sync(f->fd)||hpv_sync(f->dir))goto failed;
    return 0;
failed:
    if(f->fd>=0)close(f->fd);
    close(f->dir);f->fd=f->dir=-1;
    /* If creation succeeded, never remove ambiguous intent here. */
    return -1;
}
static int hpv_finish(struct hpv_fence *f,int clear) {
    struct stat st;int r=0;
    if(f->fd<0||f->dir<0)return -1;
    if(clear) {
        if(fstatat(f->dir,HD_PROVISION_PENDING,&st,AT_SYMLINK_NOFOLLOW)||
           !S_ISREG(st.st_mode)||st.st_nlink!=1||st.st_dev!=f->initial.st_dev||
           st.st_ino!=f->initial.st_ino||unlinkat(f->dir,HD_PROVISION_PENDING,0)||
           hpv_sync(f->dir))r=-1;
    }
    if(close(f->fd))r=-1;
    if(close(f->dir))r=-1;
    f->fd=f->dir=-1;return r;
}
