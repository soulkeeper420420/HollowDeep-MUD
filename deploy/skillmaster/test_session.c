#include "session.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned checks;
#define CHECK(x) do {++checks;if(!(x)){fprintf(stderr,"Session failure %d: %s\n",__LINE__,#x);exit(1);}} while(0)
static hdsm_ledger s={0,5,0};
static hdsm_context c={0,5,35000,1,1,1,0,0};
static hdsm_binding b={123,456,789};
static uint8_t token[HDSM_TOKEN_BYTES]={1,2,3}, other[HDSM_TOKEN_BYTES]={4,5,6};
static hdsm_pending p;
static void issue(uint64_t now)
{
    CHECK(hdsm_issue(&p,&s,&c,b,now,token)==HDSM_OK);
    CHECK(p.active==1);
}
static void reject(hdsm_binding binding,hdsm_context ctx,uint64_t now,const uint8_t *nonce,int expected)
{
    hdsm_purchase result,before;
    memset(&result,0x57,sizeof result); memcpy(&before,&result,sizeof result);
    CHECK(hdsm_confirm(&p,&s,&ctx,binding,now,nonce,&result)==expected);
    CHECK(!p.active);
    CHECK(memcmp(&result,&before,sizeof result)==0);
    CHECK(hdsm_confirm(&p,&s,&c,b,now,token,&result)==HDSM_NO_QUOTE);
    CHECK(memcmp(&result,&before,sizeof result)==0);
}
int main(void)
{
    unsigned i;
    uint64_t t;
    hdsm_context changed;
    hdsm_binding wrong;
    hdsm_purchase result;
    uint8_t zero[HDSM_TOKEN_BYTES]={0};
    hdsm_cancel(&p);
    reject(b,c,0,token,HDSM_NO_QUOTE);
    CHECK(hdsm_issue(&p,&s,&c,b,0,zero)==HDSM_INVALID);
    wrong=b; wrong.actor=0;
    CHECK(hdsm_issue(&p,&s,&c,wrong,0,token)==HDSM_INVALID);
    for(i=0;i<HDSM_TOKEN_BYTES;i++) {
        uint8_t bad[HDSM_TOKEN_BYTES]; memcpy(bad,token,sizeof bad); bad[i]^=0x80u;
        issue(0); reject(b,c,1,bad,HDSM_BAD_TOKEN);
    }
    for(t=0;t<180;t++) {
        issue(0);
        if(t>=HDSM_CONFIRM_TTL) reject(b,c,t,token,HDSM_EXPIRED);
        else {
            CHECK(hdsm_confirm(&p,&s,&c,b,t,token,&result)==HDSM_OK);
            CHECK(result.gold==5000 && result.ledger.learned==HDSM_DARKVISION_FLAG);
            CHECK(c.gold==35000 && s.learned==0);
            CHECK(!p.active);
            reject(b,c,t,token,HDSM_NO_QUOTE);
        }
    }
    wrong=b; wrong.actor++;
    issue(100); reject(wrong,c,101,token,HDSM_WRONG_SESSION);
    wrong=b; wrong.generation++;
    issue(100); reject(wrong,c,101,token,HDSM_WRONG_SESSION);
    wrong=b; wrong.trainer++;
    issue(100); reject(wrong,c,101,token,HDSM_WRONG_SESSION);
    issue(100); reject(b,c,99,token,HDSM_EXPIRED);
    issue(UINT64_MAX-1); CHECK(hdsm_confirm(&p,&s,&c,b,UINT64_MAX,token,&result)==HDSM_OK);
    issue(100); changed=c; changed.gold++;
    reject(b,changed,101,token,HDSM_STALE);
    issue(100); changed=c; changed.at_trainer=0;
    reject(b,changed,101,token,HDSM_NOT_TRAINER);
    issue(100); changed=c; changed.fighting=1;
    reject(b,changed,101,token,HDSM_IN_COMBAT);
    issue(100); CHECK(hdsm_issue(&p,&s,&c,b,101,token)==HDSM_BAD_TOKEN);
    reject(b,c,102,token,HDSM_NO_QUOTE);
    issue(100); CHECK(hdsm_issue(&p,&s,&c,b,101,other)==HDSM_OK);
    reject(b,c,102,token,HDSM_BAD_TOKEN);
    issue(100); hdsm_cancel(&p); reject(b,c,101,token,HDSM_NO_QUOTE);
    issue(100); changed=c; changed.gold=1;
    CHECK(hdsm_issue(&p,&s,&changed,b,101,other)==HDSM_GOLD_REQUIRED);
    reject(b,c,102,token,HDSM_NO_QUOTE);
    issue(100); CHECK(hdsm_confirm(&p,&s,&c,b,101,token,NULL)==HDSM_INVALID);
    CHECK(!p.active);
    issue(100); CHECK(hdsm_confirm(&p,&s,&c,b,101,token,&result)==HDSM_OK);
    /* After a confirmed storage commit, the next quote rejects the lesson. */
    s=result.ledger; c.gold=result.gold;
    CHECK(hdsm_issue(&p,&s,&c,b,102,other)==HDSM_ALREADY_LEARNED);
    CHECK(!p.active);
    printf("Skillmaster confirmation session: %u checks passed\n",checks);
    return 0;
}
