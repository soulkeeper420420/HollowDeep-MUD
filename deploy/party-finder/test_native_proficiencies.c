#include "mstruct.h"
#include <stdio.h>
#include <stdlib.h>
#include <stdarg.h>
#include <string.h>
#include <limits.h>
extern int hd_proficiencies(creature *,cmd *);
extern int profic(creature *,int);
extern int mprofic(creature *,int);
extern int mod_profic(creature *);
static creature p;
static object weapon;
static char output[4096];
static unsigned checks;
#define CHECK(x) do {++checks;if(!(x)){fprintf(stderr,"proficiencies line %d: %s\n%s",__LINE__,#x,output);exit(1);}}while(0)
#define HAS(x) CHECK(strstr(output,x)!=NULL)
void print(int fd,const char *fmt,...)
{
    va_list args;size_t n=strlen(output);int r;
    CHECK(fd==p.fd);
    va_start(args,fmt);r=vsnprintf(output+n,sizeof output-n,fmt,args);va_end(args);
    CHECK(r>=0 && (size_t)r<sizeof output-n);
}
static void run(const char *text)
{
    creature before;object before_weapon;cmd c,prior;
    memcpy(&before,&p,sizeof p);memcpy(&before_weapon,&weapon,sizeof weapon);
    memset(&c,0,sizeof c);CHECK(strlen(text)<sizeof c.fullstr);strcpy(c.fullstr,text);
    memcpy(&prior,&c,sizeof c);output[0]=0;hd_proficiencies(&p,&c);
    CHECK(!memcmp(&p,&before,sizeof p)&&!memcmp(&weapon,&before_weapon,sizeof weapon));
    CHECK(!memcmp(&c,&prior,sizeof c));
}
static void expected(const char *name,long raw,int percent,int active)
{
    char expected[128];
    snprintf(expected,sizeof expected,"%-7s %ld points | %d%%%s",name,raw,percent,active?" *":"");
    HAS(expected);
}
int main(void)
{
    static const char *names[]={"Sharp","Thrust","Blunt","Pole","Missile"};
    static const char *realms[]={"Earth","Wind","Fire","Water"};
    static const long totals[]={0,1,767,768,1024,1800,25000,50000,167000,695000,2344760,10000000,200000000};
    unsigned i,j,k;int c;
    p.type=PLAYER;p.fd=9;p.class=FIGHTER;p.level=1;
    run("prof");HAS("YOUR COMBAT PROFICIENCIES");HAS("Blunt   0 points | 0% *");
#ifdef HD_PROFICIENCY_VOID
    HAS("Void    0 points | 0%");
    p.carry[7]=0x4151;p.carry[8]=0;p.carry[9]=1024;
    run("prof");HAS("Void    1024 points | 10%");
#else
    HAS("Void: not available");
#endif
    p.proficiency[0]=1024;p.ready[WIELD-1]=&weapon;weapon.type=SHARP;
    run("proficiencies");HAS("Sharp   1024 points | 20% *");HAS("accuracy bonus: +1");
    for(c=ASSASSIN;c<=DM;c++)for(j=0;j<sizeof totals/sizeof totals[0];j++) {
        p.class=(char)c;weapon.type=(char)(j%5);
        for(i=0;i<5;i++)p.proficiency[i]=totals[(j+i)%(sizeof totals/sizeof totals[0])];
        for(i=0;i<4;i++)p.realm[i]=totals[(j+i+5)%(sizeof totals/sizeof totals[0])];
        run("proficiencies");
        for(k=0;k<5;k++)expected(names[k],p.proficiency[k],profic(&p,k),k==(unsigned)weapon.type);
        for(k=0;k<4;k++)expected(realms[k],p.realm[k],mprofic(&p,k+1),0);
        {char text[64];snprintf(text,sizeof text,"accuracy bonus: +%d",mod_profic(&p));HAS(text);}
    }
    p.class=FIGHTER;p.proficiency[SHARP]=-1;p.realm[0]=LONG_MAX;weapon.type=SHARP;
    run("prof");HAS("Sharp   -1 points | % unavailable");HAS("Active accuracy bonus unavailable");HAS("% unavailable");
    p.proficiency[SHARP]=200000001L;run("prof");HAS("200000001 points | % unavailable");
    p.proficiency[SHARP]=1;weapon.type=ARMOR;run("prof");HAS("Active style: Blunt");
    weapon.type=-1;run("prof");HAS("Active accuracy bonus unavailable");
    run("prof AnotherPlayer");HAS("Usage:");CHECK(!strstr(output,"YOUR COMBAT"));
    run("proficiencies all other");HAS("Usage:");
    run("PROF");HAS("YOUR COMBAT");
    p.class=0;run("prof");HAS("unavailable for this class");
    p.type=MONSTER;run("prof");CHECK(!output[0]);
    p.type=PLAYER;p.fd=PMAX;run("prof");CHECK(!output[0]);
    printf("Native proficiency view: %u checks passed\n",checks);
    return 0;
}
