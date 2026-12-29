#include "../foundation/region_spawn.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
 hd_spawn_rule local={1,26,39,5,40,8,1,2,HD_LOCAL,50};
 hd_spawn_rule apex={2,3600,7200,5,40,1,1,1,HD_APEX,0};
 hd_spawn_rule pack={3,120,180,5,40,8,2,3,HD_ELITE_PACK,0};
 hd_spawn_population p={1,0,0,0,0,1};
 hd_spawn_clock c={1,100}, a={2,100}, k={3,100};
 assert(hd_spawn_rule_valid(&local)&&hd_spawn_rule_valid(&apex)&&hd_spawn_rule_valid(&pack));
 assert(!hd_spawn_due(&local,&c,&p,99,1,0).quantity);
 assert(hd_spawn_due(&local,&c,&p,100,1,49).quantity==2);
 assert(hd_spawn_due(&local,&c,&p,100,1,49).rare==1);
 assert(hd_spawn_due(&local,&c,&p,100,1,50).rare==0);
 p.safe=1; assert(!hd_spawn_due(&local,&c,&p,100,1,0).quantity);p.safe=0;
 p.players=0; assert(!hd_spawn_due(&local,&c,&p,100,1,0).quantity);p.players=2;
 p.valid=0; assert(!hd_spawn_due(&local,&c,&p,100,1,0).quantity);p.valid=1;
 p.room_live=4; assert(!hd_spawn_due(&local,&c,&p,100,1,0).quantity);p.room_live=0;
 p.zone_live=39; assert(!hd_spawn_due(&local,&c,&p,100,1,0).quantity);p.zone_live=0;
 p.rule_live=7;assert(!hd_spawn_due(&local,&c,&p,100,1,0).quantity);p.rule_live=0;
 assert(hd_spawn_due(&pack,&k,&p,100,1,0).quantity==3);
 p.rule_live=1;assert(!hd_spawn_due(&apex,&a,&p,100,0,0).quantity);p.rule_live=0;
 assert(hd_spawn_due(&apex,&a,&p,100,0,0).quantity==1);
 assert(hd_spawn_advance(&apex,&a,100,0)&&a.not_before==3700);
 assert(!hd_spawn_due(&apex,&a,&p,3699,0,0).quantity);
 assert(hd_spawn_due(&apex,&a,&p,3700,0,0).quantity==1);
 assert(hd_spawn_advance(&local,&c,100,0)&&c.not_before==126);
 assert(hd_spawn_advance(&local,&c,90,0)&&c.not_before==126);
 assert(!hd_spawn_advance(&local,&c,UINT64_MAX,0));
 assert(!hd_spawn_advance(&local,&a,100,0));
 local.seconds_min=1;assert(!hd_spawn_rule_valid(&local));
 puts("native spawn policy: 22 assertions passed");return 0;
}
