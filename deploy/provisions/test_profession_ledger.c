#include "../treasure-transactions/hdtr4_core.inc"
#include "provision_ledger.inc"
#include "profession_ledger.inc"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>

static void step(hdtr4_book *book,hd_provision_state *p,char cur[65],char prof[65],unsigned action)
{
    char next[65],skill[65];hdtr4_book saved;
    assert(action==HD_PROFESSION_COOK?hd_provision_pack(p):hd_provision_gather(p));
    assert(hd_provision_encode(p,next));
    assert(hd_profession_next(cur,next,prof,action,skill));
    assert(!hd_profession_cas(book,cur,next,prof,skill,action));
    saved=*book;assert(hd_profession_cas(book,cur,next,prof,skill,action)==1&&!memcmp(&saved,book,sizeof saved));
    assert(hd_profession_get(book,prof)==1&&!strcmp(prof,skill));
    memcpy(cur,next,65);
}
static void tick(hdtr4_book *book,hd_provision_state *p,char cur[65])
{
    char next[65];assert(hd_provision_advance(p,180)&&hd_provision_encode(p,next));
    assert(!hd_provision_ledger_cas(book,cur,next));memcpy(cur,next,65);
}
int main(void)
{
    hdtr4_book book={0},saved,full={0},decoded;hd_provision_state s,before;
    hd_profession_state p,wrong;char cur[65],next[65],prof[65]="",skill[65],bad[65],other[65];
    char id[33],digest[65];unsigned i;unsigned char *wire;const unsigned char *legacy;size_t n,len;
    assert(hd_profession_level(0)==1&&hd_profession_level(4)==1&&hd_profession_level(5)==2);
    assert(hd_profession_level(14)==2&&hd_profession_level(15)==3&&hd_profession_level(224)==9&&hd_profession_level(225)==10);
    assert(hd_profession_next_threshold(1)==5&&hd_profession_next_threshold(9)==225&&!hd_profession_next_threshold(10));
    hd_provision_init(&s);assert(hd_provision_encode(&s,cur)&&!hd_provision_ledger_cas(&book,"",cur));
    assert(hd_profession_get(&book,prof)==0&&!prof[0]);
    before=s;assert(hd_provision_gather(&before)&&hd_provision_encode(&before,next));
    assert(hd_profession_next(cur,next,"",HD_PROFESSION_FISH,skill));
    saved=book;
    assert(hd_profession_cas(&book,cur,next,"",skill,HD_PROFESSION_COOK)<0&&!memcmp(&book,&saved,sizeof book));
    assert(hd_profession_next(cur,next,"",HD_PROFESSION_FORAGE,other)&&strcmp(skill,other));
    assert(!hd_profession_cas(&book,cur,next,"",skill,HD_PROFESSION_FISH));
    assert(hd_profession_cas(&book,cur,next,"",skill,HD_PROFESSION_FISH)==1);
    assert(hd_profession_decode(skill,&p)&&p.count[0]==1&&!p.count[1]&&!p.count[2]);
    s=before;memcpy(cur,next,65);memcpy(prof,skill,65);
    for(i=1;i<5;++i){tick(&book,&s,cur);step(&book,&s,cur,prof,HD_PROFESSION_FISH);}
    tick(&book,&s,cur);step(&book,&s,cur,prof,HD_PROFESSION_FORAGE);
    for(i=0;i<15;++i)step(&book,&s,cur,prof,HD_PROFESSION_COOK);
    assert(hd_profession_decode(prof,&p)&&p.count[0]==5&&p.count[1]==1&&p.count[2]==15);
    assert(hd_profession_level(p.count[0])==2&&hd_profession_level(p.count[2])==3);
    assert(p.provision_revision==s.revision);
    /* Timer, ordinary purchase/pack, consume, invalid/forged counters do not award. */
    before=s;assert(hd_provision_advance(&before,30)&&hd_provision_encode(&before,next));
    assert(!hd_profession_next(cur,next,prof,HD_PROFESSION_FISH,skill));
    assert(!hd_provision_ledger_cas(&book,cur,next));
    assert(hd_profession_get(&book,other)==1&&!strcmp(prof,other));s=before;memcpy(cur,next,65);
    before=s;assert(hd_provision_pack(&before)&&hd_provision_encode(&before,next));
    assert(hd_profession_next(cur,next,prof,HD_PROFESSION_COOK,skill));
    wrong=p;++wrong.count[2];++wrong.count[2];wrong.provision_revision=before.revision;
    assert(hd_profession_encode(&wrong,bad));saved=book;
    assert(hd_profession_cas(&book,cur,next,prof,bad,HD_PROFESSION_COOK)<0&&!memcmp(&book,&saved,sizeof book));
    assert(hd_profession_cas(&book,cur,next,"",skill,HD_PROFESSION_COOK)<0&&!memcmp(&book,&saved,sizeof book));
    /* Partial prior provision-only write must not be retroactively awarded. */
    saved=book;assert(!hd_provision_ledger_cas(&saved,cur,next));
    assert(hd_profession_cas(&saved,cur,next,prof,skill,HD_PROFESSION_COOK)<0);
    assert(hd_profession_get(&saved,other)==1&&!strcmp(other,prof));
    memcpy(bad,prof,65);bad[63]='1';wrong=p;assert(!hd_profession_decode(bad,&wrong)&&!memcmp(&p,&wrong,sizeof p));
    /* Full book cannot allocate a new receipt or partly mutate the provision.
       Existing profession receipt can be updated even at capacity. */
    hd_provision_init(&before);assert(hd_provision_encode(&before,other)&&!hd_provision_ledger_cas(&full,"",other));
    for(i=1;i<HDTR4_TREASURE_MAX;++i){snprintf(id,sizeof id,"%032x",i);snprintf(digest,sizeof digest,"%064x",i);assert(!hdtr4_add(&full,id,digest));}
    assert(hd_provision_pack(&before)&&hd_provision_encode(&before,next)&&hd_profession_next(other,next,"",HD_PROFESSION_COOK,skill));
    saved=full;assert(hd_profession_cas(&full,other,next,"",skill,HD_PROFESSION_COOK)<0&&!memcmp(&saved,&full,sizeof full));
    for(i=2;i<HDTR4_TREASURE_MAX;++i){snprintf(id,sizeof id,"%032x",i);snprintf(digest,sizeof digest,"%064x",i);assert(!hdtr4_add(&book,id,digest));}
    step(&book,&s,cur,prof,HD_PROFESSION_COOK);assert(book.count==256);
    wire=malloc(HDTR4_OVERHEAD);assert(wire);
    assert(!hdtr4_encode(NULL,0,&book,wire,HDTR4_OVERHEAD,&n)&&!hdtr4_decode(wire,n,&legacy,&len,&decoded)&&!len&&!memcmp(&book,&decoded,sizeof book));
    assert(hd_profession_get(&decoded,other)==1&&!strcmp(other,prof));
    free(wire);puts("HOLLOWDEEP_PROFESSION_LEDGER_TESTS_OK");return 0;
}
