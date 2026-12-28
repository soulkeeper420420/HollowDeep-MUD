/* Bounded, owner-only, generation-bound profile publication. Include in the
 * authenticated native adapter; never serialize a creature or an object. */
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>
#include <time.h>
#include "account_identity.h"
#include "account_map.h"

#define HD_PROFILE_SLOTS 20
#define HD_PROFILE_NAME 80
typedef struct {
    unsigned long timestamp, level, health, health_max, mana, mana_max;
    unsigned long attribute[5], experience, gold, weapon[5], realm[4];
    int has_void;
    unsigned long void_points;
    char equipment[HD_PROFILE_SLOTS][HD_PROFILE_NAME];
} hd_profile_record;

static int hd_profile_valid(const hd_profile_record *p)
{
    unsigned i,j;
    if(!p || !p->timestamp || p->timestamp>4102444800UL ||
       !p->level || p->level>255 || p->health>32767 || !p->health_max ||
       p->health_max>32767 || p->mana>32767 || p->mana_max>32767 ||
       p->experience>2147483647UL || p->gold>2147483647UL ||
       (p->has_void!=0 && p->has_void!=1) ||
       (p->has_void && p->void_points>2147483647UL))return 0;
    for(i=0;i<5;i++)
        if(p->attribute[i]>255 || p->weapon[i]>2147483647UL)return 0;
    for(i=0;i<4;i++)if(p->realm[i]>2147483647UL)return 0;
    for(i=0;i<HD_PROFILE_SLOTS;i++){
        if(!memchr(p->equipment[i],0,HD_PROFILE_NAME))return 0;
        for(j=0;p->equipment[i][j];j++){
            unsigned char c=(unsigned char)p->equipment[i][j];
            if(c<32 || c>=127)return 0;
        }
    }
    return 1;
}

static int hd_profile_write(int dirfd,const char *name,const char *key,
                            const hd_profile_record *p)
{
    struct stat st;
    char target[48],temp[80];
    FILE *stream;
    int fd,ok;
    unsigned i,j;
    if(!hd_profile_valid(p)||!hd_map_key_valid(key)||
       fstat(dirfd,&st)||!S_ISDIR(st.st_mode)||st.st_uid!=geteuid()||
       (st.st_mode&077)||!hd_map_identity_matches(dirfd,name,key))return 0;
    snprintf(target,sizeof target,"%s.profile",key);
    snprintf(temp,sizeof temp,".%s.%ld.tmp",target,(long)getpid());
    fd=openat(dirfd,temp,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
    if(fd<0)return 0;
    stream=fdopen(fd,"w");
    if(!stream){close(fd);unlinkat(dirfd,temp,0);return 0;}
    ok=fprintf(stream,"HDPROFILE1 %lu\nS %lu %lu %lu %lu %lu %lu %lu %lu %lu %lu %lu %lu\n",
        p->timestamp,p->level,p->health,p->health_max,p->mana,p->mana_max,
        p->attribute[0],p->attribute[1],p->attribute[2],p->attribute[3],p->attribute[4],
        p->experience,p->gold)>0;
    if(ok)ok=fprintf(stream,"W %lu %lu %lu %lu %lu\nM %lu %lu %lu %lu\n",
        p->weapon[0],p->weapon[1],p->weapon[2],p->weapon[3],p->weapon[4],
        p->realm[0],p->realm[1],p->realm[2],p->realm[3])>0;
    if(ok&&p->has_void)ok=fprintf(stream,"V %lu\n",p->void_points)>0;
    for(i=0;ok&&i<HD_PROFILE_SLOTS;i++){
        if(!p->equipment[i][0])continue;
        ok=fprintf(stream,"E %u ",i+1)>0;
        for(j=0;ok&&p->equipment[i][j];j++)
            ok=fprintf(stream,"%02x",(unsigned)(unsigned char)p->equipment[i][j])==2;
        if(ok)ok=fputc('\n',stream)!=EOF;
    }
    if(ferror(stream)||fflush(stream)||fsync(fd))ok=0;
    if(fclose(stream))ok=0;
    if(!ok||!hd_map_identity_matches(dirfd,name,key)||
       renameat(dirfd,temp,dirfd,target)){
        unlinkat(dirfd,temp,0);return 0;
    }
    return fsync(dirfd)==0;
}
