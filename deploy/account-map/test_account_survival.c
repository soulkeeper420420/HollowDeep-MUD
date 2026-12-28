#define _GNU_SOURCE
#include <assert.h>
#include <string.h>
#include "account_survival.inc"
int main(int argc,char **argv)
{
    char key[33],other[33];
    struct hd_survival_profile p={1,1800,0,0,1,179};
    int dir;
    assert(argc==2);
    dir=open(argv[1],O_RDONLY|O_DIRECTORY|O_NOFOLLOW);assert(dir>=0);
    assert(hd_map_identity_new(dir,"Explorer",key));
    assert(hd_survival_profile_write(dir,"Explorer",key,1798488000UL,&p));
    p.gather_wait=181;assert(!hd_survival_profile_write(dir,"Explorer",key,1798488000UL,&p));p.gather_wait=179;
    p.status=3;assert(!hd_survival_profile_write(dir,"Explorer",key,1798488000UL,&p));p.status=1;
    assert(!hd_survival_profile_write(dir,"Another",key,1798488000UL,&p));
    assert(!chmod(argv[1],0755));assert(!hd_survival_profile_write(dir,"Explorer",key,1798488000UL,&p));assert(!chmod(argv[1],0700));
    assert(hd_map_identity_new(dir,"Explorer",other));assert(strcmp(key,other));
    assert(!hd_survival_profile_write(dir,"Explorer",key,1798488000UL,&p));
    assert(hd_survival_profile_write(dir,"Explorer",other,1798488000UL,&p));
    printf("%s\n",other);close(dir);return 0;
}
