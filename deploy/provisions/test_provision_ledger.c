#include "../treasure-transactions/hdtr4_core.inc"
#include "provision_ledger.inc"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
static void update(hdtr4_book *b,hd_provision_state *s,char current[65]){
    char next[65];assert(hd_provision_encode(s,next)&&!hd_provision_ledger_cas(b,current,next));memcpy(current,next,65);
}
int main(void){
    hdtr4_book b={0},copy,decoded;hd_provision_state s,changed;unsigned char *wire;char cur[65]="",text[65],id[33],digest[65];size_t i,n,len;const unsigned char *legacy;
    hd_provision_init(&s);update(&b,&s,cur);
    assert(hd_provision_ledger_get(&b,text)==1&&!strcmp(cur,text));
    changed=s;++changed.revision;changed.food=0;assert(hd_provision_encode(&changed,text));copy=b;assert(hd_provision_ledger_cas(&b,cur,text)<0&&!memcmp(&b,&copy,sizeof b));
    for(i=0;i<24;++i){assert(hd_provision_advance(&s,300));update(&b,&s,cur);}
    assert(!s.food&&!s.water);assert(hd_provision_consume(&s,HD_PROVISION_FOOD,1800));update(&b,&s,cur);
    changed=s;assert(hd_provision_consume(&changed,HD_PROVISION_WATER,42));assert(hd_provision_encode(&changed,text));copy=b;assert(hd_provision_ledger_cas(&b,cur,text)<0&&!memcmp(&b,&copy,sizeof b));
    for(i=1;i<HDTR4_TREASURE_MAX;++i){snprintf(id,sizeof id,"%032zx",i);snprintf(digest,sizeof digest,"%064zx",i);assert(!hdtr4_add(&b,id,digest));}
    assert(b.count==256);assert(hd_provision_consume(&s,HD_PROVISION_WATER,3600));update(&b,&s,cur);
    assert(b.count==256);
    wire=malloc(HDTR4_OVERHEAD);assert(wire);
    assert(!hdtr4_encode(NULL,0,&b,wire,HDTR4_OVERHEAD,&n)&&!hdtr4_decode(wire,n,&legacy,&len,&decoded)&&!len&&!memcmp(&b,&decoded,sizeof b));
    assert(hd_provision_ledger_get(&decoded,text)==1&&!strcmp(cur,text));
    free(wire);puts("HOLLOWDEEP_PROVISION_LEDGER_TESTS_OK");return 0;
}
