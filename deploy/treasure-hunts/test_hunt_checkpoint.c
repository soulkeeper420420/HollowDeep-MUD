#include "hdtr4_core.inc"
#include "hunt_checkpoint.inc"
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
static void unchanged(hdtr4_book *b,const char *old,const char *new) {
    hdtr4_book prior=*b;assert(hd_hunt_cas(b,old,new)==-1&&!memcmp(b,&prior,sizeof prior));
}
int main(void) {
    hdtr4_book b={0},before,decoded;
    hd_hunt h={100,8920,0,0,25,0,HD_HUNT_ACTIVE,"0123456789abcdef0123456789ab",HD_HUNT_LEGACY},p;
    char old[65],next[65],backup[65],id[33],d[65];
    size_t i,n,len;const unsigned char *legacy;
    unsigned char *wire=malloc(HDTR4_OVERHEAD);assert(wire);
    assert(hd_hunt_get(&b,old)==0&&!old[0]);assert(!hd_hunt_encode(&h,next));
    assert(!hd_hunt_cas(&b,old,next)&&b.count==1);strcpy(old,next);
    assert(hd_hunt_cas(&b,"",next)==1);
    assert(!hd_hunt_decode(next,&p)&&p.window==100&&p.site==8920&&p.gold==25);
    h.gold=26;assert(!hd_hunt_encode(&h,next));unchanged(&b,old,next);h.gold=25;
    h.status=HD_HUNT_PAID;assert(hd_hunt_encode(&h,next)==-1);h.status=HD_HUNT_ACTIVE;
    h.progress=1;assert(!hd_hunt_encode(&h,next));unchanged(&b,"",next);
    assert(!hd_hunt_cas(&b,old,next));strcpy(old,next);h.status=HD_HUNT_PAID;
    assert(!hd_hunt_encode(&h,next));assert(!hd_hunt_cas(&b,old,next));strcpy(old,next);
    h.status=HD_HUNT_ACTIVE;h.progress=0;h.window=99;assert(!hd_hunt_encode(&h,next));unchanged(&b,old,next);
    h.window=100;assert(!hd_hunt_encode(&h,next));unchanged(&b,old,next);
    h.window=101;assert(!hd_hunt_encode(&h,next));assert(!hd_hunt_cas(&b,old,next));strcpy(old,next);
    /* Thousands of repeating windows use one entry, not thousands of slots. */
    for(i=102;i<10000;++i){h.window=i;assert(!hd_hunt_encode(&h,next)&&!hd_hunt_cas(&b,old,next));strcpy(old,next);}
    assert(b.count==1);strcpy(backup,old);
    for(i=1;i<HDTR4_TREASURE_MAX;++i){snprintf(id,sizeof id,"%032zx",i);snprintf(d,sizeof d,"%064zx",i);assert(!hdtr4_add(&b,id,d));}
    assert(b.count==256);h.window++;assert(!hd_hunt_encode(&h,next)&&!hd_hunt_cas(&b,old,next));strcpy(old,next);
    assert(b.count==256);assert(!hdtr4_encode(NULL,0,&b,wire,HDTR4_OVERHEAD,&n));
    assert(!hdtr4_decode(wire,n,&legacy,&len,&decoded)&&!len&&!memcmp(&b,&decoded,sizeof b));
    assert(hd_hunt_get(&decoded,next)==1&&!strcmp(next,old));
    assert(hd_hunt_cas(&decoded,backup,backup)==-1);
    before=b;memset(next,'A',64);next[64]=0;assert(hd_hunt_decode(next,&p)==-1);
    assert(hd_hunt_cas(&b,old,next)==-1&&!memcmp(&before,&b,sizeof b));
    for(i=1;i<=50;++i)assert(hd_hunt_tier_for_level((unsigned)i)==(i>=13?4:(i-1)/3));
    free(wire);puts("TREASURE_REPEATABLE_CHECKPOINT_TESTS_OK (9,899 repeat windows; full ledger preserved)");return 0;
}
