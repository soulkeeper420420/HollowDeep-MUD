#include "account_session.h"
#include <stdlib.h>
#include <string.h>
static int owns(hd_map_session *s,const void *p){return s&&p&&s->owner==p&&hd_map_key_valid(s->key)&&s->dirfd>=0;}
void hd_map_session_end(hd_map_session *s){if(s){memset(s,0,sizeof *s);s->dirfd=-1;}}
int hd_map_session_start(hd_map_session *s,int dirfd,const void *owner,const char *generation){
    if(!s)return 0;
    hd_map_session_end(s);
    if(dirfd<0||!owner||!hd_map_key_valid(generation))return 0;
    s->dirfd=dirfd;s->owner=owner;memcpy(s->key,generation,33);return 1;
}
void hd_map_session_cancel(hd_map_session *s,const void *owner){if(owns(s,owner))s->pending=0;}
int hd_map_session_move(hd_map_session *s,const void *owner,uint32_t from,uint32_t to,const char *exit_name){
    size_t n;
    if(!owns(s,owner))return 0;
    s->pending=0;
    if(!from||!to||from>32767||to>32767||from==to||!exit_name)return 0;
    for(n=0;n<HD_MAP_EXIT;n++){
        unsigned char c=(unsigned char)exit_name[n];
        if(!c)break;
        if(c<32||c>=127)return 0;
    }
    if(!n||n>=HD_MAP_EXIT)return 0;
    s->from=from;s->to=to;memcpy(s->exit,exit_name,n+1);s->pending=1;return 1;
}
int hd_map_session_observe(hd_map_session *s,const void *owner,uint32_t id,const char *title,int physical,int visible){
    hd_account_map *m;int move,changed,result,edge=0;uint32_t from;
    if(!owns(s,owner))return -1;
    /* A dark/remote renderer cannot create records or defer an edge. */
    move=s->pending&&s->to==id&&physical&&visible;from=s->from;s->pending=0;
    if(!physical)return 0;
    s->current=0;
    if(!visible)return 0;
    m=calloc(1,sizeof *m);if(!m)return -1;
    result=hd_map_load(s->dirfd,s->key,m);if(result<0)goto done;
    changed=hd_map_visit(m,id,title);
    if(changed<0){result=-1;goto done;}
    if(move&&hd_map_visited(m,from)){
        edge=hd_map_traverse(m,from,id,s->exit);if(edge<0){result=-1;goto done;}
    }
    result=changed||edge?hd_map_store(s->dirfd,s->key,m):0;
    if(result>=0)s->current=id;
done:free(m);return result;
}
int hd_map_session_export(hd_map_session *s,const void *owner,const char *challenge,uint32_t cursor,
                          uint32_t revision,hd_map_emit emit,void *ctx){
    hd_account_map *m;int ok;
    if(!owns(s,owner))return 0;
    m=calloc(1,sizeof *m);if(!m)return 0;
    ok=hd_map_load(s->dirfd,s->key,m)>=0&&hd_map_page(m,challenge,cursor,revision,hd_map_visited(m,s->current)?s->current:0,emit,ctx);
    free(m);return ok;
}
