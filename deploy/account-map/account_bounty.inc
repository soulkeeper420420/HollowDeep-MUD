/* Separate read-only snapshot; only an authenticated native session calls it.
 * No website service can open player files or change the bounty ledger. */
#include "account_bounty_projection.h"
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include "account_identity.h"
#include "account_map.h"

static int hd_bounty_profile_label(const char *s,size_t cap,int allow_empty)
{
    size_t i;
    if (!memchr(s,0,cap) || (!allow_empty && !s[0])) return 0;
    for(i=0;s[i];i++) if ((unsigned char)s[i]<32 || (unsigned char)s[i]>=127) return 0;
    return 1;
}
static int hd_bounty_profile_valid(const struct hd_bounty_profile *p,unsigned long now)
{
    if(!p||!now||now>4102444800UL||p->active_id>HD_BOUNTY_CONTRACTS||
       p->reputation<p->completed||(!p->completed&&p->reputation)||
       !hd_faction_valid(p->reputation,p->standing,p->redeemed)||
       !hd_bounty_profile_label(p->rank,sizeof p->rank,0)||
       !hd_bounty_profile_label(p->title,sizeof p->title,!p->active_id)) return 0;
    if(!p->active_id) return !p->progress&&!p->required&&!p->title[0];
    return p->required>0&&p->required<=HD_BOUNTY_PROGRESS_MAX&&p->progress<=p->required;
}

static int hd_bounty_profile_hex(FILE *stream,const char *s)
{
    size_t i;
    if(!*s) return fputc('-',stream)!=EOF;
    for(i=0;s[i];i++) if(fprintf(stream,"%02x",(unsigned)(unsigned char)s[i])!=2) return 0;
    return 1;
}

static int hd_bounty_profile_write(int dirfd,const char *name,const char *key,
                                   unsigned long now,const struct hd_bounty_profile *p)
{
    struct stat st;
    char target[48],temp[80];
    FILE *stream;
    int fd,ok;
    if(!hd_bounty_profile_valid(p,now)||!hd_map_key_valid(key)||
       fstat(dirfd,&st)||!S_ISDIR(st.st_mode)||st.st_uid!=geteuid()||
       (st.st_mode&077)||!hd_map_identity_matches(dirfd,name,key)) return 0;
    snprintf(target,sizeof target,"%s.bounty",key);
    snprintf(temp,sizeof temp,".%s.%ld.tmp",target,(long)getpid());
    fd=openat(dirfd,temp,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
    if(fd<0)return 0;
    stream=fdopen(fd,"w");
    if(!stream){close(fd);unlinkat(dirfd,temp,0);return 0;}
    ok=fprintf(stream,"HDBOUNTY2 %lu %lu %lu %lu %lu %lu ",now,
        (unsigned long)p->completed,(unsigned long)p->reputation,(unsigned long)p->active_id,
        (unsigned long)p->progress,(unsigned long)p->required)>0;
    if(ok)ok=hd_bounty_profile_hex(stream,p->rank)&&fputc(' ',stream)!=EOF&&
        hd_bounty_profile_hex(stream,p->title)&&
        fprintf(stream," %lu %lu %lu %lu\n",(unsigned long)p->standing[0],
                (unsigned long)p->standing[1],(unsigned long)p->standing[2],
                (unsigned long)p->redeemed)>0;
    if(ferror(stream)||fflush(stream)||fsync(fd))ok=0;
    if(fclose(stream))ok=0;
    if(!ok||!hd_map_identity_matches(dirfd,name,key)||renameat(dirfd,temp,dirfd,target)){
        unlinkat(dirfd,temp,0);return 0;
    }
    return fsync(dirfd)==0;
}
