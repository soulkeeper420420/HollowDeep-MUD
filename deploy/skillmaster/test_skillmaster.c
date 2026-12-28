#include "skillmaster.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned checks;
#define CHECK(x) do { ++checks; if (!(x)) { fprintf(stderr,"Failure line %d: %s\n",__LINE__,#x); exit(1); } } while (0)

static uint32_t points(hdsm_ledger s)
{
    uint32_t p = UINT32_MAX;
    CHECK(hdsm_points(&s, &p) == HDSM_OK);
    return p;
}
static int eq(hdsm_ledger a, hdsm_ledger b)
{
    return a.life == b.life && a.highest_level == b.highest_level &&
        a.learned == b.learned;
}
static void roundtrip(hdsm_ledger s)
{
    uint8_t wire[HDSM_WIRE_SIZE];
    hdsm_ledger decoded = {0,0,0};
    CHECK(hdsm_encode(&s,wire,sizeof wire)==HDSM_OK);
    CHECK(hdsm_decode(wire,sizeof wire,&decoded)==HDSM_OK);
    CHECK(eq(s,decoded));
}
static void rejected(hdsm_ledger s, hdsm_context c, int expected)
{
    hdsm_quote q, oldq;
    hdsm_purchase p, oldp;
    memset(&q,0x34,sizeof q);
    memcpy(&oldq,&q,sizeof q);
    memset(&p,0x53,sizeof p);
    memcpy(&oldp,&p,sizeof p);
    CHECK(hdsm_quote_darkvision(&s,&c,&q)==expected);
    CHECK(memcmp(&q,&oldq,sizeof q)==0);
    CHECK(hdsm_stage_darkvision(&s,&c,&q,&p)==expected);
    CHECK(memcmp(&p,&oldp,sizeof p)==0);
}
static void stale(hdsm_ledger s, hdsm_context c, hdsm_quote q)
{
    hdsm_purchase p, old;
    memset(&p,0x55,sizeof p); memcpy(&old,&p,sizeof p);
    CHECK(hdsm_stage_darkvision(&s,&c,&q,&p)==HDSM_STALE);
    CHECK(memcmp(&p,&old,sizeof p)==0);
}
int main(void)
{
    hdsm_ledger s={0,1,0}, out={123,12,0}, prior, decoded;
    hdsm_context c={0,5,30000,1,1,1,0,0}, test;
    hdsm_quote q, changed;
    hdsm_purchase p;
    uint8_t wire[HDSM_WIRE_SIZE], damaged[HDSM_WIRE_SIZE], original[HDSM_WIRE_SIZE];
    uint32_t l, floor, life, expected, point_out;
    unsigned i;
    CHECK(hdsm_initialize(0,0,1,&out)==HDSM_UNVERIFIED);
    CHECK(out.life==123 && out.highest_level==12);
    CHECK(hdsm_initialize(1,0,0,&out)==HDSM_INVALID);
    CHECK(hdsm_initialize(1,HDSM_MAX_LIVES+1,1,&out)==HDSM_INVALID);
    CHECK(hdsm_initialize(1,0,1,&s)==HDSM_OK);
    CHECK(points(s)==0);
    for (l=1;l<HDSM_LEVEL_CAP;l++) {
        CHECK(hdsm_after_training(&s,1,0,l,l+1,&s)==HDSM_OK);
        CHECK(points(s)==l);
        roundtrip(s);
        /* Relevel after death without another first-time point. */
        for (floor=1;floor<=l;floor++) {
            CHECK(hdsm_after_training(&s,1,0,floor,floor+1,&out)==HDSM_OK);
            CHECK(eq(out,s));
            CHECK(points(out)==l);
        }
    }
    prior=s;
    CHECK(hdsm_after_training(&s,1,0,60,61,&s)==HDSM_INVALID);
    CHECK(hdsm_after_remort(&s,0,0,60,1,1,&s)==HDSM_UNVERIFIED);
    CHECK(eq(prior,s));
    CHECK(hdsm_after_remort(&s,1,0,60,1,1,&s)==HDSM_OK);
    CHECK(points(s)==59 && s.life==1 && s.highest_level==1);
    CHECK(hdsm_after_remort(&s,1,0,60,1,1,&out)==HDSM_STALE);
    CHECK(hdsm_after_training(&s,1,0,1,2,&out)==HDSM_STALE);
    CHECK(hdsm_after_training(&s,1,1,2,3,&out)==HDSM_STALE);
    CHECK(hdsm_after_training(&s,0,1,1,2,&out)==HDSM_UNVERIFIED);
    CHECK(hdsm_after_training(&s,1,1,1,3,&out)==HDSM_INVALID);
    for (life=0;life<=12;life++) for (l=1;l<=60;l++) {
        CHECK(hdsm_initialize(1,life,l,&out)==HDSM_OK);
        expected=life*59 + l-1;
        CHECK(points(out)==expected);
        roundtrip(out);
    }
    CHECK(hdsm_initialize(1,HDSM_MAX_LIVES,60,&out)==HDSM_OK);
    CHECK(points(out)==HDSM_MAX_LIVES*59u+59u);
    CHECK(hdsm_after_remort(&out,1,HDSM_MAX_LIVES,60,HDSM_MAX_LIVES+1,1,&s)==HDSM_INVALID);

    /* Proposal: permanent self-only darkvision, no double payment. */
    CHECK(hdsm_initialize(1,0,5,&s)==HDSM_OK);
    CHECK(points(s)==4);
    test=c; test.level=4; rejected(s,test,HDSM_LEVEL_REQUIRED);
    test=c; test.gold=29999; rejected(s,test,HDSM_GOLD_REQUIRED);
    test=c; test.gold=-1; rejected(s,test,HDSM_INVALID);
    test=c; test.gold=INT64_MAX; rejected(s,test,HDSM_INVALID);
    test=c; test.innate_darkvision=1; rejected(s,test,HDSM_INNATE);
    test=c; test.at_trainer=0; rejected(s,test,HDSM_NOT_TRAINER);
    test=c; test.fighting=1; rejected(s,test,HDSM_IN_COMBAT);
    test=c; test.ordinary_player=0; rejected(s,test,HDSM_NOT_PLAYER);
    test=c; test.verified=0; rejected(s,test,HDSM_UNVERIFIED);
    test=c; test.verified=2; rejected(s,test,HDSM_INVALID);
    test=c; test.life=1; rejected(s,test,HDSM_STALE);
    test=c; test.level=6; rejected(s,test,HDSM_STALE);
    CHECK(hdsm_quote_darkvision(&s,&c,&q)==HDSM_OK);
    test=c; test.gold=30001; stale(s,test,q);
    changed=q; changed.ledger.highest_level=6; stale(s,c,changed);
    changed=q; changed.context.level=6; stale(s,c,changed);
    prior=s;
    CHECK(hdsm_stage_darkvision(&s,&c,&q,&p)==HDSM_OK);
    CHECK(eq(s,prior) && c.gold==30000);
    CHECK(points(p.ledger)==1 && p.gold==0);
    CHECK(hdsm_learned_darkvision(&p.ledger,0));
    CHECK(!hdsm_learned_darkvision(&p.ledger,1));
    CHECK(!hdsm_learned_darkvision(&p.ledger,2));
    CHECK(!hdsm_learned_darkvision(&s,0));
    /* If storage rejects, original remains eligible: no charge in memory. */
    CHECK(hdsm_stage_darkvision(&s,&c,&q,&p)==HDSM_OK);
    /* A confirmed durable snapshot cannot be purchased again. */
    s=p.ledger; c.gold=p.gold;
    rejected(s,c,HDSM_ALREADY_LEARNED);
    c.gold=100000; rejected(s,c,HDSM_ALREADY_LEARNED);
    roundtrip(s);
    CHECK(hdsm_encode(&s,wire,sizeof wire)==HDSM_OK);
    CHECK(wire[4]==1 && wire[12]==5 && wire[13]==1);
    CHECK(hdsm_decode(wire,sizeof wire,&decoded)==HDSM_OK && eq(s,decoded));
    CHECK(hdsm_decode(wire,sizeof wire-1,&decoded)==HDSM_INVALID);
    CHECK(hdsm_decode(wire,sizeof wire+1,&decoded)==HDSM_INVALID);
    for(i=0;i<sizeof wire;i++) {
        if (i==8 || i==9 || i==10 || i==11 || i==12 || i==13) continue;
        memcpy(damaged,wire,sizeof wire);
        damaged[i]^=0xffu;
        prior=decoded;
        CHECK(hdsm_decode(damaged,sizeof damaged,&decoded)==HDSM_INVALID);
        CHECK(eq(prior,decoded));
    }
    memcpy(damaged,wire,sizeof wire); damaged[12]=0;
    CHECK(hdsm_decode(damaged,sizeof damaged,&decoded)==HDSM_INVALID);
    memcpy(damaged,wire,sizeof wire); damaged[12]=4;
    CHECK(hdsm_decode(damaged,sizeof damaged,&decoded)==HDSM_INVALID);
    memcpy(damaged,wire,sizeof wire); damaged[13]=2;
    CHECK(hdsm_decode(damaged,sizeof damaged,&decoded)==HDSM_INVALID);
    memcpy(damaged,wire,sizeof wire); memset(damaged+8,255,4);
    CHECK(hdsm_decode(damaged,sizeof damaged,&decoded)==HDSM_INVALID);
    memcpy(original,wire,sizeof wire);
    out=s; out.learned=4;
    CHECK(hdsm_encode(&out,wire,sizeof wire)==HDSM_INVALID);
    CHECK(memcmp(original,wire,sizeof wire)==0);
    point_out=123;
    CHECK(hdsm_points(&out,&point_out)==HDSM_INVALID && point_out==123);
    CHECK(hdsm_validate(NULL)==HDSM_INVALID);
    CHECK(!hdsm_learned_darkvision(&out,0));
    for(l=5;l<60;l++) CHECK(hdsm_after_training(&s,1,0,l,l+1,&s)==HDSM_OK);
    CHECK(points(s)==56);
    CHECK(hdsm_after_remort(&s,1,0,60,1,1,&s)==HDSM_OK);
    CHECK(points(s)==56 && hdsm_learned_darkvision(&s,0));
    roundtrip(s);
    printf("Skillmaster proposed policy: %u checks passed\n",checks);
    return 0;
}
