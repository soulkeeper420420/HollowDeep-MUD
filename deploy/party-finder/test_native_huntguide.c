/* Real staged help command; wholly synthetic character and loaded room. */
#include "mstruct.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>

extern int hd_huntguide(creature *,cmd *);
static creature p;
static room current;
static exit_ entrance, alternate;
static xtag first,second;
static char output[8192];
static unsigned checks;
#define CHECK(c) do { ++checks; if (!(c)) { fprintf(stderr,"Huntguide failure %d: %s\n%s",__LINE__,#c,output); exit(1); } } while (0)
void print(int fd,const char *fmt,...)
{
    va_list ap;
    size_t n=strlen(output);
    int written;
    if(fd!=p.fd) abort();
    va_start(ap,fmt); written=vsnprintf(output+n,sizeof output-n,fmt,ap); va_end(ap);
    if(written<0 || (size_t)written>=sizeof output-n) abort();
}
static void run(const char *line)
{
    creature before;
    room saved;
    exit_ a,b;
    xtag f,s;
    cmd command,original;
    memcpy(&before,&p,sizeof p); memcpy(&saved,&current,sizeof current);
    memcpy(&a,&entrance,sizeof a); memcpy(&b,&alternate,sizeof b);
    memcpy(&f,&first,sizeof f); memcpy(&s,&second,sizeof s);
    memset(&command,0,sizeof command); strcpy(command.fullstr,line); original=command;
    output[0]=0;
    hd_huntguide(&p,&command);
    CHECK(!memcmp(&p,&before,sizeof p) && !memcmp(&current,&saved,sizeof current));
    CHECK(!memcmp(&entrance,&a,sizeof a) && !memcmp(&alternate,&b,sizeof b));
    CHECK(!memcmp(&first,&f,sizeof f) && !memcmp(&second,&s,sizeof s));
    CHECK(!memcmp(&command,&original,sizeof command));
}
#define HAS(s) CHECK(strstr(output,s)!=NULL)
#define LACKS(s) CHECK(strstr(output,s)==NULL)
static void locate(int n,const char *name)
{
    p.rom_num=current.rom_num=n;
    memset(current.name,0,sizeof current.name); strcpy(current.name,name);
}
int main(void)
{
    p.type=PLAYER; p.fd=3; p.class=FIGHTER; p.level=1; p.parent_rom=&current;
    locate(1000,"Oceancrest Memorial Fountain");
    run("huntguide"); HAS("Your level 1"); HAS("Hunting Trail | recommended L1-10");
    HAS("Dunes | recommended L1-5"); HAS("Grain sparrow (#1007)"); LACKS("Piers | recommended");
    LACKS("Marsh | recommended"); LACKS("Ruins | recommended");
    HAS("Documented entrance not verified here"); LACKS("Documented entrance visible here");
    strcpy(entrance.name,"hunttrail"); entrance.room=8920; first.ext=&entrance; current.first_ext=&first;
    run("huntguide here"); HAS("Documented entrance visible here: go hunttrail");
    F_SET(&entrance,XSECRT); run("huntguide here"); HAS("not verified here"); LACKS("entrance visible");
    F_CLR(&entrance,XSECRT); F_SET(&entrance,XINVIS); run("huntguide here"); LACKS("entrance visible");
    F_CLR(&entrance,XINVIS); F_SET(&entrance,XNOSEE); run("huntguide here"); LACKS("entrance visible");
    F_CLR(&entrance,XNOSEE);
    F_SET(&p,PBLIND); run("huntguide here"); HAS("not a verified guide location"); LACKS("entrance visible");
    F_CLR(&p,PBLIND);
    entrance.room=8921; run("huntguide here"); HAS("not verified here"); LACKS("entrance visible");
    entrance.room=8920; alternate=entrance; first.next_tag=&second; second.ext=&alternate;
    run("huntguide here"); HAS("not verified here"); LACKS("entrance visible");
    second.next_tag=&first; run("huntguide here"); LACKS("entrance visible"); second.next_tag=NULL; first.next_tag=NULL;
    p.rom_num=1002; run("huntguide here"); HAS("not a verified guide location"); LACKS("entrance visible");
    locate(1000,"Changed room"); run("huntguide here"); HAS("not a verified guide location");
    locate(8925,"Oceancrest Reef Approach"); p.level=6;
    run("huntguide here"); HAS("Documented location: Oceancrest Reef Approach | recommended L6"); HAS("Reef serpent"); HAS("Area guide: huntguide trail"); LACKS("entrance visible");
    run("huntguide"); HAS("Piers | recommended L2-6"); HAS("Marsh | recommended L5-9"); HAS("Hunting Trail | recommended L1-10"); LACKS("Dunes | recommended");
    HAS("Stone drake"); HAS("Bilge scavenger");
    p.level=10; run("huntguide"); HAS("Ruins | recommended L10-15"); HAS("Hunting Trail | recommended L1-10"); LACKS("Marsh | recommended");
    p.level=15; run("huntguide"); HAS("Ruins | recommended L10-15"); LACKS("Hunting Trail | recommended");
    p.level=16; run("huntguide"); HAS("No listed Oceancrest district matches your level"); LACKS("Ruins | recommended");
    run("huntguide all"); HAS("north x6"); HAS("north, northeast x2"); HAS("south x7"); HAS("west x3");
    run("huntguide ruins"); HAS("Tempest Crown"); HAS("Below your current level"); HAS("go deeper");
    p.level=2; run("huntguide ruins"); HAS("Above your current level"); HAS("L10 Old Breakwater");
    run("huntguide Piers"); HAS("L2 Netmakers Landing - Dock weasel [your level] (#8955)");
    run("huntguide trail"); HAS("East: harder | West: easier"); HAS("Oceancrest Sandy Cove");
    run("huntguide streets"); HAS("Grain sparrow"); HAS("Briar lurker"); HAS("Gilt pickpocket");
    locate(1007,"Main Street"); run("huntguide here"); HAS("Documented location: Main Street"); HAS("not a live spawn report");
    run("huntguide 1000"); HAS("Use huntguide"); LACKS("OCEANCREST HUNTING GUIDE");
    run("huntguide here extra"); HAS("Use huntguide");
    p.parent_rom=NULL; run("huntguide here"); HAS("not a verified guide location");
    p.type=MONSTER; run("huntguide"); CHECK(!output[0]);
    p.type=PLAYER; F_SET(&p,PALIAS); run("huntguide"); CHECK(!output[0]);
    printf("Native huntguide checks: %u passed\n",checks);
    return 0;
}
