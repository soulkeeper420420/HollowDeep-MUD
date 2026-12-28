#define _GNU_SOURCE
#include "account_identity.h"
#include "account_map.h"
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static unsigned n;
#define CHECK(c) do{n++;if(!(c)){fprintf(stderr,"FAIL %d %s\n",__LINE__,#c);exit(1);}}while(0)
int main(void){
    char temp[]="/tmp/hd-map-gen-XXXXXX",a[33],b[33],c[33],file[40];int fd;
    hd_account_map *m=calloc(1,sizeof *m);CHECK(m&&mkdtemp(temp));fd=open(temp,O_RDONLY|O_DIRECTORY);CHECK(fd>=0);
    CHECK(!hd_map_identity_existing(fd,"../bad",a));
    CHECK(hd_map_identity_new(fd,"Smokehero",a)&&hd_map_key_valid(a));
    CHECK(hd_map_identity_existing(fd,"SMOKEHERO",b)&&!strcmp(a,b));
    CHECK(hd_map_visit(m,12,"Private discovery")==1&&hd_map_store(fd,a,m)==1);
    CHECK(hd_map_identity_new(fd,"Smokehero",b)&&strcmp(a,b));
    CHECK(hd_map_load(fd,b,m)==0&&m->rooms==0);
    CHECK(hd_map_identity_existing(fd,"Otherhero",c)&&strcmp(b,c)&&strcmp(a,c));
    CHECK(hd_map_identity_retire(fd,"Smokehero"));
    CHECK(hd_map_identity_new(fd,"Smokehero",c)&&strcmp(a,c)&&strcmp(b,c));
    CHECK(hd_map_load(fd,c,m)==0);
    CHECK(unlinkat(fd,"id-otherhero",0)==0&&symlinkat("/dev/null",fd,"id-otherhero")==0);
    CHECK(!hd_map_identity_existing(fd,"Otherhero",c)&&!hd_map_identity_new(fd,"Otherhero",c));
    CHECK(unlinkat(fd,"id-otherhero",0)==0);
    CHECK(hd_map_identity_retire(fd,"Smokehero"));
    snprintf(file,sizeof file,"%s.map",a);CHECK(unlinkat(fd,file,0)==0);
    close(fd);CHECK(rmdir(temp)==0);free(m);printf("ACCOUNT_IDENTITY_OK %u checks\n",n);return 0;
}
