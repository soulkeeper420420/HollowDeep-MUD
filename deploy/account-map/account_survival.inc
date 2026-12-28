/* Independent native survival snapshot; prior map/profile/bounty clients unchanged. */
#include "survival_profile.h"
#include "provisions.h"
#include <fcntl.h>
#include <stdio.h>
#include <sys/stat.h>
#include <unistd.h>
#include "account_identity.h"
#include "account_map.h"

static int hd_survival_profile_valid(const struct hd_survival_profile *p,unsigned long now)
{
    if(!p||!now||now>4102444800UL||p->status<1||p->status>4) return 0;
    if(p->status!=HD_SURVIVAL_RECORDED)
        return !p->food&&!p->water&&!p->food_empty&&!p->water_empty&&!p->gather_wait;
    return p->food<=HD_PROVISION_FOOD_MAX&&p->water<=HD_PROVISION_WATER_MAX&&
           p->food_empty<=HD_PROVISION_GRACE&&p->water_empty<=HD_PROVISION_GRACE&&
           (!p->food||!p->food_empty)&&(!p->water||!p->water_empty)&&
           p->gather_wait<=HD_GATHER_COOLDOWN;
}
static int hd_survival_profile_write(int dirfd,const char *name,const char *key,
                                      unsigned long now,const struct hd_survival_profile *p)
{
    struct stat st;
    char target[48],temp[80];
    FILE *stream;
    int fd,ok;
    if(!hd_survival_profile_valid(p,now)||!hd_map_key_valid(key)||
       fstat(dirfd,&st)||!S_ISDIR(st.st_mode)||st.st_uid!=geteuid()||
       (st.st_mode&077)||!hd_map_identity_matches(dirfd,name,key))return 0;
    snprintf(target,sizeof target,"%s.survival",key);
    snprintf(temp,sizeof temp,".%s.%ld.tmp",target,(long)getpid());
    fd=openat(dirfd,temp,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
    if(fd<0)return 0;
    stream=fdopen(fd,"w");
    if(!stream){close(fd);unlinkat(dirfd,temp,0);return 0;}
    ok=fprintf(stream,"HDSURVIVAL1 %lu %u %u %u %u %u %u\n",now,p->status,
        p->food,p->water,p->food_empty,p->water_empty,p->gather_wait)>0;
    if(ferror(stream)||fflush(stream)||fsync(fd))ok=0;
    if(fclose(stream))ok=0;
    if(!ok||!hd_map_identity_matches(dirfd,name,key)||renameat(dirfd,temp,dirfd,target)){
        unlinkat(dirfd,temp,0);return 0;
    }
    return fsync(dirfd)==0;
}
