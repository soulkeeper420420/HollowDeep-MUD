/* Test actual staged help handler, with synthetic personal state only. */
#include "mstruct.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
extern int hd_firststeps(creature *,cmd *);
static creature p;
static object item;
static etag enemy;
static char output[8192];
static unsigned checks;
#define CHECK(c) do { ++checks; if (!(c)) { fprintf(stderr,"First Steps failure %d: %s\n%s",__LINE__,#c,output); exit(1); } } while(0)
#define HAS(s) CHECK(strstr(output,s)!=NULL)
#define LACKS(s) CHECK(strstr(output,s)==NULL)
void print(int fd,const char *fmt,...)
{
    va_list ap;
    size_t n=strlen(output);
    int written;
    if (fd!=p.fd) abort();
    va_start(ap,fmt); written=vsnprintf(output+n,sizeof output-n,fmt,ap); va_end(ap);
    if (written<0 || (size_t)written>=sizeof output-n) abort();
}
static void run_raw(const cmd *input)
{
    creature before; object saved; etag old;
    cmd copy,prior;
    memcpy(&before,&p,sizeof p); memcpy(&saved,&item,sizeof item); memcpy(&old,&enemy,sizeof enemy);
    memcpy(&copy,input,sizeof copy); memcpy(&prior,input,sizeof prior);
    output[0]=0; hd_firststeps(&p,&copy);
    CHECK(!memcmp(&before,&p,sizeof p)); CHECK(!memcmp(&saved,&item,sizeof item));
    CHECK(!memcmp(&old,&enemy,sizeof enemy)); CHECK(!memcmp(&prior,&copy,sizeof copy));
    LACKS("PRIVATEITEM"); LACKS("PRIVATEPASSWORD"); LACKS("PRIVATEPLAYER");
}
static void run(const char *line)
{
    cmd c; memset(&c,0,sizeof c); strcpy(c.fullstr,line); run_raw(&c);
}
int main(void)
{
    cmd longcmd;
    p.type=PLAYER; p.fd=3; p.class=FIGHTER; p.level=1; p.hpcur=p.hpmax=20; p.mpcur=p.mpmax=5;
    strcpy(p.name,"PRIVATEPLAYER"); strcpy(p.password,"PRIVATEPASSWORD"); strcpy(item.name,"PRIVATEITEM");
    run("firststeps"); HAS("YOUR FIRST STEPS | Level 1"); HAS("HP 20/20 | MP 5/5");
    HAS("No wielded item"); HAS("huntguide"); HAS("hclass progress"); HAS("Guidance only");
    LACKS("Low HP");
    for (int cls=ASSASSIN;cls<=MONK;cls++) {
        p.class=cls; run("firststeps gear");
        if (cls==MONK) { HAS("bare-handed combat is normal"); LACKS("No wielded item"); }
        else { HAS("No wielded item"); LACKS("Monk:"); }
    }
    p.ready[HELD-1]=&item; run("firststeps gear"); LACKS("bare-handed");
    p.ready[HELD-1]=NULL; p.class=FIGHTER; p.ready[WIELD-1]=&item;
    item.wearflag=WIELD; item.shotscur=5; run("firststeps gear"); HAS("Wielded slot occupied");
    item.shotscur=0; run("firststeps gear"); HAS("spent or broken");
    item.wearflag=BODY; run("firststeps gear"); HAS("unusual equipment");
    p.ready[WIELD-1]=NULL;
    p.hpcur=11; run("firststeps combat"); LACKS("Low HP"); HAS("help flee"); HAS("may drop your wielded weapon");
    p.hpcur=10; p.mpcur=0; run("firststeps combat"); HAS("Low HP"); HAS("No mana"); HAS("loot corpses");
    p.hpcur=0; run("firststeps combat"); HAS("No HP"); LACKS("Low HP");
    p.hpcur=-1; run("firststeps"); HAS("state unusual"); LACKS("HP -1");
    p.hpcur=21; run("firststeps"); HAS("state unusual");
    p.hpcur=20; p.mpmax=0; run("firststeps"); LACKS("No mana"); HAS("MP 0/0");
    F_SET(&p,PPOISN); F_SET(&p,PBLIND); p.first_enm=&enemy;
    run("firststeps combat"); HAS("Poisoned"); HAS("Blinded"); HAS("Enemy list not empty");
    F_CLR(&p,PPOISN); F_CLR(&p,PBLIND); p.first_enm=NULL;
    run("firststeps magic"); HAS("If you learn Burn"); LACKS("flags include Vigor"); LACKS("flags include Burn");
    S_SET(&p,SVIGOR); S_SET(&p,SBURNS); run("firststeps magic"); HAS("flags include Vigor"); HAS("flags include Burn");
    HAS("always name an enemy"); HAS("do not guarantee");
    run("firststeps PROGRESS"); HAS("hclass progress"); HAS("actual XP"); HAS("save before quit");
    run("firststeps party"); HAS("report shares your status"); HAS("RSVP does not join a party"); HAS("hparty readycheck");
    run("firststeps PRIVATEPLAYER"); HAS("Use firststeps"); LACKS("YOUR FIRST STEPS");
    run("firststeps gear extra"); HAS("Use firststeps");
    memset(&longcmd,'x',sizeof longcmd); run_raw(&longcmd); HAS("Use firststeps");
    p.type=MONSTER; run("firststeps"); CHECK(!output[0]);
    p.type=PLAYER; p.fd=PMAX; run("firststeps"); CHECK(!output[0]);
    p.fd=3; p.level=0; run("firststeps"); CHECK(!output[0]);
    p.level=1; F_SET(&p,PALIAS); run("firststeps"); CHECK(!output[0]);
    printf("Native First Steps checks: %u passed\n",checks);
    return 0;
}
