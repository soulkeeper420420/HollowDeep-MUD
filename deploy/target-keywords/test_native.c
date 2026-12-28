/* Tests call the real staged find_crt, real has_light, and real global state.
 * No game directories, fake saved players or server credentials. */
#include "mstruct.h"
#include "mextern.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static creature p, q, a, b, c;
static room r, distant;
static ctag pc, qc, ac, bc, cc;
static object lamp;
static unsigned checks;
#define CHECK(x) do { ++checks; if (!(x)) { fprintf(stderr,"keyword failure line %d: %s\n",__LINE__,#x); exit(1); } } while (0)

static void init(crt, type, name, keyword, where)
creature *crt;
int type;
const char *name, *keyword;
room *where;
{
    memset(crt,0,sizeof *crt);
    snprintf(crt->name,sizeof crt->name,"%s",name);
    if (keyword) snprintf(crt->key[0],sizeof crt->key[0],"%s",keyword);
    crt->type = type;
    crt->fd = -1;
    crt->class = type == PLAYER ? FIGHTER : 0;
    crt->level=1; crt->hpcur=crt->hpmax=10;
    crt->race=HUMAN; crt->parent_rom=where; crt->rom_num=where->rom_num;
}
static void setup(void)
{
    memset(&r,0,sizeof r);
    memset(&distant,0,sizeof distant);
    memset(Ply,0,sizeof Ply);
    Time=12;
    r.rom_num=1000; distant.rom_num=1001;
    init(&p,PLAYER,"Testhero",NULL,&r); p.fd=10;
    init(&q,PLAYER,"Testpeer",NULL,&r); q.fd=11;
    Ply[10].ply=&p; Ply[11].ply=&q;
    init(&a,MONSTER,"Barnacle Bill","bill",&r);
    init(&b,MONSTER,"Barnacle Bray","bray",&r);
    init(&c,MONSTER,"barnacle crab","crab",&r);
    pc.crt=&p; pc.next_tag=&qc; qc.crt=&q; qc.next_tag=NULL;
    ac.crt=&a; ac.next_tag=NULL;
    bc.crt=&b; bc.next_tag=NULL;
    cc.crt=&c; cc.next_tag=NULL;
    r.first_ply=&pc; r.first_mon=&ac;
}
static void lookup(creature *actor, ctag *list, const char *name, int ordinal, const creature *expected)
{
    creature before_p=p, before_q=q, before_a=a, before_b=b, before_c=c;
    room before_room=r;
    ctag before_pc=pc,before_qc=qc,before_ac=ac,before_bc=bc,before_cc=cc;
    char query[160];
    CHECK(strlen(name) < sizeof query);
    strcpy(query,name);
    { creature *actual = find_crt(actor,list,query,ordinal);
      if (actual != expected) fprintf(stderr,"query %s ordinal %d actual %s expected %s\n",query,ordinal,actual ? actual->name : "(none)",expected ? expected->name : "(none)");
      CHECK(actual == expected); }
    CHECK(!memcmp(&p,&before_p,sizeof p) && !memcmp(&q,&before_q,sizeof q));
    CHECK(!memcmp(&a,&before_a,sizeof a) && !memcmp(&b,&before_b,sizeof b) && !memcmp(&c,&before_c,sizeof c));
    CHECK(!memcmp(&r,&before_room,sizeof r));
    CHECK(!memcmp(&pc,&before_pc,sizeof pc) && !memcmp(&qc,&before_qc,sizeof qc));
    CHECK(!memcmp(&ac,&before_ac,sizeof ac) && !memcmp(&bc,&before_bc,sizeof bc) && !memcmp(&cc,&before_cc,sizeof cc));
    CHECK(!strcmp(query,name));
}
#define FIND(name,ordinal,expected) lookup(&p,r.first_mon,name,ordinal,expected)
int main(void)
{
    setup();
    FIND("barnacle",1,&a); FIND("BARNACLE",1,&a); FIND("bArNaClE",1,&a); FIND("bar",1,&a);
    FIND("Barnacle",1,&a); FIND("bill",1,&a); FIND("bi",1,&a); FIND("Barnacle Bill",1,&a);
    FIND("b",1,&a); strcpy(a.key[0],"clerk"); FIND("b",1,NULL); strcpy(a.key[0],"bill"); FIND("barnacles",1,NULL); FIND("arnacle",1,NULL); FIND("BILL",1,NULL);
    FIND("barnacle 2",1,NULL); FIND("barnacle",0,NULL); FIND("barnacle",2,NULL); FIND("barnacle",-1,NULL);
    /* Existing case-sensitive old names/keys win, ordered exactly as before,
     * irrespective of where another monster's fallback would have matched. */
    ac.next_tag=&cc;
    FIND("barnacle",1,&c); FIND("barnacle",2,NULL); FIND("Barnacle",1,&a);
    strcpy(a.key[1],"crab"); FIND("crab",1,&a); FIND("crab",2,&c); FIND("crab",3,NULL);
    ac.next_tag=&bc; bc.next_tag=&cc;
    FIND("BARNACLE",1,NULL); FIND("Barnacle",1,&a); FIND("Barnacle",2,&b);
    FIND("bray",1,&b); FIND("barnacle",1,&c); FIND("barnacle",2,NULL);
    /* New ambiguity fails closed; hidden or invisible matches only count
     * if actually visible under established display rules. */
    setup(); ac.next_tag=&bc;
    FIND("barnacle",1,NULL); FIND("barnacle",2,NULL);
    F_SET(&b,MHIDDN); FIND("barnacle",1,&a); F_CLR(&b,MHIDDN);
    F_SET(&b,MINVIS); FIND("barnacle",1,&a);
    F_SET(&p,PDINVI); FIND("barnacle",1,NULL); F_CLR(&p,PDINVI);
    ac.next_tag=NULL; F_SET(&a,MINVIS); FIND("barnacle",1,NULL);
    F_SET(&p,PDINVI); FIND("barnacle",1,&a); F_CLR(&a,MINVIS);
    F_SET(&a,MHIDDN); FIND("barnacle",1,NULL);
    /* Existing hidden exact keyword matches are not changed. */
    FIND("bill",1,&a); F_CLR(&a,MHIDDN);
    a.hpcur=0; FIND("barnacle",1,NULL); FIND("bill",1,&a); a.hpcur=10;
    /* Protect the player's later legacy search from a new fallback. */
    setup(); strcpy(q.name,"Barnacle"); FIND("barnacle",1,NULL);
    lookup(&p,r.first_ply,"Barnacle",1,&q); lookup(&p,r.first_ply,"barnacle",1,NULL);
    strcpy(q.name,"Peer"); strcpy(q.key[0],"barnacle"); FIND("barnacle",1,NULL);
    F_SET(&q,PINVIS); FIND("barnacle",1,&a); F_SET(&p,PDINVI); FIND("barnacle",1,NULL);
    F_CLR(&q,PINVIS); q.class=DM; F_SET(&q,PDMINV); FIND("barnacle",1,&a);
    /* Blindness and room visibility match native display_rom (day/night,
     * own light, another player's light and dark-seeing races). */
    setup(); F_SET(&p,PBLIND); FIND("barnacle",1,NULL); FIND("bill",1,&a); F_CLR(&p,PBLIND);
    F_SET(&r,RDARKR); FIND("barnacle",1,NULL);
    F_SET(&p,PLIGHT); FIND("barnacle",1,&a); F_CLR(&p,PLIGHT);
    F_SET(&q,PLIGHT); FIND("barnacle",1,&a); F_CLR(&q,PLIGHT);
    memset(&lamp,0,sizeof lamp); lamp.type=LIGHTSOURCE; F_SET(&lamp,OLIGHT);
    lamp.shotscur=1; p.ready[0]=&lamp; FIND("barnacle",1,&a);
    lamp.shotscur=0; FIND("barnacle",1,NULL); p.ready[0]=NULL;
    p.race=ELF; FIND("barnacle",1,&a); p.race=DWARF; FIND("barnacle",1,&a);
    p.race=HUMAN; F_CLR(&r,RDARKR); F_SET(&r,RDARKN);
    Time=5; FIND("barnacle",1,NULL); Time=6; FIND("barnacle",1,&a);
    Time=20; FIND("barnacle",1,&a); Time=21; FIND("barnacle",1,NULL);
    Time=-1; FIND("barnacle",1,NULL);
    /* No fallback for DM/caretaker/alias/AI/stale/remote/invalid actors. */
    setup(); p.class=DM; FIND("barnacle",1,NULL); FIND("bill",1,&a);
    p.class=CARETAKER; FIND("barnacle",1,NULL); p.class=FIGHTER;
    F_SET(&p,PALIAS); FIND("barnacle",1,NULL); F_CLR(&p,PALIAS);
    F_SET(&p,PDMINV); FIND("barnacle",1,NULL); F_CLR(&p,PDMINV);
    p.type=MONSTER; FIND("barnacle",1,NULL); FIND("bill",1,&a); p.type=PLAYER;
    p.hpcur=0; FIND("barnacle",1,NULL); p.hpcur=10;
    p.fd=PMAX; FIND("barnacle",1,NULL); p.fd=10;
    Ply[10].ply=&q; FIND("barnacle",1,NULL); Ply[10].ply=&p;
    p.parent_rom=&distant; FIND("barnacle",1,NULL); p.parent_rom=&r;
    p.rom_num=1001; FIND("barnacle",1,NULL); p.rom_num=1000;
    r.first_ply=&qc; FIND("barnacle",1,NULL); r.first_ply=&pc;
    lookup(&p,&bc,"barnacle",1,NULL); lookup(&p,&bc,"bray",1,&b);
    a.parent_rom=&distant; FIND("barnacle",1,NULL); a.parent_rom=&r;
    a.rom_num=1001; FIND("barnacle",1,NULL); a.rom_num=1000;
    ac.crt=NULL; FIND("barnacle",1,NULL); ac.crt=&a;
    /* Bounds: no malformed strings, no single-word names, no substring or
     * secondary word. ASCII prefix policy does not change old EQUAL. */
    strcpy(a.name,"Barnacle"); FIND("barnacle",1,NULL); FIND("Barnacle",1,&a);
    strcpy(a.name,"Barnacle "); FIND("barnacle",1,NULL);
    strcpy(a.name,"Barnacle\tBill"); FIND("barnacle",1,NULL);
    strcpy(a.name,"Barnacle  Bill"); FIND("barnacle",1,&a);
    memset(a.name,'B',sizeof a.name); FIND("bb",1,NULL);
    strcpy(a.name,"Barn-acle Bill"); FIND("barn-",1,&a);
    FIND("barn-acle",1,&a); FIND("Barn-acle",1,&a);
    FIND("barn\t",1,NULL); FIND("barn\001",1,NULL);
    FIND("aaaaaaaaaaaaaaaaaaaaa",1,NULL);
    printf("Native first-word targeting: %u checks passed\n",checks);
    return 0;
}
