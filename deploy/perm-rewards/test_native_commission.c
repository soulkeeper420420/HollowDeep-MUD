#include "native_commission.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned checks;
#define CHECK(x) do{++checks;if(!(x)){fprintf(stderr,"check %u line %d: %s\n",checks,__LINE__,#x);exit(1);}}while(0)
static hd_perm_commission c;
static hd_perm_origin_record records[3];
static room home,away;
static creature mob[2],player[2];
static ctag mobs[2],players[2];
static unsigned death_calls;
static int credit=1,expect=1,claim_path=1;
static void setup(void)
{
    unsigned i;
    memset(&c,0,sizeof c);
    memset(&home,0,sizeof home);memset(&away,0,sizeof away);
    memset(mob,0,sizeof mob);memset(player,0,sizeof player);
    memset(mobs,0,sizeof mobs);memset(players,0,sizeof players);
    CHECK(hd_perm_commission_init(&c,records,3));
    home.rom_num=1005;away.rom_num=1006;
    home.perm_mon[0].misc=123;home.perm_mon[1].misc=124;
    home.first_mon=mobs;home.first_ply=players;
    for(i=0;i<2;i++){
        mob[i].type=MONSTER;mob[i].parent_rom=&home;mob[i].rom_num=home.rom_num;mob[i].hpcur=10;
        F_SET(&mob[i],MPERMT);
        mobs[i].crt=&mob[i];mobs[i].next_tag=i?NULL:&mobs[1];
        player[i].type=PLAYER;player[i].class=FIGHTER;player[i].fd=(short)i;
        player[i].parent_rom=&home;player[i].rom_num=home.rom_num;player[i].hpcur=100;
        players[i].crt=&player[i];players[i].next_tag=i?NULL:&players[1];
    }
    death_calls=0;credit=1;expect=1;claim_path=1;
}
static void spawn(void){CHECK(hd_perm_commission_register(&c,&home,&mob[0],0,123));}
static void real_die(creature *victim,creature *actor)
{
    ++death_calls;
    if(claim_path){
        victim->hpcur=0; /* downstream instant-death normalization */
        CHECK(hd_perm_commission_claim(&c,victim,actor,credit)==expect);
        CHECK(!hd_perm_commission_claim(&c,victim,actor,credit));
    }
}
static void run(void){hd_perm_commission_combat(&c,&mob[0],&player[0],real_die);}
static void nested_die(creature *victim,creature *actor)
{
    ++death_calls;
    CHECK(!hd_perm_commission_claim(&c,&mob[1],actor,1)); /* no scope for unwrapped second death */
    CHECK(hd_perm_commission_claim(&c,victim,actor,1));
}
static void recycled_pointer_die(creature *victim,creature *actor)
{
    ++death_calls;
    hd_perm_commission_retire(&c,victim);
    victim->hpcur=10;spawn();victim->hpcur=0;
    CHECK(!hd_perm_commission_claim(&c,victim,actor,1));
}
int main(void)
{
    unsigned i;
    setup();
    CHECK(!hd_perm_commission_init(&c,records,3));
    home.perm_mon[5].misc=123;
    CHECK(!hd_perm_commission_register(&c,&home,&mob[0],0,123));
    CHECK(c.counts.ambiguous==1&&c.counts.registered==0);
    home.perm_mon[5].misc=0;spawn();
    CHECK(!hd_perm_commission_register(&c,&home,&mob[0],0,123));
    CHECK(c.counts.registered==1&&c.counts.refused==1);
    mob[0].hpcur=0;run();
    CHECK(death_calls==1&&c.counts.terminal==1&&c.counts.eligible==1&&c.counts.duplicate==1);
    CHECK(!c.scope.origin.generation&&!c.scope.actor);
    hd_perm_commission_retire(&c,&mob[0]);CHECK(c.counts.retired==1);
    mob[0].hpcur=10;spawn();mob[0].hpcur=0;run();
    CHECK(c.counts.eligible==2&&c.counts.terminal==2);

    setup();spawn();expect=0;run(); /* non-lethal damage prior to die not trusted */
    CHECK(c.counts.eligible==0&&c.counts.terminal==1);
    setup();spawn();mob[0].hpcur=0;expect=0;credit=0;run();
    CHECK(c.counts.eligible==0&&c.counts.terminal==1);
    setup();spawn();mob[0].hpcur=0;expect=0;player[0].class=CARETAKER;run();
    CHECK(c.counts.eligible==0&&c.counts.terminal==1);
    setup();spawn();mob[0].hpcur=0;expect=0;F_SET(&mob[0],MCHARM);run();
    CHECK(c.counts.eligible==0&&c.counts.terminal==1);
    setup();spawn();mob[0].hpcur=0;expect=0;home.perm_mon[7].misc=123;run();
    CHECK(c.counts.eligible==0&&c.counts.terminal==1);
    setup();spawn();mob[0].hpcur=0;expect=0;player[0].parent_rom=&away;run();
    CHECK(c.counts.eligible==0&&c.counts.terminal==1);
    setup();spawn();mob[0].hpcur=0;expect=0;real_die(&mob[0],&player[0]);
    CHECK(c.counts.terminal==1&&c.counts.eligible==0);
    setup();spawn();mob[0].hpcur=0;claim_path=0;run();
    CHECK(c.counts.terminal==0&&!c.scope.origin.generation); /* native death deferred */
    claim_path=1;expect=0;real_die(&mob[0],&player[0]);
    CHECK(c.counts.eligible==0&&c.counts.terminal==1);
    setup();spawn();mob[0].hpcur=0;
    CHECK(hd_perm_commission_register(&c,&home,&mob[1],1,124));
    mob[1].hpcur=0;hd_perm_commission_combat(&c,&mob[0],&player[0],nested_die);
    CHECK(c.counts.terminal==2&&c.counts.eligible==1);
    setup();spawn();mob[0].hpcur=0;
    hd_perm_commission_combat(&c,&mob[0],&player[0],recycled_pointer_die);
    CHECK(c.counts.registered==2&&c.counts.retired==1&&c.counts.terminal==1&&c.counts.eligible==0);
    setup();F_CLR(&mob[0],MPERMT);
    CHECK(!hd_perm_commission_register(&c,&home,&mob[0],0,123));mob[0].hpcur=0;
    expect=0;run();CHECK(death_calls==1&&c.counts.terminal==0);
    setup();c.origins.capacity=1;spawn();
    CHECK(!hd_perm_commission_register(&c,&home,&mob[1],1,124));
    hd_perm_commission_retire(&c,&mob[0]);CHECK(hd_perm_commission_register(&c,&home,&mob[1],1,124));
    setup();
    for(i=0;i<1000;i++){
        mob[0].hpcur=10;spawn();mob[0].hpcur=0;run();hd_perm_commission_retire(&c,&mob[0]);
    }
    CHECK(c.counts.registered==1000&&c.counts.eligible==1000&&c.counts.retired==1000&&death_calls==1000);
    /* Saturating metrics and exact no-op on unknown freed pointers. */
    c.counts.ambiguous=UINT64_MAX;home.perm_mon[9].misc=123;
    CHECK(!hd_perm_commission_register(&c,&home,&mob[0],0,123)&&c.counts.ambiguous==UINT64_MAX);
    hd_perm_commission_retire(&c,&player[0]);CHECK(c.counts.retired==1000);
    puts("Native commissioning bridge: no reward issuance or gameplay RNG calls.");
    printf("%u checks passed\n",checks);return 0;
}
