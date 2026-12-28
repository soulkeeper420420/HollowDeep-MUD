#include "native_consumables.h"
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned checks;
#define CHECK(x) do { ++checks; if (!(x)) { fprintf(stderr,"check %u line %d: %s\n",checks,__LINE__,#x); exit(1); } } while(0)
static char messages[PMAX][256];
static unsigned prints[PMAX];
void print(int fd,const char *fmt,...)
{
    va_list args;
    CHECK(fd>=0 && fd<PMAX);
    va_start(args,fmt);
    vsnprintf(messages[fd],sizeof messages[fd],fmt,args);
    va_end(args);
    ++prints[fd];
}
typedef struct {
    object *known;
    enum hd_perm_consumable type;
    creature *blocked;
    unsigned calls;
    int fail;
} context;
static enum hd_perm_consumable classify(const object *o,void *ptr)
{
    context *c=ptr;
    return o==c->known?c->type:HD_CONSUMABLE_OTHER;
}
static int eligible(const creature *p,enum hd_perm_consumable k,int actor,void *ptr)
{
    context *c=ptr;
    (void)k;(void)actor;
    return p!=c->blocked;
}
static int consume(creature *p,object *o,void *ptr)
{
    context *c=ptr; otag **tag;
    ++c->calls;
    if(c->fail) return 0;
    for(tag=&p->first_obj;*tag;tag=&(*tag)->next_tag) if((*tag)->obj==o) {
        *tag=(*tag)->next_tag;
        o->parent_crt=NULL; o->shotscur=0;
        return 1;
    }
    return 0;
}
static room here,away;
static creature people[8];
static ctag roster[8];
static object item;
static otag held;
static context ctx;
static void setup(enum hd_perm_consumable type)
{
    unsigned i;
    memset(&here,0,sizeof here); memset(&away,0,sizeof away);
    memset(people,0,sizeof people); memset(roster,0,sizeof roster);
    memset(&item,0,sizeof item); memset(&held,0,sizeof held);
    memset(messages,0,sizeof messages); memset(prints,0,sizeof prints);
    here.rom_num=1000; away.rom_num=1001; here.first_ply=&roster[0];
    for(i=0;i<8;i++) {
        people[i].type=PLAYER; people[i].fd=(short)i;
        people[i].parent_rom=&here; people[i].rom_num=here.rom_num;
        people[i].hpcur=20; people[i].hpmax=100;
        people[i].mpcur=5; people[i].mpmax=25;
        people[i].gold=17; people[i].experience=23;
        roster[i].crt=&people[i]; roster[i].next_tag=i<7?&roster[i+1]:NULL;
    }
    people[1].hpcur=95; people[2].hpcur=100;
    people[3].parent_rom=&away; people[3].rom_num=away.rom_num;
    people[4].hpcur=0; people[5].type=MONSTER; F_SET(&people[6],PALIAS);
    people[7].fd=-1;
    item.shotsmax=item.shotscur=1; item.parent_crt=&people[0];
    strcpy(item.name,"festival candy");
    people[0].first_obj=&held; held.obj=&item;
    ctx=(context){&item,type,NULL,0,0};
}
static enum hd_perm_use_result use(void)
{
    return hd_perm_use_consumable(&people[0],&item,1,classify,eligible,consume,&ctx);
}
int main(void)
{
    unsigned i;
    setup(HD_CONSUMABLE_CANDY);
    CHECK(use()==HD_REWARD_USED);
    CHECK(people[0].hpcur==60 && people[1].hpcur==100 && people[2].hpcur==100);
    CHECK(people[3].hpcur==20 && people[4].hpcur==0 && people[5].hpcur==20 && people[6].hpcur==20 && people[7].hpcur==20);
    CHECK(!people[0].first_obj && !item.shotscur && ctx.calls==1);
    CHECK(strstr(messages[0],"40 HP") && strstr(messages[1],"5 HP") && strstr(messages[2],"soothing wave"));
    for(i=0;i<8;i++) {
        CHECK(people[i].mpcur==5 && people[i].gold==17 && people[i].experience==23);
        CHECK(prints[i]==(i<3?1u:0u));
    }
    CHECK(use()==HD_REWARD_REFUSED && ctx.calls==1);
    setup(HD_CONSUMABLE_CANDY); people[0].hpcur=people[1].hpcur=100;
    CHECK(use()==HD_REWARD_REFUSED && ctx.calls==0 && item.shotscur==1);
    setup(HD_CONSUMABLE_CANDY); F_SET(&here,RNOMAG);
    CHECK(use()==HD_REWARD_REFUSED && ctx.calls==0);
    F_CLR(&here,RNOMAG); F_SET(&here,RNOPOT);
    CHECK(use()==HD_REWARD_REFUSED && ctx.calls==0);
    setup(HD_CONSUMABLE_CANDY); ctx.fail=1;
    CHECK(use()==HD_REWARD_REFUSED && ctx.calls==1 && item.shotscur==1 && people[0].hpcur==20 && !prints[0]);
    setup(HD_CONSUMABLE_CANDY); ctx.blocked=&people[1];
    CHECK(use()==HD_REWARD_USED && people[1].hpcur==95 && !prints[1]);
    setup(HD_CONSUMABLE_CANDY); ctx.blocked=&people[0];
    CHECK(use()==HD_REWARD_REFUSED && !ctx.calls);
    setup(HD_CONSUMABLE_CANDY); here.first_ply=&roster[1];
    CHECK(use()==HD_REWARD_REFUSED && !ctx.calls);
    setup(HD_CONSUMABLE_CANDY); roster[7].next_tag=&roster[0];
    CHECK(use()==HD_REWARD_REFUSED && !ctx.calls);
    setup(HD_CONSUMABLE_CANDY); people[1].fd=people[0].fd;
    CHECK(use()==HD_REWARD_REFUSED && !ctx.calls);
    setup(HD_CONSUMABLE_CANDY); item.parent_crt=&people[1];
    CHECK(use()==HD_REWARD_REFUSED && !ctx.calls);
    setup(HD_CONSUMABLE_CANDY); held.next_tag=&held;
    CHECK(use()==HD_REWARD_REFUSED && !ctx.calls);
    setup(HD_CONSUMABLE_CANDY); people[0].ready[0]=&item;
    CHECK(use()==HD_REWARD_REFUSED && !ctx.calls);
    setup(HD_CONSUMABLE_CANDY); item.shotsmax=2;
    CHECK(use()==HD_REWARD_REFUSED && !ctx.calls);
    setup(HD_CONSUMABLE_CANDY);
    CHECK(hd_perm_use_consumable(&people[0],&item,0,classify,eligible,consume,&ctx)==HD_REWARD_REFUSED && !ctx.calls);
    setup(HD_CONSUMABLE_CANDY); ctx.known=NULL;
    CHECK(use()==HD_REWARD_NOT_HANDLED && !ctx.calls);
    setup(HD_CONSUMABLE_INVALID);
    CHECK(use()==HD_REWARD_REFUSED && !ctx.calls);
    setup(HD_CONSUMABLE_FIREWORK); F_SET(&people[0],PANSIC); F_SET(&people[2],PBLIND);
    CHECK(use()==HD_REWARD_USED && ctx.calls==1 && !item.shotscur);
    CHECK(strstr(messages[0],"\033[1;35m") && strstr(messages[0],"\033[0m"));
    CHECK(strstr(messages[1],"sparkling stars") && !strchr(messages[1],27));
    CHECK(strstr(messages[2],"crackle") && !strchr(messages[2],27));
    CHECK(people[0].hpcur==20 && people[1].hpcur==95 && people[2].hpcur==100);
    for(i=0;i<8;i++) {
        CHECK(people[i].mpcur==5 && people[i].gold==17 && people[i].experience==23);
        CHECK(prints[i]==(i<3?1u:0u));
    }
    CHECK(use()==HD_REWARD_REFUSED && ctx.calls==1);
    printf("%u native consumable preview checks passed\n",checks);
    return 0;
}
