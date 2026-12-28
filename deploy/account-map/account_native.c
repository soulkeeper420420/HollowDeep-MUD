#define _GNU_SOURCE
#include "mstruct.h"
#include "mextern.h"
#include "account_native.h"
#include "account_identity.h"
#include "account_session.h"
#include <errno.h>
#include <stdint.h>
#include <sys/types.h>
#ifndef HOLLOWDEEP_DATA_DIR
#define HOLLOWDEEP_DATA_DIR "hollowdeep-data"
#endif
static hd_map_session sessions[PMAX];
static int directory_ok(int fd,int private_child){
    struct stat st;
    /* The established game-data root can be group-readable/traversable
       (0750), but never group-writable or open to other users. Account
       maps themselves must remain owner-only (0700). */
    return fd>=0&&fstat(fd,&st)==0&&S_ISDIR(st.st_mode)&&st.st_uid==geteuid()&&
           (st.st_mode&(private_child?077:027))==0;
}
static int directory(void){
    int root,child;
    if(mkdir(HOLLOWDEEP_DATA_DIR,0700)<0&&errno!=EEXIST)return -1;
    root=open(HOLLOWDEEP_DATA_DIR,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    if(!directory_ok(root,0)){if(root>=0)close(root);return -1;}
    if(mkdirat(root,"account-maps",0700)<0&&errno!=EEXIST){close(root);return -1;}
    if(fsync(root)){close(root);return -1;}
    child=openat(root,"account-maps",O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    close(root);if(!directory_ok(child,1)){if(child>=0)close(child);return -1;}return child;
}
void hd_map_native_end(int fd){
    hd_map_session *s;if(fd<0||fd>=PMAX)return;
    s=&sessions[fd];if(s->owner&&s->dirfd>=0)close(s->dirfd);
    hd_map_session_end(s);
}
int hd_map_native_prepare(int fd,int new_character){
    creature *p;int dir;char key[33];
    if(fd<0||fd>=PMAX||!(p=Ply[fd].ply)||!memchr(p->name,0,sizeof p->name))return 0;
    hd_map_native_end(fd);dir=directory();if(dir<0)return 0;
    if(!(new_character?hd_map_identity_new(dir,p->name,key):hd_map_identity_existing(dir,p->name,key))||
       !hd_map_session_start(&sessions[fd],dir,p,key)){close(dir);return 0;}
    return 1;
}
static hd_map_session *own(creature *p){
    if(!p||p->type!=PLAYER||p->fd<0||p->fd>=PMAX||Ply[p->fd].ply!=p||
       sessions[p->fd].owner!=p)return NULL;
    return &sessions[p->fd];
}
void hd_map_native_move(creature *p,int from,int to,const char *exit_name){
    hd_map_session *s=own(p);if(!s)return;
    if(!p->parent_rom||p->parent_rom->rom_num!=from){hd_map_session_cancel(s,p);return;}
    (void)hd_map_session_move(s,p,(uint32_t)from,(uint32_t)to,exit_name);
}
void hd_map_native_observe(creature *p,room *r,int visible){
    hd_map_session *s=own(p);if(!s||!r)return;
    (void)hd_map_session_observe(s,p,(uint32_t)r->rom_num,r->name,
        p->parent_rom==r&&p->rom_num==r->rom_num,visible);
}
static int output(void *ctx,const char *line){
    creature *p=ctx;char chunk[65];size_t length=strlen(line);
    /* Native print() wraps prose at 77 columns. Emit short pieces without
       newlines to preserve the exact machine-readable row or header. */
    while(length){
        size_t n=length>64?64:length;
        memcpy(chunk,line,n);chunk[n]=0;print(p->fd,"%s",chunk);
        line+=n;length-=n;
    }
    print(p->fd,"\n");return 1;
}
static int parse_number(const char *s,uint32_t *out){
    uint32_t value=0;size_t i;if(!s||!s[0])return 0;
    for(i=0;s[i];i++){unsigned d=(unsigned char)s[i]-'0';if(d>9u||i>=10||value>(UINT32_MAX-d)/10u)return 0;value=value*10+d;}
    *out=value;return 1;
}
int hd_map_native_command(creature *p,cmd *c){
    hd_map_session *s=own(p);char challenge[33],prefix[32],action[32],cursor_text[12],revision_text[12],extra;
    uint32_t cursor,revision;int n;
    if(!s){if(p&&p->fd>=0)print(p->fd,"Account exploration is unavailable.\n");return 0;}
    if(!c||!memchr(c->fullstr,0,sizeof c->fullstr))return 0;
    n=sscanf(c->fullstr,"%31s %31s %32s %11s %11s %c",prefix,action,challenge,cursor_text,revision_text,&extra);
    if(n!=5||strcmp(prefix,"exploration")||strcmp(action,"export")||!hd_map_key_valid(challenge)||!parse_number(cursor_text,&cursor)||!parse_number(revision_text,&revision)){
        print(p->fd,"Your explored rooms and traveled routes are recorded for your character. Open your account map while logged in.\n");return 0;
    }
    if(!hd_map_session_export(s,p,challenge,cursor,revision,output,p))
        print(p->fd,"Exploration export unavailable or changed; refresh the map.\n");
    return 0;
}

#ifdef HD_WEB_ACCOUNT_PAIRING
#include "native_pair.h"
#ifndef HD_WEB_PAIR_SOCKET
#define HD_WEB_PAIR_SOCKET "/run/hollowdeep-web/pair.sock"
#endif
/* Register only for the authenticated native command table after a review
   of login, alias and password/command audit paths. No client-supplied name. */
int hd_map_native_web_link(creature *p,cmd *c){
    hd_map_session *s=own(p);char prefix[8],code[33],extra;
    if(!s||F_ISSET(p,PALIAS)||!memchr(p->name,0,sizeof p->name))return 0;
    if(!c||!memchr(c->fullstr,0,sizeof c->fullstr)||
       sscanf(c->fullstr,"%7s %32s %c",prefix,code,&extra)!=2||strcmp(prefix,"weblink")||!hd_map_key_valid(code)){
        print(p->fd,"Usage: weblink <code from your own website account>.\n");return 0;
    }
    if(hd_web_native_pair(code,s->key,p->name,HD_WEB_PAIR_SOCKET))
        print(p->fd,"Link request submitted. Return to your website account to confirm.\n");
    else print(p->fd,"Website linking is unavailable. Try again later.\n");
    return 0;
}
#endif
