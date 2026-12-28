#include "mstruct.h"
#include <stdio.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>
extern int skills(creature *,cmd *);
static creature p;
static char output[4096];
static unsigned checks;
#define CHECK(x) do {++checks;if(!(x)){fprintf(stderr,"Skillmaster failure %d: %s\n%s",__LINE__,#x,output);exit(1);}}while(0)
#define HAS(x) CHECK(strstr(output,x)!=NULL)
#define LACKS(x) CHECK(strstr(output,x)==NULL)
void print(int fd,const char *fmt,...)
{
    va_list ap;
    size_t n=strlen(output);
    int wrote;
    CHECK(fd==p.fd);
    va_start(ap,fmt); wrote=vsnprintf(output+n,sizeof output-n,fmt,ap); va_end(ap);
    CHECK(wrote>=0 && (size_t)wrote < sizeof output-n);
}
static void run(const char *line)
{
    creature prior;
    cmd c,before;
    memcpy(&prior,&p,sizeof p);
    memset(&c,0,sizeof c);
    CHECK(strlen(line)<sizeof c.fullstr); strcpy(c.fullstr,line);
    memcpy(&before,&c,sizeof c);
    output[0]=0; skills(&p,&c);
    CHECK(memcmp(&p,&prior,sizeof p)==0);
    CHECK(memcmp(&c,&before,sizeof c)==0);
}
int main(void)
{
    p.type=PLAYER; p.fd=9; p.class=FIGHTER; p.race=HUMAN; p.level=1; p.gold=0;
    run("skillmaster"); HAS("SKILLMASTER - PREVIEW ONLY"); HAS("Darkvision: level 5, 3 points, 30000 gold.");
    HAS("Points balance unavailable"); HAS("No lesson, quote, deduction or visibility change");
    LACKS("Your current level"); run("skills trainer"); HAS("PREVIEW ONLY");
    run("skills trainer darkvision"); HAS("below the proposed minimum"); HAS("gold is short");
    HAS("Does not overcome blindness");
    run("skillmaster darkvision"); HAS("below the proposed minimum");
    p.level=5; p.gold=30000;
    run("skills trainer darkvision"); HAS("level meets"); HAS("gold meets"); HAS("not enabled");
    p.race=ELF; run("skills trainer darkvision"); HAS("Your race already has native sight");
    p.race=DWARF; run("skillmaster darkvision"); HAS("Your race already has native sight");
    p.race=HUMAN; p.class=CARETAKER; run("skills trainer darkvision"); HAS("Native staff sight");
    p.class=DM; run("skills trainer darkvision"); HAS("Native staff sight");
    p.class=FIGHTER; p.gold=-1; run("skills trainer darkvision"); HAS("cannot be safely compared");
    p.gold=29999; run("skills trainer darkvision"); HAS("gold is short");
    run("skills learn darkvision"); HAS("purchasing is not enabled"); LACKS("PREVIEW ONLY");
    run("skills confirm any"); HAS("No changes made");
    run("skills cancel"); HAS("No changes made");
    run("skills trainer Anotherplayer"); HAS("Use skillmaster"); LACKS("PREVIEW ONLY");
    run("skillmaster darkvision other"); HAS("Use skillmaster"); LACKS("PREVIEW ONLY");
    run("skills learn darkvision other"); HAS("No changes made");
    run("skillmaster confirm"); HAS("Use skillmaster"); LACKS("PREVIEW ONLY");
    run("skills"); HAS("YOUR AVAILABLE SKILLS"); HAS("Skillmaster preview: skills trainer");
    run("skills all"); HAS("ALL NATIVE SKILLS"); LACKS("SKILLMASTER - PREVIEW ONLY");
    run("daily"); HAS("YOUR NATIVE DAILY USES");
    run("cooldowns"); HAS("YOUR NATIVE COOLDOWNS");
    p.type=MONSTER; run("skillmaster"); CHECK(!output[0]);
    p.type=PLAYER; p.fd=PMAX; run("skillmaster"); CHECK(!output[0]);
    p.fd=9; p.level=0; run("skillmaster"); CHECK(!output[0]);
    p.level=61; run("skillmaster"); CHECK(!output[0]);
    printf("Skillmaster native preview: %u checks passed\n",checks);
    return 0;
}
