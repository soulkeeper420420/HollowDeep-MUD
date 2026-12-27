#include "provisions.h"
#include <assert.h>
#include <string.h>
#include <stdio.h>
int main(void){
    hd_provision_state s,old,decoded;hd_provision_effect e;unsigned i;
    char wire[65];hd_provision_init(&s);assert(hd_provision_effects(&s,&e)&&e.hp_regen_percent==100);
    old=s;assert(hd_provision_advance(&s,0)&&!memcmp(&old,&s,sizeof s));
    assert(!hd_provision_advance(&s,301)&&!memcmp(&old,&s,sizeof s));
    assert(!hd_provision_consume(&s,HD_PROVISION_FOOD,100)&&!memcmp(&old,&s,sizeof s));
    for(i=0;i<14;++i)assert(hd_provision_advance(&s,300));
    assert(s.food==3000&&s.water==1200&&hd_provision_effects(&s,&e)&&e.thirst==HD_PROVISION_LOW&&e.hp_regen_percent==50);
    for(i=0;i<4;++i)assert(hd_provision_advance(&s,300));
    assert(!s.water&&s.food==1800&&hd_provision_effects(&s,&e)&&e.thirst==HD_PROVISION_EMPTY&&e.hp_regen_percent==0);
    for(i=0;i<3;++i)assert(hd_provision_advance(&s,300));
    assert(hd_provision_effects(&s,&e)&&e.critical&&s.water_empty==HD_PROVISION_GRACE);
    assert(hd_provision_damage(&s,100,60)==2&&hd_provision_damage(&s,1,60)==1);
    assert(hd_provision_damage(&s,100,0)==0&&hd_provision_damage(&s,100,301)==0);
    assert(hd_provision_damage(&s,100,300)==10);
    assert(hd_provision_consume(&s,HD_PROVISION_WATER,5000)&&s.water==5000&&!s.water_empty&&s.food==900);
    assert(hd_provision_consume(&s,HD_PROVISION_FOOD,7200)&&s.food==7200&&!s.food_empty);
    assert(hd_provision_effects(&s,&e)&&e.hp_regen_percent==100&&hd_provision_damage(&s,100,60)==0);
    assert(hd_provision_encode(&s,wire)&&hd_provision_decode(wire,&decoded)&&!memcmp(&s,&decoded,sizeof s));
    wire[63]='1';assert(!hd_provision_decode(wire,&decoded));
    old=s;assert(!hd_provision_consume(&s,(enum hd_provision_kind)3,100)&&!memcmp(&s,&old,sizeof s));
    s.revision=UINT64_MAX;assert(!hd_provision_advance(&s,1)&&!hd_provision_consume(&s,HD_PROVISION_WATER,100));
    puts("HOLLOWDEEP_PROVISIONS_POLICY_TESTS_OK");return 0;
}
