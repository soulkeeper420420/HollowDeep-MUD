#define _POSIX_C_SOURCE 200809L
#include "../foundation/region_clock_store.h"
#include <assert.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
static const char *ledger="hd-region-clocks.v1",*lock="hd-region-clocks.lock";
static void tear(int fd,const char *dir){unlinkat(fd,ledger,0);unlinkat(fd,lock,0);close(fd);assert(rmdir(dir)==0);}
int main(void){
    char path[]="/tmp/hd-clock-test.XXXXXX",path2[]="/tmp/hd-clock-bad.XXXXXX";
    uint32_t ids[]={10,20},bad[]={20,10};
    hd_clock_entry e,x;
    int fd,st,child,fd2;
    assert(mkdtemp(path)!=NULL);fd=open(path,O_RDONLY|O_DIRECTORY);assert(fd>=0);
    assert(hd_clock_read(fd,10,&e)==HD_CLOCK_BLOCKED);
    assert(hd_clock_commission(fd,bad,2,100)==HD_CLOCK_BLOCKED);
    assert(hd_clock_commission(fd,ids,2,100)==HD_CLOCK_OK);
    assert(hd_clock_commission(fd,ids,2,100)==HD_CLOCK_BLOCKED);
    assert(hd_clock_claim(fd,10,99,&e)==HD_CLOCK_BLOCKED);
    assert(hd_clock_claim(fd,10,100,&e)==HD_CLOCK_OK&&e.generation==1&&e.state==HD_CLOCK_ACTIVE);
    assert(hd_clock_claim(fd,10,99999,&x)==HD_CLOCK_BLOCKED);
    assert(hd_clock_death(fd,10,99,200,100)==HD_CLOCK_BLOCKED);
    assert(hd_clock_death(fd,10,1,200,3600)==HD_CLOCK_OK);
    assert(hd_clock_death(fd,10,1,200,3600)==HD_CLOCK_BLOCKED);
    close(fd);fd=open(path,O_RDONLY|O_DIRECTORY);assert(fd>=0);
    assert(hd_clock_read(fd,10,&x)==HD_CLOCK_OK&&x.due==3800&&x.state==HD_CLOCK_WAIT);
    assert(hd_clock_read(fd,20,&x)==HD_CLOCK_OK&&x.due==100);
    assert(hd_clock_claim(fd,10,3799,&x)==HD_CLOCK_BLOCKED);
    assert(hd_clock_claim(fd,10,3800,&x)==HD_CLOCK_OK&&x.generation==2);
    assert(hd_clock_death(fd,10,1,3801,3600)==HD_CLOCK_BLOCKED);
    assert(hd_clock_cancel_absent(fd,10,2,3801,13)==HD_CLOCK_OK);
    assert(hd_clock_claim(fd,10,3813,&x)==HD_CLOCK_BLOCKED);
    assert(hd_clock_claim(fd,10,3814,&x)==HD_CLOCK_OK&&x.generation==3);
    /* Simultaneous contenders: exactly one durable ACTIVE generation. */
    child=fork();assert(child>=0);
    if(child==0){int z=hd_clock_claim(fd,20,100,&x);_exit(z==HD_CLOCK_OK?0:z==HD_CLOCK_BLOCKED?1:2);}
    st=hd_clock_claim(fd,20,100,&x);assert(st==HD_CLOCK_OK||st==HD_CLOCK_BLOCKED);
    {int ws;assert(waitpid(child,&ws,0)==child&&WIFEXITED(ws));assert((st==HD_CLOCK_OK&&WEXITSTATUS(ws)==1)||(st==HD_CLOCK_BLOCKED&&WEXITSTATUS(ws)==0));}
    assert(hd_clock_read(fd,20,&x)==HD_CLOCK_OK&&x.generation==1&&x.state==HD_CLOCK_ACTIVE);
    assert(hd_clock_death(fd,20,1,UINT64_MAX,3600)==HD_CLOCK_BLOCKED);
    assert(hd_clock_read(fd,999,&x)==HD_CLOCK_BLOCKED);
    tear(fd,path);
    assert(mkdtemp(path2)!=NULL);fd2=open(path2,O_RDONLY|O_DIRECTORY);assert(fd2>=0);
    fd=openat(fd2,ledger,O_WRONLY|O_CREAT|O_EXCL,0600);assert(fd>=0);assert(write(fd,"broken\n",7)==7);close(fd);
    assert(hd_clock_read(fd2,10,&x)==HD_CLOCK_CORRUPT);
    assert(hd_clock_commission(fd2,ids,2,100)==HD_CLOCK_CORRUPT);
    unlinkat(fd2,ledger,0);assert(symlinkat("/dev/null",fd2,ledger)==0);
    assert(hd_clock_commission(fd2,ids,2,100)!=HD_CLOCK_OK);
    tear(fd2,path2);
    puts("persistent clock tests: durable replay, generations, independent clocks, concurrent claim, corrupt/symlink refusal passed");
    return 0;
}
