#define _GNU_SOURCE
#include <assert.h>
#include <string.h>
#include "account_profession.inc"
int main(int argc,char **argv)
{
    char key[33],other[33];int dir;struct hd_profession_profile p={1,{5,15,225}};
    assert(argc==2);dir=open(argv[1],O_RDONLY|O_DIRECTORY|O_NOFOLLOW);assert(dir>=0);
    assert(hd_map_identity_new(dir,"Explorer",key));
    assert(hd_profession_profile_write(dir,"Explorer",key,1798488000UL,&p));
    p.status=3;assert(!hd_profession_profile_write(dir,"Explorer",key,1798488000UL,&p));p.status=1;
    assert(!hd_profession_profile_write(dir,"Other",key,1798488000UL,&p));
    assert(!chmod(argv[1],0755));assert(!hd_profession_profile_write(dir,"Explorer",key,1798488000UL,&p));assert(!chmod(argv[1],0700));
    assert(hd_map_identity_new(dir,"Explorer",other));assert(strcmp(key,other));
    assert(!hd_profession_profile_write(dir,"Explorer",key,1798488000UL,&p));
    assert(hd_profession_profile_write(dir,"Explorer",other,1798488000UL,&p));
    printf("%s\n",other);close(dir);return 0;
}
