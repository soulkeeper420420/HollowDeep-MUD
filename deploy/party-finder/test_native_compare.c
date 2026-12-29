/* Actual staged comparison adapter with synthetic owned gear only. */
#include "mstruct.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>

extern int hd_compare(creature *,cmd *);
static creature p;
static room location;
static object a,b,c,d,rings[8],invisible,other;
static otag first,second,third;
static char output[8192];
static unsigned checks;
#define CHECK(test) do { ++checks; if (!(test)) { fprintf(stderr,"Compare failure %d: %s\n%s",__LINE__,#test,output); exit(1); } } while (0)
void print(int fd,const char *format,...)
{
    va_list ap;
    int n;
    size_t used=strlen(output);
    if (fd != p.fd) abort();
    va_start(ap,format);
    n=vsnprintf(output+used,sizeof output-used,format,ap);
    va_end(ap);
    if(n<0 || (size_t)n>=sizeof output-used) abort();
}
static void set(object *o,const char *name,const char *keyword,int type,int slot,int protection,int modifier)
{
    memset(o,0,sizeof *o);
    strcpy(o->name,name); strcpy(o->key[0],keyword);
    o->type=type; o->wearflag=slot; o->armor=protection; o->adjustment=modifier;
    o->weight=5; o->shotscur=10; o->shotsmax=20;
}
static void run(const char *line)
{
    creature before;
    object all[]={a,b,c,d,rings[0],rings[1],rings[2],rings[3],rings[4],rings[5],rings[6],rings[7],invisible,other};
    cmd command, saved;
    otag f=first,s=second,t=third;
    memcpy(&before,&p,sizeof p);
    memset(&command,0,sizeof command);
    strcpy(command.fullstr,line); saved=command;
    output[0]=0;
    hd_compare(&p,&command);
    CHECK(!memcmp(&p,&before,sizeof p));
    CHECK(!memcmp(&command,&saved,sizeof command));
    CHECK(!memcmp(&first,&f,sizeof f) && !memcmp(&second,&s,sizeof s) && !memcmp(&third,&t,sizeof t));
    CHECK(!memcmp(&a,&all[0],sizeof a) && !memcmp(&b,&all[1],sizeof b));
    CHECK(!memcmp(&c,&all[2],sizeof c) && !memcmp(&d,&all[3],sizeof d));
    CHECK(!memcmp(rings,all+4,sizeof rings));
    CHECK(!memcmp(&invisible,&all[12],sizeof invisible) && !memcmp(&other,&all[13],sizeof other));
}
#define HAS(s) CHECK(strstr(output,s)!=NULL)
#define LACKS(s) CHECK(strstr(output,s)==NULL)

