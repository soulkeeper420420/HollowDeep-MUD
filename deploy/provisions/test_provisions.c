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
    for(i=0;i<7;++i)assert(hd_provision_advance(&s,300));
    assert(s.food==1500&&s.water==600&&hd_provision_effects(&s,&e)&&e.thirst==HD_PROVISION_LOW&&e.hp_regen_percent==50);
    for(i=0;i<2;++i)assert(hd_provision_advance(&s,300));
    assert(!s.water&&s.food==900&&hd_provision_effects(&s,&e)&&e.thirst==HD_PROVISION_EMPTY&&e.hp_regen_percent==0);
    for(i=0;i<3;++i)assert(hd_provision_advance(&s,300));
    assert(hd_provision_effects(&s,&e)&&e.critical&&s.water_empty==HD_PROVISION_GRACE);
    assert(hd_provision_damage(&s,100,60)==2&&hd_provision_damage(&s,1,60)==1);
    assert(hd_provision_damage(&s,100,0)==0&&hd_provision_damage(&s,100,301)==0);
    assert(hd_provision_damage(&s,100,300)==10);
    assert(hd_provision_consume(&s,HD_PROVISION_WATER,2500)&&s.water==2500&&!s.water_empty&&!s.food);
    assert(hd_provision_consume(&s,HD_PROVISION_FOOD,3600)&&s.food==3600&&!s.food_empty);
    assert(hd_provision_effects(&s,&e)&&e.hp_regen_percent==100&&hd_provision_damage(&s,100,60)==0);
    assert(hd_provision_encode(&s,wire)&&hd_provision_decode(wire,&decoded)&&!memcmp(&s,&decoded,sizeof s));
    wire[63]='1';assert(!hd_provision_decode(wire,&decoded));
    old=s;assert(!hd_provision_consume(&s,(enum hd_provision_kind)3,100)&&!memcmp(&s,&old,sizeof s));
    s.revision=UINT64_MAX;assert(!hd_provision_advance(&s,1)&&!hd_provision_consume(&s,HD_PROVISION_WATER,100));
    { hd_provision_state before,after;hd_provision_init(&before);after=before;
    assert(hd_provision_pack(&after)&&after.revision==before.revision+1U&&after.food==before.food&&after.water==before.water);
    after.revision=UINT64_MAX;assert(!hd_provision_pack(&after)); }
    { hd_provision_state t;hd_provision_init(&t);
    t.food=0;t.food_empty=HD_PROVISION_GRACE-30U;
    assert(hd_provision_tick_damage(&t,100,60)==0);
    assert(hd_provision_tick_damage(&t,100,90)==2);
    assert(hd_provision_tick_damage(&t,100,300)==8);
    t.water=0;t.water_empty=HD_PROVISION_GRACE;
    assert(hd_provision_tick_damage(&t,100,300)==10);
    assert(hd_provision_tick_damage(&t,100,301)==0);
    assert(hd_provision_scale_regen(3,50)==2&&hd_provision_scale_regen(2,50)==1);
    assert(hd_provision_scale_regen(9,0)==0&&hd_provision_scale_regen(9,100)==9);
    }
    { char line[HD_PROVISION_STATUS_LINE];
    assert(hd_provision_status_text("Hunger (food)",3600,3600,0,HD_PROVISION_OK,line)&&!strcmp(line,"Hunger (food): 10.00/10 (normal)"));
    assert(hd_provision_status_text("Thirst (water)",675,2700,0,HD_PROVISION_LOW,line)&&!strcmp(line,"Thirst (water): 2.50/10 (low)"));
    assert(hd_provision_status_text("Thirst (water)",676,2700,0,HD_PROVISION_OK,line)&&strstr(line,"normal"));
    assert(hd_provision_status_text("Hunger (food)",0,3600,0,HD_PROVISION_EMPTY,line)&&strstr(line,"15m 00s grace"));
    assert(hd_provision_status_text("Hunger (food)",0,3600,899,HD_PROVISION_EMPTY,line)&&strstr(line,"0m 01s grace"));
    assert(hd_provision_status_text("Hunger (food)",0,3600,900,HD_PROVISION_CRITICAL,line)&&strstr(line,"critical"));
    assert(!hd_provision_status_text("Hunger (food)",3601,3600,0,HD_PROVISION_OK,line)&&!line[0]);
    assert(!hd_provision_status_text("Hunger (food)",1,3600,1,HD_PROVISION_LOW,line)&&!line[0]);
    assert(!hd_provision_status_text("Hunger (food)",0,3600,901,HD_PROVISION_CRITICAL,line)&&!line[0]);
    assert(!hd_provision_status_text("Hunger (food)",0,3600,900,HD_PROVISION_EMPTY,line)&&!line[0]);
    assert(!hd_provision_status_text("Hunger (food)",1,1,0,HD_PROVISION_OK,line)&&!line[0]);
    }
    { char points[HD_PROVISION_POINTS_TEXT],want[32];
      unsigned cap[2]={HD_PROVISION_FOOD_MAX,HD_PROVISION_WATER_MAX},j,k;
      for(j=0;j<2;++j)for(k=0;k<=cap[j];++k){
        unsigned hundredths=k*1000U/cap[j];
        if(k&&!hundredths)strcpy(want,"<0.01");
        else snprintf(want,sizeof want,"%u.%02u",hundredths/100U,hundredths%100U);
        assert(hd_provision_points_text(k,cap[j],points)&&!strcmp(points,want));
        assert((!strcmp(points,"0.00"))==(k==0));
        assert((!strcmp(points,"10.00"))==(k==cap[j]));
      }
      assert(!hd_provision_points_text(3601,3600,points)&&!points[0]);
      assert(!hd_provision_points_text(1,0,points)&&!points[0]);
      assert(hd_provision_points_text(2664,3600,points)&&!strcmp(points,"7.40"));
      hd_provision_init(&s);s.food=3599;old=s;
      assert(hd_provision_consume(&s,HD_PROVISION_FOOD,HD_PROVISION_FOOD_POINT)&&s.food==3600);
      assert(hd_provision_points_text(s.food-old.food,3600,points)&&!strcmp(points,"<0.01"));
      old=s;assert(!hd_provision_consume(&s,HD_PROVISION_FOOD,HD_PROVISION_FOOD_POINT)&&!memcmp(&old,&s,sizeof s));
    }
    { hd_provision_state legacy,n,m;
      char oldwire[65],next[65],roundtrip[65];
      /* Exact old-format v1 bytes: revision 1, full food/water, no timers. */
      strcpy(oldwire,"01000000000000000100001c2000001518000000000000000000000000000000");
      assert(strlen(oldwire)==64&&hd_provision_decode(oldwire,&legacy));
      assert(legacy.scale==HD_PROVISION_SCALE_LEGACY&&legacy.food==7200&&legacy.water==5400&&legacy.revision==1);
      assert(hd_provision_encode(&legacy,roundtrip)&&!strcmp(oldwire,roundtrip));
      assert(hd_provision_project(&legacy,&n)&&n.food==3600&&n.water==2700&&n.revision==1&&legacy.food==7200);
      assert(hd_provision_migrate(&legacy)&&legacy.revision==2&&legacy.scale==HD_PROVISION_SCALE_CURRENT);
      assert(hd_provision_encode(&legacy,next)&&next[1]=='3');
      assert(hd_provision_decode(next,&n)&&!memcmp(&legacy,&n,sizeof n));m=legacy;
      assert(!hd_provision_migrate(&legacy)&&!memcmp(&m,&legacy,sizeof m));
      /* Legacy v2 with odd values, empty grace and gathering cooldown. */
      hd_provision_init(&legacy);legacy.scale=HD_PROVISION_SCALE_LEGACY;
      legacy.food=7199;legacy.water=0;legacy.water_empty=899;legacy.gather_wait=137;
      assert(hd_provision_encode(&legacy,oldwire)&&oldwire[1]=='2');
      assert(hd_provision_decode(oldwire,&m)&&!memcmp(&legacy,&m,sizeof m));
      assert(hd_provision_migrate(&legacy)&&legacy.food==3599&&!legacy.water&&legacy.water_empty==899&&legacy.gather_wait==137);
      assert(hd_provision_encode(&legacy,next)&&next[1]=='4');
      assert(hd_provision_advance(&legacy,1)&&legacy.water_empty==900&&legacy.gather_wait==136);
      next[1]='3';assert(!hd_provision_decode(next,&n));next[1]='5';assert(!hd_provision_decode(next,&n));
      next[1]='4';next[18]='f';assert(!hd_provision_decode(next,&n));
      for(i=0;i<=HD_PROVISION_FOOD_LEGACY_MAX;++i){
        hd_provision_init(&legacy);legacy.scale=HD_PROVISION_SCALE_LEGACY;legacy.food=i;
        assert(hd_provision_project(&legacy,&n)&&n.food<=HD_PROVISION_FOOD_MAX);
        assert((!n.food)==(!i));assert((n.food==HD_PROVISION_FOOD_MAX)==(i==HD_PROVISION_FOOD_LEGACY_MAX));
        assert((2U*n.food>=i?2U*n.food-i:i-2U*n.food)<=1U);
        assert(hd_provision_migrate(&legacy)&&legacy.food==n.food&&legacy.revision==2);
      }
      for(i=0;i<=HD_PROVISION_WATER_LEGACY_MAX;++i){
        hd_provision_init(&legacy);legacy.scale=HD_PROVISION_SCALE_LEGACY;legacy.water=i;
        assert(hd_provision_project(&legacy,&n)&&n.water<=HD_PROVISION_WATER_MAX);
        assert((!n.water)==(!i));assert((n.water==HD_PROVISION_WATER_MAX)==(i==HD_PROVISION_WATER_LEGACY_MAX));
        assert((2U*n.water>=i?2U*n.water-i:i-2U*n.water)<=1U);
        assert(hd_provision_migrate(&legacy)&&legacy.water==n.water&&legacy.revision==2);
      }
      hd_provision_init(&legacy);legacy.scale=HD_PROVISION_SCALE_LEGACY;legacy.revision=UINT64_MAX;m=legacy;
      assert(!hd_provision_migrate(&legacy)&&!hd_provision_advance(&legacy,60)&&!hd_provision_consume(&legacy,HD_PROVISION_FOOD,360)&&!hd_provision_pack(&legacy)&&!memcmp(&legacy,&m,sizeof m));
    }
    puts("HOLLOWDEEP_PROVISIONS_POLICY_TESTS_OK (6302 fractional values, 12602 legacy values and wire migration checked)");return 0;
}
