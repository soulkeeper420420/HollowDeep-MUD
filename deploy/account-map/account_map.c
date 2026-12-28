#define _POSIX_C_SOURCE 200809L
#include "account_map.h"
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#define HD_MAP_PAGE 24u
#define HD_MAP_FILE_MAX (4u*1024u*1024u)
static int hex(char c){return (c>='0'&&c<='9')||(c>='a'&&c<='f');}
int hd_map_key_valid(const char *s){
    size_t i;if(!s)return 0;
    for(i=0;i<32;i++)if(!hex(s[i]))return 0;
    return s[32]==0;
}
static int label(const char *s,size_t cap){
    size_t n;if(!s||!s[0])return 0;
    for(n=0;n<cap;n++){
        unsigned char c=(unsigned char)s[n];
        if(!c)return n>0;
        if(c<32||c==127||c>=128)return 0; /* native visible ASCII names only */
    }return 0;
}
static int rid(uint32_t id){return id>0&&id<=32767u;}
int hd_map_visited(const hd_account_map *m,uint32_t id){
    uint32_t i;if(!m||m->rooms>HD_MAP_ROOMS)return 0;
    for(i=0;i<m->rooms;i++)if(m->room[i].id==id)return 1;
    return 0;
}
static int edge_present(const hd_account_map *m,uint32_t a,uint32_t b,const char *s){
    uint32_t i;for(i=0;i<m->links;i++)if(m->link[i].from==a&&m->link[i].to==b&&!strcmp(m->link[i].exit,s))return 1;
    return 0;
}
int hd_map_valid(const hd_account_map *m){
    uint32_t i;unsigned char seen[32768]={0};
    if(!m||m->rooms>HD_MAP_ROOMS||m->links>HD_MAP_LINKS||(!m->revision&&(m->rooms||m->links)))return 0;
    for(i=0;i<m->rooms;i++){
        uint32_t id=m->room[i].id;
        if(!rid(id)||seen[id]||!label(m->room[i].title,HD_MAP_TITLE))return 0;
        seen[id]=1;
    }
    for(i=0;i<m->links;i++){
        const hd_map_link *l=m->link+i;
        if(!rid(l->from)||!rid(l->to)||l->from==l->to||!seen[l->from]||!seen[l->to]||!label(l->exit,HD_MAP_EXIT))return 0;
    }
    return 1;
}
static int shape(const hd_account_map *m){return m&&m->rooms<=HD_MAP_ROOMS&&m->links<=HD_MAP_LINKS&&m->revision<UINT32_MAX;}
int hd_map_visit(hd_account_map *m,uint32_t id,const char *title){
    hd_map_room *r;uint32_t i;
    if(!shape(m)||!rid(id)||!label(title,HD_MAP_TITLE))return HD_MAP_ERROR;
    for(i=0;i<m->rooms;i++)if(m->room[i].id==id){
        r=m->room+i;
        if(!strcmp(r->title,title))return HD_MAP_UNCHANGED;
        memset(r->title,0,sizeof r->title);strcpy(r->title,title);m->revision++;return HD_MAP_CHANGED;
    }
    if(m->rooms==HD_MAP_ROOMS)return HD_MAP_ERROR;
    r=m->room+m->rooms++;memset(r,0,sizeof *r);r->id=id;strcpy(r->title,title);m->revision++;return HD_MAP_CHANGED;
}
int hd_map_traverse(hd_account_map *m,uint32_t a,uint32_t b,const char *s){
    hd_map_link *l;
    if(!shape(m)||a==b||!hd_map_visited(m,a)||!hd_map_visited(m,b)||!label(s,HD_MAP_EXIT))return HD_MAP_ERROR;
    if(edge_present(m,a,b,s))return HD_MAP_UNCHANGED;
    if(m->links==HD_MAP_LINKS)return HD_MAP_ERROR;
    l=m->link+m->links++;memset(l,0,sizeof *l);l->from=a;l->to=b;strcpy(l->exit,s);m->revision++;return HD_MAP_CHANGED;
}
static void encode(char *out,const char *s){
    static const char digits[]="0123456789abcdef";
    while(*s){unsigned char c=(unsigned char)*s++;*out++=digits[c>>4];*out++=digits[c&15];}*out=0;
}
static int decode(char *out,size_t cap,const char *s){
    size_t n=0;while(*s){unsigned v=0,j;if(n+1>=cap)return 0;
        for(j=0;j<2;j++){char c=*s++;if(!hex(c))return 0;v=v*16+(unsigned)(c<='9'?c-'0':c-'a'+10);}
        if(v<32||v>=127)return 0;
        out[n++]=(char)v;
    }out[n]=0;return n>0;
}
static int line_get(FILE *f,char *line,size_t n){
    size_t z;if(!fgets(line,(int)n,f))return 0;
    z=strlen(line);if(!z||line[z-1]!='\n')return -1;
    line[z-1]=0;return 1;
}
static int u32(const char **s,uint32_t *v){
    uint32_t n=0;unsigned count=0;const char *p=*s;
    do{unsigned d=(unsigned char)*p-'0';if(d>9u)break;
        if(n>(UINT32_MAX-d)/10u)return 0;
        n=n*10+d;p++;count++;
    }while(*p);
    if(!count||(*p&&*p!=' '))return 0;
    *v=n;*s=p;return 1;
}
static int space(const char **s){if(**s!=' ')return 0;(*s)++;return 1;}
static int header(const char *s,hd_account_map *m){
    if(strncmp(s,"HDMAP1 ",7))return 0;
    s+=7;return u32(&s,&m->revision)&&space(&s)&&u32(&s,&m->rooms)&&space(&s)&&u32(&s,&m->links)&&!*s&&m->rooms<=HD_MAP_ROOMS&&m->links<=HD_MAP_LINKS;
}
static int row(const char *s,hd_map_room *r){
    if(strncmp(s,"R ",2))return 0;
    s+=2;return u32(&s,&r->id)&&space(&s)&&decode(r->title,sizeof r->title,s);
}
static int linkrow(const char *s,hd_map_link *l){
    if(strncmp(s,"L ",2))return 0;
    s+=2;return u32(&s,&l->from)&&space(&s)&&u32(&s,&l->to)&&space(&s)&&decode(l->exit,sizeof l->exit,s);
}
static int safe_file(int fd){
    struct stat st;return fstat(fd,&st)==0&&S_ISREG(st.st_mode)&&st.st_nlink==1&&st.st_uid==geteuid()&&(st.st_mode&077)==0&&st.st_size>=0&&(uintmax_t)st.st_size<HD_MAP_FILE_MAX;
}
int hd_map_load(int dirfd,const char *key,hd_account_map *m){
    char name[40],line[256];int fd,ok=0;FILE *f;uint32_t i;
    if(!m||!hd_map_key_valid(key))return -1;
    memset(m,0,sizeof *m);snprintf(name,sizeof name,"%s.map",key);
    fd=openat(dirfd,name,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK);
    if(fd<0)return errno==ENOENT?0:-1;
    if(!safe_file(fd)){close(fd);return -1;}
    f=fdopen(fd,"r");if(!f){close(fd);return -1;}
    if(line_get(f,line,sizeof line)!=1||!header(line,m))goto done;
    for(i=0;i<m->rooms;i++)if(line_get(f,line,sizeof line)!=1||!row(line,m->room+i))goto done;
    for(i=0;i<m->links;i++)if(line_get(f,line,sizeof line)!=1||!linkrow(line,m->link+i))goto done;
    if(fgetc(f)!=EOF||ferror(f)||!hd_map_valid(m))goto done;
    ok=1;
done:if(fclose(f))ok=0;if(!ok)memset(m,0,sizeof *m);return ok?1:-1;
}
static int render(const hd_account_map *m,uint32_t i,char *line,size_t cap){
    char encoded[HD_MAP_TITLE*2];int n;
    if(i<m->rooms){const hd_map_room *r=m->room+i;encode(encoded,r->title);n=snprintf(line,cap,"R %u %s",r->id,encoded);}
    else{const hd_map_link *l=m->link+i-m->rooms;encode(encoded,l->exit);n=snprintf(line,cap,"L %u %u %s",l->from,l->to,encoded);}
    return n>0&&(size_t)n<cap;
}
int hd_map_store(int dirfd,const char *key,const hd_account_map *m){
    char name[40],temp[80],line[256];uint32_t i;int fd,ok,closeok;FILE *f;
    if(!hd_map_key_valid(key)||!hd_map_valid(m))return -1;
    snprintf(name,sizeof name,"%s.map",key);snprintf(temp,sizeof temp,".%s.%ld.tmp",key,(long)getpid());
    fd=openat(dirfd,temp,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
    if(fd<0)return -1;
    f=fdopen(fd,"w");if(!f){close(fd);unlinkat(dirfd,temp,0);return -1;}
    ok=fprintf(f,"HDMAP1 %u %u %u\n",m->revision,m->rooms,m->links)>0;
    for(i=0;ok&&i<m->rooms+m->links;i++)ok=render(m,i,line,sizeof line)&&fprintf(f,"%s\n",line)>0;
    ok=ok&&fflush(f)==0&&fsync(fd)==0;closeok=fclose(f)==0;ok=ok&&closeok;
    if(!ok||renameat(dirfd,temp,dirfd,name)<0){unlinkat(dirfd,temp,0);return -1;}
    return fsync(dirfd)==0?1:-1;
}
int hd_map_page(const hd_account_map *m,const char *challenge,uint32_t cursor,
                uint32_t revision,uint32_t current,hd_map_emit emit,void *ctx){
    char line[256],entry[256];uint32_t i,end,total;
    if(!hd_map_valid(m)||!hd_map_key_valid(challenge)||!emit)return 0;
    if(current&&!hd_map_visited(m,current))return 0;
    total=m->rooms+m->links;
    if(cursor>total||(cursor&&revision!=m->revision))return 0;
    end=cursor+HD_MAP_PAGE;if(end>total)end=total;
    snprintf(line,sizeof line,"HDEXP1 %s BEGIN %u %u %u %u %u %u",challenge,m->revision,cursor,end,m->rooms,m->links,current);
    if(!emit(ctx,line))return 0;
    for(i=cursor;i<end;i++){
        if(!render(m,i,entry,sizeof entry))return 0;
        if(!emit(ctx,entry))return 0;
    }
    snprintf(line,sizeof line,"HDEXP1 %s END %u",challenge,end);
    return emit(ctx,line)!=0;
}