int main(void)
{
    unsigned i;
    p.type=PLAYER; p.fd=3; p.parent_rom=&location;
    set(&a,"silver mail","mail",ARMOR,BODY,8,2);
    set(&b,"dented bronze mail","mail",ARMOR,BODY,3,0);
    set(&c,"sea ring","ring",ARMOR,FINGER,1,1);
    set(&d,"iron blade","blade",SHARP,WIELD,0,1);
    set(&invisible,"hidden mail","hidden",ARMOR,BODY,99,9);
    F_SET(&invisible,OINVIS);
    set(&other,"someone else's mail","other",ARMOR,BODY,100,10);
    first.obj=&a; first.next_tag=&second; second.obj=&c; second.next_tag=&third; third.obj=&d;
    p.first_obj=&first;
    p.ready[BODY-1]=&b;
    d.ndice=2; d.sdice=6; d.pdice=1;
    a.shotscur=15; a.weight=3; a.value=250; b.value=100;
    F_SET(&b,OCURSE);
    run("compare mail");
    HAS("Candidate: silver mail [body]"); HAS("Slot body: dented bronze mail");
    HAS("Change: protection +5 | modifier +2 | weight -2 lb");
    HAS("Condition change: current +5 | maximum +0");
    HAS("Condition percentage change: +25 points"); HAS("Base value change: +150 gold");
    HAS("Equipped item is cursed"); HAS("Raw item stats only"); LACKS("someone else");
    run("compare mail 2"); HAS("Candidate: dented bronze mail"); HAS("already equipped");
    run("compare mail with mail 2"); HAS("Reference: dented bronze mail"); HAS("Base value change: +150 gold"); HAS("No equipment was changed"); LACKS("Slot body:");
    run("compare mail 2 with mail 1"); HAS("Reference: silver mail"); HAS("Base value change: -150 gold");
    run("compare mail with mail"); HAS("two different owned items");
    run("compare mail with ring"); HAS("same equipment slot"); LACKS("Reference:");
    run("compare mail with other"); HAS("visible reference item"); LACKS("someone else");
    run("compare mail with"); HAS("Use compare");
    run("compare mail with mail 0"); HAS("Use compare");
    run("compare mail 1 with mail 2 extra"); HAS("Use compare");
    F_SET(&b,OHIDDN); run("compare mail with mail 2"); HAS("visible reference item"); LACKS("dented bronze mail"); F_CLR(&b,OHIDDN);
    F_SET(&b,OSCENE); run("compare mail"); HAS("occupied (details unavailable)"); LACKS("dented bronze mail"); F_CLR(&b,OSCENE);
    b.value=-1; run("compare mail with mail 2"); HAS("Base value unavailable"); LACKS("Base value change"); b.value=100;
    run("compare mail 3"); HAS("visible item"); LACKS("EQUIPMENT COMPARISON");
    run("compare other"); HAS("visible item");
    p.ready[BODY-1]=NULL; run("compare mail"); HAS("Slot body: empty"); HAS("1 empty matching slot");
    p.ready[BODY-1]=&invisible; run("compare mail"); HAS("occupied (details unavailable)");
    LACKS("hidden mail"); LACKS("99"); LACKS("Change:");
    F_SET(&p,PDINVI); run("compare mail"); HAS("hidden mail"); HAS("protection -91");
    F_CLR(&p,PDINVI); p.ready[BODY-1]=&b;
    run("compare hidden"); HAS("visible item"); LACKS("hidden mail");
    for(i=0;i<8;i++) {
        char name[20]; snprintf(name,sizeof name,"ring %u",i+1);
        set(&rings[i],name,"worn",ARMOR,FINGER,(int)i,0);
        p.ready[FINGER1-1+i]=&rings[i];
    }
    p.ready[FINGER3-1]=NULL;
    run("compare ring"); HAS("Slot finger 1: ring 1"); HAS("Slot finger 3: empty"); HAS("Slot finger 8: ring 8");
    HAS("1 empty matching slot"); LACKS("Slot body");
    c.wearflag=NECK; p.ready[NECK1-1]=&rings[0]; p.ready[NECK2-1]=NULL;
    run("compare ring"); HAS("Slot neck 1: ring 1"); HAS("Slot neck 2: empty"); LACKS("Slot finger");
    c.wearflag=FINGER2; run("compare ring"); HAS("no supported equipment slot");
    c.wearflag=0; run("compare ring"); HAS("no supported equipment slot");
    set(&b,"oak club","club",BLUNT,WIELD,0,-1); b.ndice=1; b.sdice=8; b.pdice=0;
    p.ready[BODY-1]=NULL; p.ready[WIELD-1]=&b;
    run("compare blade"); HAS("Damage dice: 2d6+1"); HAS("Damage dice: 1d8+0");
    HAS("modifier +2"); HAS("Base dice roll: 3 to 13"); HAS("Base roll change: minimum +2 | maximum +5"); HAS("Base roll average: 8.0"); HAS("Base roll average change: +3.5"); LACKS("DPS:");
    run("compare blade with club"); HAS("Reference: oak club"); HAS("Base roll average change: +3.5");
    run("compare club with blade"); HAS("Base roll average change: -3.5");
    d.ndice=0;d.sdice=0;d.pdice=-1;run("compare blade with club"); HAS("Base roll average: -1.0"); HAS("Base roll average change: -5.5");d.ndice=2;d.sdice=6;d.pdice=1;
    d.sdice=0; run("compare blade"); HAS("Base dice roll unavailable"); LACKS("Base roll change:"); d.sdice=6;
    d.shotscur=0; run("compare blade"); HAS("Condition: 0/20 (broken)");
    d.type=WAND; d.wearflag=HELD; d.shotscur=2;
    run("compare blade"); HAS("Uses: 2/20"); HAS("Slot held: empty"); LACKS("Damage dice");
    d.type=127; run("compare blade"); HAS("no supported equipment slot");
    run("compare mail 0"); HAS("Use compare");
    run("compare mail -1"); HAS("Use compare");
    run("compare mail 9999999999999999999999999999999"); HAS("Use compare");
    run("compare mail 1 2"); HAS("Use compare");
    run("compare"); HAS("Use compare");
    F_SET(&p,PBLIND); run("compare mail"); HAS("You're blind!"); LACKS("Candidate:");
    F_CLR(&p,PBLIND); p.type=MONSTER; run("compare mail"); CHECK(!output[0]);
    p.type=PLAYER; F_SET(&p,PALIAS); run("compare mail"); CHECK(!output[0]);
    printf("Native equipment comparison: %u checks passed\n",checks);
    return 0;
}
