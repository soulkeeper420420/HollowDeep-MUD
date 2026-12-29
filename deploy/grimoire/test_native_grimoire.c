#include "mstruct.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
static creature p;
static room here;
static int staff;
static char output[16384];
static unsigned checks;
#define CHECK(x) do{checks++;if(!(x)){fprintf(stderr,"Line %d: %s\n%s",__LINE__,#x,output);exit(1);}}while(0)
#define HAS(x) CHECK(strstr(output,x)!=NULL)
#define NO(x) CHECK(strstr(output,x)==NULL)
void print(int fd,const char *fmt,...){va_list ap;size_t len=strlen(output);int n;if(fd!=p.fd)abort();va_start(ap,fmt);n=vsnprintf(output+len,sizeof output-len,fmt,ap);va_end(ap);if(n<0||(size_t)n>=sizeof output-len)abort();}
static int hd_staff_magic(creature *target){if(target!=&p)abort();return staff;}
struct {char *splstr;int splno;int (*splfn)();} spllist[256]={
 {"hurt",0,NULL},{"rumble",1,NULL},{"burn",2,NULL},{"blister",3,NULL},{"fireball",4,NULL},
 {"harm",5,NULL},{"drain-mana",6,NULL},{"drain-soul",7,NULL},{"shadowbolt",8,NULL},{"mindflare",9,NULL},{"voidburn",10,NULL},{"annihilate",11,NULL},
 {"light",12,NULL},{"heal",13,NULL},{"restore",14,NULL},{"protection",15,NULL},{"bless",16,NULL},
 {"fly",17,NULL},{"invisibility",18,NULL},{"fear",19,NULL},{"stun",20,NULL},{"recall",21,NULL},
 {"track",22,NULL},{"fortify",23,NULL},{"waterwalk",24,NULL},{"sentinel",-1,NULL}
};
struct osp_t ospell[64]={
 {0,WIND,3,1,8,0,1},{1,EARTH,3,1,8,0,1},{2,FIRE,3,1,8,0,1},{3,WATER,3,1,8,0,1},{4,FIRE,7,2,5,0,1},{-1,0,0,0,0,0,0}
};
#include "native_grimoire.inc"
static void run(const char *line){
    cmd c,orig;creature old=p;
    memset(&c,0,sizeof c);strcpy(c.fullstr,line);orig=c;output[0]=0;hd_grimoire(&p,&c);
    CHECK(!memcmp(&p,&old,sizeof p));CHECK(!memcmp(&c,&orig,sizeof c));
}
int main(void){
    p.type=PLAYER;p.fd=3;p.parent_rom=&here;p.mpcur=7;p.mpmax=20;
    S_SET(&p,0);S_SET(&p,2);S_SET(&p,4);S_SET(&p,6);S_SET(&p,12);S_SET(&p,10);
    run("grimoire");HAS("Known spells: 6");HAS("fireball | fire | 7 base MP | mana available");HAS("drain-mana | void | 8 base MP | not enough mana");HAS("light | special");NO("rumble |");NO("harm |");
    run("grimoire fire");HAS("burn | fire");HAS("fireball | fire");NO("hurt |");NO("light |");
    run("grimoire mana");HAS("hurt | wind");HAS("fireball | fire");NO("voidburn |");NO("drain-mana |");NO("light |");
    run("grimoire void");HAS("drain-mana | void");HAS("voidburn | void | 28 base MP");NO("annihilate |");
    run("grimoire find FIRE");HAS("fireball | fire");NO("burn |");
    run("grimoire special");HAS("light | special | see help magic light");NO("fireball |");
    run("grimoire earth");HAS("No known matching spells");
    run("grimoire all 2");HAS("No spells on this page");
    run("grimoire mana 0");HAS("Use grimoire");run("grimoire find");HAS("Use grimoire");run("grimoire all 99");HAS("Use grimoire");
    F_SET(&p,PBLIND);run("grimoire");HAS("blind");F_CLR(&p,PBLIND);
    F_SET(&p,PALIAS);run("grimoire");CHECK(!output[0]);F_CLR(&p,PALIAS);
    staff=1;run("grimoire all");HAS("Known spells: 25");HAS("Page 1/3");run("grimoire all 2");HAS("Page 2/3");run("grimoire all 3");HAS("Page 3/3");
    run("grimoire void");HAS("annihilate | void | 32 base MP");HAS("harm | void | 24 base MP");
    staff=0;ospell[0].mp=-1;run("grimoire");HAS("catalog unavailable");ospell[0].mp=3;
    spllist[1].splno=0;run("grimoire");HAS("catalog unavailable");spllist[1].splno=1;
    p.mpcur=0;run("grimoire mana");HAS("No known matching spells");
    printf("GRIMOIRE_NATIVE_FIXTURE_OK checks=%u\n",checks);return 0;
}
