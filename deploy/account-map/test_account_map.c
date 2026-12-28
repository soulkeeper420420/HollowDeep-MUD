#define _POSIX_C_SOURCE 200809L
#include "account_session.h"
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
static unsigned checks;
#define CHECK(x) do{checks++;if(!(x)){fprintf(stderr,"FAIL %d: %s\n",__LINE__,#x);exit(1);}}while(0)
static const char a[]="0123456789abcdef0123456789abcdef";
static const char b[]="ffffffffffffffffffffffffffffffff";
static char output[10000];static size_t pos;
static int emit(void *unused,const char *s){
    size_t n=strlen(s);(void)unused;if(pos+n+2>sizeof output)return 0;
    memcpy(output+pos,s,n);pos+=n;output[pos++]='\n';output[pos]=0;return 1;
}
int main(void){
    char dir[]="/tmp/hd-map-test-XXXXXX",name[40];int fd,f;
    hd_account_map *m=calloc(1,sizeof *m);hd_map_session s,t;int p=1,q=2;
    CHECK(m&&mkdtemp(dir));fd=open(dir,O_RDONLY|O_DIRECTORY);CHECK(fd>=0);
    CHECK(hd_map_key_valid(a)&&!hd_map_key_valid("../other")&&!hd_map_key_valid("abcd"));
    CHECK(hd_map_session_start(&s,fd,&p,a));CHECK(hd_map_session_start(&t,fd,&q,b));
    CHECK(hd_map_session_observe(&s,&q,99,"Other account",1,1)<0);
    CHECK(hd_map_session_observe(&s,&p,99,"Remote room",0,1)==0);
    CHECK(hd_map_session_observe(&s,&p,98,"Dark room",1,0)==0);
    CHECK(hd_map_load(fd,a,m)==0&&m->rooms==0);
    CHECK(hd_map_session_observe(&s,&p,1,"Oceancrest",1,1)==1);
    CHECK(hd_map_session_observe(&s,&p,1,"Oceancrest",1,1)==0);
    CHECK(hd_map_session_move(&s,&p,1,2,"east"));
    CHECK(hd_map_session_observe(&s,&p,2,"Memorial Fountain",1,1)==1);
    CHECK(hd_map_load(fd,a,m)==1&&m->rooms==2&&m->links==1&&m->link[0].from==1&&m->link[0].to==2);
    CHECK(hd_map_session_move(&s,&p,2,3,"secret"));
    CHECK(hd_map_session_observe(&s,&p,3,"Hidden",1,0)==0);
    CHECK(hd_map_session_observe(&s,&p,3,"Hidden",1,1)==1);
    CHECK(hd_map_load(fd,a,m)==1&&m->rooms==3&&m->links==1);
    CHECK(hd_map_session_move(&s,&p,3,4,"north"));
    hd_map_session_cancel(&s,&p);
    CHECK(hd_map_session_observe(&s,&p,4,"Teleport Landing",1,1)==1);
    CHECK(hd_map_load(fd,a,m)==1&&m->rooms==4&&m->links==1);
    CHECK(hd_map_session_observe(&t,&q,8,"Private room",1,1)==1);
    CHECK(!hd_map_session_export(&s,&q,a,0,0,emit,NULL));
    CHECK(hd_map_session_export(&s,&p,a,0,0,emit,NULL));
    CHECK(strstr(output,"R 1 4f6365616e6372657374\n")&&strstr(output,"L 1 2 65617374\n")&&!strstr(output,"R 8 "));
    hd_map_session_end(&s);CHECK(!hd_map_session_export(&s,&p,a,0,0,emit,NULL));
    CHECK(hd_map_session_start(&s,fd,&q,a)); /* reauthenticated same account, another connection */
    CHECK(hd_map_load(fd,a,m)==1&&m->rooms==4&&m->links==1);
    CHECK(hd_map_session_observe(&s,&q,4,"Teleport Landing",1,1)==0);
    CHECK(hd_map_session_export(&s,&q,b,0,0,emit,NULL));
    CHECK(hd_map_load(fd,b,m)==1&&m->rooms==1&&m->room[0].id==8);
    CHECK(hd_map_traverse(m,8,9,"east")<0); /* no unseen destination */
    CHECK(hd_map_visit(m,9,"Bad\nHDEXP1")<0);
    for(unsigned i=10;i<80;i++)CHECK(hd_map_visit(m,i,"A room")==1);
    CHECK(hd_map_store(fd,b,m)==1);
    pos=0;output[0]=0;CHECK(hd_map_page(m,a,0,0,0,emit,NULL));CHECK(strstr(output,"BEGIN 71 0 24 71 0")); 
    CHECK(!hd_map_page(m,a,24,m->revision-1,0,emit,NULL));
    CHECK(hd_map_page(m,a,24,m->revision,0,emit,NULL));
    CHECK(!hd_map_page(m,a,999,m->revision,0,emit,NULL));
    snprintf(name,sizeof name,"%s.map",b);CHECK(unlinkat(fd,name,0)==0);
    CHECK(symlinkat("/dev/null",fd,name)==0);CHECK(hd_map_load(fd,b,m)==-1);CHECK(unlinkat(fd,name,0)==0);
    f=openat(fd,name,O_CREAT|O_EXCL|O_WRONLY,0600);CHECK(f>=0);CHECK(write(f,"HDMAP1 2 1 0\nR 2 0a\n",20)==20);CHECK(close(f)==0);
    CHECK(hd_map_load(fd,b,m)==-1);CHECK(hd_map_session_observe(&t,&q,9,"Should not overwrite corruption",1,1)<0);
    CHECK(unlinkat(fd,name,0)==0);snprintf(name,sizeof name,"%s.map",a);CHECK(unlinkat(fd,name,0)==0);
    close(fd);CHECK(rmdir(dir)==0);free(m);printf("ACCOUNT_MAP_NATIVE_OK %u checks\n",checks);return 0;
}
