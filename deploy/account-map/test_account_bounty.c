#define _GNU_SOURCE
#include <assert.h>
#include "account_bounty.inc"

int main(int argc,char **argv)
{
    int dir,fd;
    char key[33],other[33],file[48],record[512];
    struct hd_bounty_profile p={0};
    struct stat st;
    ssize_t n;
    assert(argc==2);
    dir=open(argv[1],O_RDONLY|O_DIRECTORY|O_NOFOLLOW);assert(dir>=0);
    assert(hd_map_identity_new(dir,"Explorer",key));
    strcpy(p.rank,"Applicant");
    assert(hd_bounty_profile_write(dir,"Explorer",key,1798488000UL,&p));
    p.completed=5;p.reputation=30;p.active_id=1;p.progress=6;p.required=6;
    p.standing[0]=10;p.standing[2]=20;p.redeemed=33;
    strcpy(p.rank,"Hunter");strcpy(p.title,"Rats in the Ruins");
    assert(hd_bounty_profile_write(dir,"Explorer",key,1798488000UL,&p));
    snprintf(file,sizeof file,"%s.bounty",key);
    fd=openat(dir,file,O_RDONLY|O_NOFOLLOW);assert(fd>=0);
    assert(!fstat(fd,&st)&&S_ISREG(st.st_mode)&&(st.st_mode&077)==0&&st.st_nlink==1);
    n=read(fd,record,sizeof record-1);assert(n>0);record[n]=0;close(fd);
    assert(!strcmp(record,"HDBOUNTY2 1798488000 5 30 1 6 6 48756e746572 5261747320696e20746865205275696e73 10 0 20 33\n"));
    p.standing[1]=1;assert(!hd_bounty_profile_write(dir,"Explorer",key,1798488000UL,&p));p.standing[1]=0;
    p.redeemed=64;assert(!hd_bounty_profile_write(dir,"Explorer",key,1798488000UL,&p));
    p.redeemed=35;assert(!hd_bounty_profile_write(dir,"Explorer",key,1798488000UL,&p));p.redeemed=33;
    p.progress=7;assert(!hd_bounty_profile_write(dir,"Explorer",key,1798488000UL,&p));p.progress=6;
    p.title[0]='\n';assert(!hd_bounty_profile_write(dir,"Explorer",key,1798488000UL,&p));p.title[0]='R';
    assert(!hd_bounty_profile_write(dir,"Another",key,1798488000UL,&p));
    assert(!chmod(argv[1],0755));assert(!hd_bounty_profile_write(dir,"Explorer",key,1798488000UL,&p));assert(!chmod(argv[1],0700));
    assert(hd_map_identity_new(dir,"Explorer",other));assert(strcmp(key,other));
    assert(!hd_bounty_profile_write(dir,"Explorer",key,1798488000UL,&p));
    assert(hd_map_identity_retire(dir,"Explorer"));assert(!hd_bounty_profile_write(dir,"Explorer",other,1798488000UL,&p));
    assert(hd_map_identity_new(dir,"Explorer",other));
    assert(hd_bounty_profile_write(dir,"Explorer",other,1798488000UL,&p));
    printf("%s\n",other);
    close(dir);return 0;
}
