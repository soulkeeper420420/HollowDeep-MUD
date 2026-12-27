/* Actual staged hollowdeep_game.c linked with synthetic channel handlers.
 * No network, game save or world file. */
#include "mstruct.h"
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <stdarg.h>

extern int hd_showid(creature *, cmd *);
static creature player;
static room location;
static object sword, copy, armor, wand;
static otag first, second;
static int calls, gate, deny, channel;
static char delivered[256], response[512];
static unsigned checks;
#define CHECK(c) do { ++checks; if (!(c)) { fprintf(stderr,"ShowID failure %d: %s\n",__LINE__,#c); return 1; } } while (0)
void print(int fd,const char *fmt,...)
{
    va_list ap;
    (void)fd;
    va_start(ap,fmt);
    vsnprintf(response,sizeof(response),fmt,ap);
    va_end(ap);
}
int hd_staff_blocks_command(creature *p,int number)
{
    if (p != &player) abort();
    gate = number;
    return deny;
}
static int deliver(creature *p,cmd *c,int number)
{
    if (p != &player || strnlen(c->fullstr,sizeof(c->fullstr)) == sizeof(c->fullstr)) abort();
    ++calls;
    channel = number;
    strcpy(delivered,c->fullstr);
    return 0;
}
int say(creature *p,cmd *c) { return deliver(p,c,4); }
int broadsend(creature *p,cmd *c) { return deliver(p,c,59); }
int gtalk(creature *p,cmd *c) { return deliver(p,c,57); }

static void run(const char *line)
{
    cmd c;
    memset(&c,0,sizeof(c));
    strcpy(c.fullstr,line);
    calls = channel = gate = 0;
    delivered[0] = response[0] = 0;
    hd_showid(&player,&c);
}
static void init(object *o,const char *name,const char *key,int type)
{
    memset(o,0,sizeof(*o));
    strcpy(o->name,name); strcpy(o->key[0],key);
    o->type = type; o->value = 250; o->weight = 5;
    o->shotscur = 8; o->shotsmax = 10;
}
int main(void)
{
    player.type = PLAYER;
    player.parent_rom = &location;
    init(&sword,"amber blade","blade",SHARP);
    sword.ndice=2; sword.sdice=6; sword.pdice=1; sword.adjustment=2;
    sword.wearflag=WIELD;
    F_SET(&sword,OENCHA);
    init(&copy,"silver blade","blade",SHARP);
    copy.ndice=3; copy.sdice=4; copy.pdice=2;
    init(&armor,"bronze mail","mail",ARMOR);
    armor.armor=7; armor.wearflag=BODY;
    init(&wand,"oak wand","wand",WAND);
    first.obj=&sword; first.next_tag=&second; second.obj=&copy;
    player.first_obj=&first;
    player.ready[0]=&armor;
    player.ready[1]=&wand;
    run("showid say blade");
    CHECK(calls==1 && gate==4 && channel==4 && strstr(delivered,"say [ID] amber blade"));
    CHECK(strstr(delivered,"[+2]") && strstr(delivered,"8/10") && strstr(delivered,"2d6+1 dmg") &&
          strstr(delivered,"250 gold") && strstr(delivered,"5 lb") && strstr(delivered,"Enchanted"));
    run("showid broadcast blade 2");
    CHECK(calls==1 && gate==59 && channel==59 && strstr(delivered,"broadcast [ID] silver blade") &&
          strstr(delivered,"3d4+2 dmg"));
    run("showid mail gtalk");
    CHECK(calls==1 && gate==57 && channel==57 && strstr(delivered,"gtalk [ID] bronze mail") && strstr(delivered,"7 AC"));
    run("showid blade 2 group");
    CHECK(calls==1 && channel==57 && strstr(delivered,"silver blade"));
    run("showid say wand"); CHECK(calls==1 && strstr(delivered,"8/10 uses"));
    run("showid say unknown"); CHECK(calls==0 && strstr(response,"visible item"));
    run("showid say blade 3"); CHECK(calls==0 && strstr(response,"visible item"));
    run("showid say blade 0"); CHECK(calls==0 && gate==0 && strstr(response,"Use showid"));
    run("showid say blade -1"); CHECK(calls==0 && gate==0);
    run("showid say blade 99999999999999999999"); CHECK(calls==0 && gate==0);
    run("showid say blade 1 extra"); CHECK(calls==0 && gate==0);
    run("showid tell blade"); CHECK(calls==0 && gate==0);
    run("showid blade"); CHECK(calls==0 && gate==0);
    deny=1;
    run("showid say blade"); CHECK(calls==0 && gate==4);
    run("showid broadcast blade"); CHECK(calls==0 && gate==59);
    run("showid gtalk blade"); CHECK(calls==0 && gate==57);
    deny=0;
    F_SET(&player,PBLIND);
    run("showid say blade"); CHECK(calls==0 && strstr(response,"blind"));
    F_CLR(&player,PBLIND);
    F_SET(&sword,OINVIS);
    run("showid say blade"); CHECK(calls==1 && strstr(delivered,"silver blade") && !strstr(delivered,"amber blade"));
    F_SET(&player,PDINVI);
    run("showid say blade"); CHECK(calls==1 && strstr(delivered,"amber blade") && strstr(delivered,"Invisible"));
    F_CLR(&sword,OINVIS);
    strcpy(sword.name,"unsafe\nname\033[\"%");
    run("showid say blade"); CHECK(calls==1 && !strchr(delivered,'\n') && !strchr(delivered,'\033') && !strchr(delivered,'"') && strchr(delivered,'%'));
    strcpy(sword.name,"modem++escape");
    run("showid broadcast blade"); CHECK(calls==0 && strstr(response,"safely shared"));
    memset(sword.name,'x',sizeof(sword.name));
    run("showid say blade"); CHECK(calls==0);
    strcpy(sword.name,"amber blade");
    /* Neither showing a card nor rejecting one changes the item or ownership. */
    CHECK(first.obj==&sword && first.next_tag==&second && player.ready[0]==&armor && sword.shotscur==8 && player.first_obj==&first);
    printf("Native ShowID: %u checks passed\n",checks);
    return 0;
}
