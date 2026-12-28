#include "native_save.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <stdint.h>

extern int write_crt(int, creature *, char);
extern int read_crt(int, creature *);
extern int write_crt_to_mem(char *, creature *, char);
extern int read_crt_from_mem(char *, creature *);
void merror(const char *msg, int severity) { fprintf(stderr, "%s (%d)\n", msg, severity); abort(); }
static unsigned checks;
#define CHECK(x) do { ++checks; if (!(x)) { fprintf(stderr, "check %u line %d: %s\n", checks, __LINE__, #x); exit(1); } } while (0)
typedef struct { const object *temp[2], *unknown; } classifier;
static enum hd_perm_native_kind classify(const object *o, void *ctx)
{
    classifier *c = ctx;
    if (o == c->unknown) return HD_NATIVE_UNKNOWN;
    if (o == c->temp[0] || o == c->temp[1]) return HD_NATIVE_TEMPORARY;
    return HD_NATIVE_ORDINARY;
}
static void free_list(otag *t)
{
    while (t) { otag *n = t->next_tag; free_list(t->obj->first_obj); free(t->obj); free(t); t = n; }
}
static void verify_saved(creature *p)
{
    otag *root=p->first_obj, *child;
    CHECK(root && !strcmp(root->obj->name,"normal gear"));
    CHECK(root->obj->value == 12);
    CHECK(root->next_tag && !strcmp(root->next_tag->obj->name,"ordinary pack"));
    CHECK(!root->next_tag->next_tag);
    child=root->next_tag->obj->first_obj;
    CHECK(child && !strcmp(child->obj->name,"normal gem"));
    CHECK(child->obj->value == 9 && !child->next_tag);
    CHECK(p->gold == 123 && p->experience == 456);
    free_list(root);
}
int main(void)
{
    static hd_perm_native_snapshot s;
    creature p={0}, before, decoded;
    object o[5]={0}, obefore[5];
    otag t[5]={0}, tbefore[5];
    classifier c={{&o[0],&o[3]},NULL};
    char buf[65536], path[]="/tmp/hd-perm-save.XXXXXX";
    int n,fd;
    unsigned i;
    p.type=PLAYER; p.gold=123; p.experience=456; p.hpmax=20; p.hpcur=18;
    strcpy(o[0].name,"temporary artifact A"); strcpy(o[1].name,"normal gear");
    strcpy(o[2].name,"ordinary pack"); strcpy(o[3].name,"temporary artifact B");
    strcpy(o[4].name,"normal gem"); o[1].value=12; o[4].value=9;
    for(i=0;i<5;i++) { t[i].obj=&o[i]; o[i].weight=1; }
    p.first_obj=&t[0]; t[0].next_tag=&t[1]; t[1].next_tag=&t[2];
    o[2].first_obj=&t[3]; t[3].next_tag=&t[4];
    before=p; memcpy(obefore,o,sizeof o); memcpy(tbefore,t,sizeof t);
    CHECK(hd_perm_native_snapshot_build(&p,&s,classify,&c));
    CHECK(s.omitted==2 && s.nodes==5 && s.retained==3 && s.roots==2);
    CHECK(!memcmp(&before,&p,sizeof p) && !memcmp(obefore,o,sizeof o) && !memcmp(tbefore,t,sizeof t));
    CHECK(s.player.first_obj->obj != &o[1]);
    CHECK(s.player.first_obj->obj->parent_crt==&s.player);
    CHECK(s.player.first_obj->next_tag->obj->first_obj->obj->parent_obj==s.player.first_obj->next_tag->obj);
    CHECK(!hd_perm_native_storage_allowed(&o[0],classify,&c));
    CHECK(!hd_perm_native_storage_allowed(&o[2],classify,&c));
    CHECK(hd_perm_native_storage_allowed(&o[1],classify,&c));
    n=write_crt_to_mem(buf,&s.player,0);
    CHECK(n>0 && (size_t)n==sizeof(creature)+sizeof(int)+3*(sizeof(object)+sizeof(int)));
    CHECK(!memmem(buf,n,"temporary artifact",18));
    CHECK(read_crt_from_mem(buf,&decoded)==n);
    verify_saved(&decoded);
    fd=mkstemp(path); CHECK(fd>=0); CHECK(!unlink(path));
    CHECK(write_crt(fd,&s.player,0)==0);
    CHECK(lseek(fd,0,SEEK_END)==n); CHECK(lseek(fd,0,SEEK_SET)==0);
    CHECK(read_crt(fd,&decoded)==0); verify_saved(&decoded); CHECK(!close(fd));
    CHECK(!memcmp(&before,&p,sizeof p) && !memcmp(obefore,o,sizeof o) && !memcmp(tbefore,t,sizeof t));
    c.unknown=&o[4]; CHECK(!hd_perm_native_snapshot_build(&p,&s,classify,&c)); CHECK(!s.player.first_obj && !s.nodes);
    c.unknown=NULL; CHECK(!hd_perm_native_snapshot_build(&p,&s,NULL,&c));
    p.ready[0]=&o[1]; CHECK(!hd_perm_native_snapshot_build(&p,&s,classify,&c)); p.ready[0]=NULL;
    o[0].first_obj=&t[4]; CHECK(!hd_perm_native_snapshot_build(&p,&s,classify,&c)); o[0].first_obj=NULL;
    t[4].next_tag=&t[3]; CHECK(!hd_perm_native_snapshot_build(&p,&s,classify,&c)); t[4].next_tag=NULL;
    t[2].next_tag=&t[1]; CHECK(!hd_perm_native_snapshot_build(&p,&s,classify,&c)); t[2].next_tag=NULL;
    t[4].obj=NULL; CHECK(!hd_perm_native_snapshot_build(&p,&s,classify,&c)); t[4].obj=&o[4];
    /* Names are not authority; two ordinary items with an artifact name
     * must survive. Only the exact classified instance is excluded. */
    strcpy(o[1].name,o[0].name);
    CHECK(hd_perm_native_snapshot_build(&p,&s,classify,&c));
    CHECK(!strcmp(s.player.first_obj->obj->name,o[0].name) && s.player.first_obj->obj->value==12);
    /* Bounds and duplicates: native writer silently truncates at 80; fail
     * before serialization so no ordinary player's property is lost. */
    {
        static object many[HD_NATIVE_SAVE_LIMIT+1];
        static otag links[HD_NATIVE_SAVE_LIMIT+1];
        p.first_obj=&links[0];
        for(i=0;i<HD_NATIVE_SAVE_LIMIT+1;i++){
            links[i].obj=&many[i]; links[i].next_tag=i+1<HD_NATIVE_SAVE_LIMIT+1?&links[i+1]:NULL;
        }
        links[79].next_tag=NULL; CHECK(hd_perm_native_snapshot_build(&p,&s,classify,&c)); CHECK(s.roots==80);
        links[79].next_tag=&links[80]; links[80].next_tag=NULL; CHECK(!hd_perm_native_snapshot_build(&p,&s,classify,&c));
        for(i=0;i<HD_NATIVE_SAVE_LIMIT+1;i++){ links[i].next_tag=NULL; many[i].first_obj=i+1<HD_NATIVE_SAVE_LIMIT+1?&links[i+1]:NULL; }
        many[15].first_obj=NULL; CHECK(hd_perm_native_snapshot_build(&p,&s,classify,&c)); CHECK(s.nodes==16);
        many[15].first_obj=&links[16]; CHECK(!hd_perm_native_snapshot_build(&p,&s,classify,&c));
        CHECK(!hd_perm_native_storage_allowed(&many[0],classify,&c));
    }
    printf("%u native save preview checks passed\n",checks);
    return 0;
}
