#include "../treasure-transactions/hdtr4_core.inc"
#include "provision_ledger.inc"
#include "../treasure-hunts/hunt_checkpoint.inc"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
static void update(hdtr4_book *b,hd_provision_state *s,char current[65]){
    char next[65];assert(hd_provision_encode(s,next)&&!hd_provision_ledger_cas(b,current,next));memcpy(current,next,65);
}
int main(void){
    hdtr4_book b={0},copy,decoded;hd_provision_state s,changed;unsigned char *wire;char cur[65]="",text[65],id[33],digest[65],hunt[65],next_hunt[65];
    hd_hunt h={100,8920,0,0,25,0,HD_HUNT_ACTIVE,"0123456789abcdef0123456789ab",HD_HUNT_LEGACY};size_t i,n,len;const unsigned char *legacy;
    assert(!hd_hunt_encode(&h,hunt)&&!hd_hunt_cas(&b,"",hunt));
    hd_provision_init(&s);update(&b,&s,cur);
    assert(hd_provision_ledger_get(&b,text)==1&&!strcmp(cur,text));
    changed=s;++changed.revision;changed.food=0;assert(hd_provision_encode(&changed,text));copy=b;assert(hd_provision_ledger_cas(&b,cur,text)<0&&!memcmp(&b,&copy,sizeof b));
    for(i=0;i<24;++i){assert(hd_provision_advance(&s,300));update(&b,&s,cur);}
    assert(!s.food&&!s.water);assert(hd_provision_consume(&s,HD_PROVISION_FOOD,2U*HD_PROVISION_FOOD_POINT));update(&b,&s,cur);
    changed=s;assert(hd_provision_consume(&changed,HD_PROVISION_WATER,42));assert(hd_provision_encode(&changed,text));copy=b;assert(hd_provision_ledger_cas(&b,cur,text)<0&&!memcmp(&b,&copy,sizeof b));
    for(i=2;i<HDTR4_TREASURE_MAX;++i){snprintf(id,sizeof id,"%032zx",i);snprintf(digest,sizeof digest,"%064zx",i);assert(!hdtr4_add(&b,id,digest));}
    assert(b.count==256);assert(hd_provision_consume(&s,HD_PROVISION_WATER,7U*HD_PROVISION_WATER_POINT));update(&b,&s,cur);
    assert(b.count==256);
    /* Audited integer point doses, with the original seconds record format. */
    assert(hd_provision_consume(&s,HD_PROVISION_FOOD,HD_PROVISION_FOOD_POINT));update(&b,&s,cur);
    assert(hd_provision_consume(&s,HD_PROVISION_WATER,5U*HD_PROVISION_WATER_POINT));update(&b,&s,cur);
    assert(s.food==1080&&s.water==2700&&b.count==256);
    assert(hd_provision_gather(&s));update(&b,&s,cur);assert(cur[1]=='4');
    changed=s;assert(!hd_provision_gather(&changed));changed.gather_wait=0;++changed.revision;
    assert(hd_provision_encode(&changed,text));copy=b;assert(hd_provision_ledger_cas(&b,cur,text)<0&&!memcmp(&b,&copy,sizeof b));
    assert(hd_provision_advance(&s,60));update(&b,&s,cur);assert(s.gather_wait==120);
    assert(hd_provision_pack(&s));update(&b,&s,cur);assert(s.gather_wait==120);
    assert(hd_provision_advance(&s,120));update(&b,&s,cur);assert(!s.gather_wait&&cur[1]=='3');
    assert(hd_provision_gather(&s));update(&b,&s,cur);assert(cur[1]=='4');
    /* Wrong-kind doses and old nonpoint top-ups are rejected; empty-only
       emergency recovery scales proportionally to 7m30s and uses the same wire. */
    { hdtr4_book emergency={0};hd_provision_state e,wrong;char er[65]="",bad[65];
      hd_provision_init(&e);update(&emergency,&e,er);
      for(i=0;i<24;++i){assert(hd_provision_advance(&e,300));update(&emergency,&e,er);}
      assert(!e.food&&!e.water);
      assert(hd_provision_consume(&e,HD_PROVISION_FOOD,HD_PROVISION_EMERGENCY_SECONDS));update(&emergency,&e,er);
      assert(hd_provision_consume(&e,HD_PROVISION_WATER,HD_PROVISION_EMERGENCY_SECONDS));update(&emergency,&e,er);
      wrong=e;assert(hd_provision_consume(&wrong,HD_PROVISION_FOOD,900)&&hd_provision_encode(&wrong,bad));
      copy=emergency;assert(hd_provision_ledger_cas(&emergency,er,bad)<0&&!memcmp(&emergency,&copy,sizeof copy));
      wrong=e;assert(hd_provision_consume(&wrong,HD_PROVISION_WATER,720)&&hd_provision_encode(&wrong,bad));
      assert(hd_provision_ledger_cas(&emergency,er,bad)<0&&!memcmp(&emergency,&copy,sizeof copy));
      wrong=e;assert(hd_provision_consume(&wrong,HD_PROVISION_FOOD,540)&&hd_provision_encode(&wrong,bad));
      assert(hd_provision_ledger_cas(&emergency,er,bad)<0&&!memcmp(&emergency,&copy,sizeof copy));
    }
    assert(hd_hunt_get(&b,text)==1&&!strcmp(hunt,text));
    /* Model an already-saved exact v2 receipt before customer activation.
       Only one precise migration CAS is accepted; no mixed operation. */
    { hdtr4_book versioned={0},saved;hd_provision_state legacy,converted,wrong;
      char oldwire[65],newwire[65],bad[65];
      hd_provision_init(&legacy);legacy.scale=HD_PROVISION_SCALE_LEGACY;legacy.revision=17;
      legacy.food=7199;legacy.water=0;legacy.water_empty=899;legacy.gather_wait=137;
      assert(hd_provision_encode(&legacy,oldwire)&&oldwire[1]=='2');
      assert(!hdtr4_add(&versioned,HD_PROVISION_RECEIPT,oldwire));saved=versioned;
      assert(hd_provision_ledger_get(&versioned,text)==1&&!strcmp(text,oldwire));
      converted=legacy;assert(hd_provision_migrate(&converted)&&hd_provision_encode(&converted,newwire)&&newwire[1]=='4');
      wrong=converted;--wrong.food;assert(hd_provision_encode(&wrong,bad));
      assert(hd_provision_ledger_cas(&versioned,oldwire,bad)<0&&!memcmp(&saved,&versioned,sizeof saved));
      wrong=converted;--wrong.water_empty;assert(hd_provision_encode(&wrong,bad));
      assert(hd_provision_ledger_cas(&versioned,oldwire,bad)<0&&!memcmp(&saved,&versioned,sizeof saved));
      wrong=converted;--wrong.gather_wait;assert(hd_provision_encode(&wrong,bad));
      assert(hd_provision_ledger_cas(&versioned,oldwire,bad)<0&&!memcmp(&saved,&versioned,sizeof saved));
      wrong=converted;wrong.water=1;wrong.water_empty=0;assert(hd_provision_encode(&wrong,bad));
      assert(hd_provision_ledger_cas(&versioned,oldwire,bad)<0&&!memcmp(&saved,&versioned,sizeof saved));
      wrong=converted;++wrong.revision;assert(hd_provision_encode(&wrong,bad));
      assert(hd_provision_ledger_cas(&versioned,oldwire,bad)<0&&!memcmp(&saved,&versioned,sizeof saved));
      assert(!hd_provision_ledger_cas(&versioned,oldwire,newwire));
      assert(hd_provision_ledger_cas(&versioned,oldwire,newwire)==1);saved=versioned;
      assert(hd_provision_ledger_get(&versioned,text)==1&&!strcmp(text,newwire));
      wrong=legacy;wrong.revision=converted.revision+1;assert(hd_provision_encode(&wrong,bad));
      assert(hd_provision_ledger_cas(&versioned,newwire,bad)<0&&!memcmp(&saved,&versioned,sizeof saved));
      assert(hd_provision_advance(&converted,60));update(&versioned,&converted,newwire);
      assert(converted.food==3539&&converted.water_empty==900&&converted.gather_wait==77);
    }
    /* Existing legacy hunts stay readable. New survey checkpoint can coexist
     * with provisions even when no new receipt entries can be allocated. */
    h.mode=HD_HUNT_SURVEY;h.window=101;
    assert(!hd_hunt_encode(&h,next_hunt)&&!hd_hunt_cas(&b,hunt,next_hunt));
    assert(b.count==256&&hd_provision_ledger_get(&b,text)==1&&!strcmp(cur,text));
    wire=malloc(HDTR4_OVERHEAD);assert(wire);
    assert(!hdtr4_encode(NULL,0,&b,wire,HDTR4_OVERHEAD,&n)&&!hdtr4_decode(wire,n,&legacy,&len,&decoded)&&!len&&!memcmp(&b,&decoded,sizeof b));
    assert(hd_provision_ledger_get(&decoded,text)==1&&!strcmp(cur,text));
    assert(hd_hunt_get(&decoded,text)==1&&!strcmp(next_hunt,text));
    { hd_provision_state pack=s;char packed[65];assert(hd_provision_pack(&pack)&&hd_provision_encode(&pack,packed));
       assert(!hd_provision_ledger_cas(&decoded,cur,packed)&&hd_provision_ledger_get(&decoded,text)==1&&!strcmp(text,packed));
       assert(hd_hunt_get(&decoded,text)==1&&!strcmp(next_hunt,text)); }
    free(wire);puts("HOLLOWDEEP_PROVISION_LEDGER_TESTS_OK");return 0;
}
