#define _GNU_SOURCE
#include <assert.h>
#include "account_profile.inc"

int main(int argc,char **argv)
{
    int dir,fd;
    char key[33],other[33],filename[48],record[4096];
    struct stat st;
    ssize_t bytes;
    hd_profile_record p={0};
    assert(argc==2);
    dir=open(argv[1],O_RDONLY|O_DIRECTORY|O_NOFOLLOW);
    assert(dir>=0);
    assert(hd_map_identity_new(dir,"Explorer",key));
    assert(hd_map_identity_matches(dir,"EXPLORER",key));
    assert(!hd_map_identity_matches(dir,"Another",key));
    p.timestamp=1798488000;p.level=12;p.health=23;p.health_max=42;
    p.mana=9;p.mana_max=15;p.experience=123456;p.gold=200;
    p.attribute[0]=16;p.attribute[1]=13;p.attribute[2]=11;p.attribute[3]=14;p.attribute[4]=9;
    p.weapon[0]=123;p.weapon[1]=234;p.realm[1]=345;p.has_void=1;p.void_points=7;
    strcpy(p.equipment[19],"a <script> test blade");
    assert(hd_profile_write(dir,"Explorer",key,&p));
    snprintf(filename,sizeof filename,"%s.profile",key);
    fd=openat(dir,filename,O_RDONLY|O_NOFOLLOW);assert(fd>=0);
    assert(!fstat(fd,&st)&&S_ISREG(st.st_mode)&&(st.st_mode&077)==0&&st.st_nlink==1);
    bytes=read(fd,record,sizeof record-1);assert(bytes>0);record[bytes]=0;close(fd);
    assert(strstr(record,"HDPROFILE1 1798488000\nS 12 23 42 9 15 16 13 11 14 9 123456 200\n"));
    assert(strstr(record,"W 123 234 0 0 0\nM 0 345 0 0\nV 7\nE 20 "));
    p.gold=2147483648UL;assert(!hd_profile_write(dir,"Explorer",key,&p));p.gold=200;
    p.equipment[0][0]='\n';assert(!hd_profile_write(dir,"Explorer",key,&p));p.equipment[0][0]=0;
    assert(!chmod(argv[1],0755));assert(!hd_profile_write(dir,"Explorer",key,&p));assert(!chmod(argv[1],0700));
    assert(hd_map_identity_new(dir,"Explorer",other));assert(strcmp(key,other));
    assert(!hd_profile_write(dir,"Explorer",key,&p));assert(!hd_map_identity_matches(dir,"Explorer",key));
    assert(hd_map_identity_retire(dir,"Explorer"));assert(!hd_profile_write(dir,"Explorer",other,&p));
    assert(faccessat(dir,"id-explorer",F_OK,0)<0); /* No identity recreation on read. */
    /* Publish new-generation fixture for the Python decoder. Old file remains private. */
    assert(hd_map_identity_new(dir,"Explorer",other));
    assert(hd_profile_write(dir,"Explorer",other,&p));
    printf("%s\n",other);
    close(dir);return 0;
}
