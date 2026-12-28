#include "native_origin.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned checks;
#define CHECK(x) do { ++checks; if (!(x)) { fprintf(stderr,"check %u line %d: %s\n",checks,__LINE__,#x); exit(1); } } while(0)
typedef struct { unsigned draws,roll,choice; } random_state;
static unsigned rng(unsigned lo,unsigned hi,void *ptr)
{
    random_state *s=ptr;
    ++s->draws;
    if(lo==1&&hi==HD_PERM_ROLL_MAX)return s->roll;
    CHECK(lo==0&&hi==HD_PERM_ARTIFACT_COUNT-1);
    return s->choice;
}
static hd_perm_origin_registry ledger;
static hd_perm_origin_record records[3];
static room home,away;
static creature mobs[3],players[2];
static ctag monsters[3],crowd[2];
static hd_perm_origin_id id;
static random_state randoms;
static void setup(void)
{
    unsigned i;
    memset(&home,0,sizeof home); memset(&away,0,sizeof away);
    memset(mobs,0,sizeof mobs); memset(players,0,sizeof players);
    memset(monsters,0,sizeof monsters); memset(crowd,0,sizeof crowd);
    memset(&ledger,0,sizeof ledger); /* fresh synthetic process */
    CHECK(hd_perm_origin_init(&ledger,records,3));
    home.rom_num=1005;away.rom_num=1006;
    home.perm_mon[0].misc=123;home.perm_mon[1].misc=123;home.perm_mon[2].misc=124;
    home.first_mon=&monsters[0]; home.first_ply=&crowd[0];
    for(i=0;i<3;i++){
        mobs[i].type=MONSTER;mobs[i].hpcur=10;mobs[i].hpmax=10;
        mobs[i].parent_rom=&home;mobs[i].rom_num=home.rom_num;
        strcpy(mobs[i].name,"same name");
        monsters[i].crt=&mobs[i];monsters[i].next_tag=i<2?&monsters[i+1]:NULL;
        F_SET(&mobs[i],MPERMT);
    }
    F_CLR(&mobs[2],MPERMT);
    for(i=0;i<2;i++){
        players[i].type=PLAYER;players[i].class=FIGHTER;players[i].fd=(short)i;
        players[i].hpcur=10;players[i].parent_rom=&home;players[i].rom_num=home.rom_num;
        crowd[i].crt=&players[i];crowd[i].next_tag=i?NULL:&crowd[i+1];
    }
    randoms=(random_state){0,326,0};
}
static void spawn(void)
{
    CHECK(hd_perm_origin_register(&ledger,&home,&mobs[0],0,123,1,&id));
}
static hd_perm_death_result death(int terminal,int combat,int credit,int excluded)
{
    return hd_perm_origin_death(&ledger,id,&home,&mobs[0],&players[0],terminal,combat,credit,excluded,7,rng,&randoms);
}
int main(void)
{
    hd_perm_origin_id old,other;
    hd_perm_death_result res;
    unsigned roll;
    setup();
    CHECK(!hd_perm_origin_register(&ledger,&home,&mobs[0],0,123,0,&id));
    CHECK(!hd_perm_origin_register(&ledger,&home,&mobs[0],0,124,1,&id));
    CHECK(!hd_perm_origin_register(&ledger,&home,&mobs[2],2,124,1,&id));
    CHECK(!hd_perm_origin_register(&ledger,&home,&mobs[0],10,123,1,&id));
    spawn();old=id;
    CHECK(!hd_perm_origin_init(&ledger,records,3));
    CHECK(!hd_perm_origin_register(&ledger,&home,&mobs[1],0,123,1,&other));
    CHECK(hd_perm_origin_register(&ledger,&home,&mobs[1],1,123,1,&other));
    CHECK(!hd_perm_origin_register(&ledger,&home,&mobs[0],2,124,1,&id));
    id=old;
    CHECK(!death(1,1,1,0).eligible && randoms.draws==0);
    mobs[0].hpcur=0;
    CHECK(!death(0,1,1,0).eligible && randoms.draws==0);
    res=death(1,1,1,0);CHECK(res.eligible && res.bonus==HD_PERM_CANDY && randoms.draws==1);
    CHECK(!death(1,1,1,0).eligible && randoms.draws==1);
    CHECK(!hd_perm_origin_death(&ledger,id,&home,&mobs[0],&players[1],1,1,1,0,7,rng,&randoms).eligible);
    CHECK(!hd_perm_origin_retire(&ledger,id,0));
    CHECK(hd_perm_origin_retire(&ledger,id,1));
    mobs[0].hpcur=10;spawn();CHECK(id.generation>old.generation && id.instance==old.instance);
    mobs[0].hpcur=0;
    CHECK(!hd_perm_origin_retire(&ledger,old,1));
    CHECK(!hd_perm_origin_death(&ledger,old,&home,&mobs[0],&players[0],1,1,1,0,7,rng,&randoms).eligible);
    CHECK(death(1,1,1,0).eligible && randoms.draws==2);
    setup();spawn();mobs[0].hpcur=0;F_SET(&mobs[0],MCHARM);
    CHECK(!death(1,1,1,0).eligible);F_CLR(&mobs[0],MCHARM);
    CHECK(!death(1,1,1,0).eligible && !randoms.draws);
    setup();spawn();mobs[0].hpcur=0;F_SET(&mobs[0],MTRADE);
    CHECK(!death(1,1,1,0).eligible && !randoms.draws);
    setup();spawn();mobs[0].hpcur=0;players[0].class=CARETAKER;
    CHECK(!death(1,1,1,0).eligible && !randoms.draws);
    setup();spawn();mobs[0].hpcur=0;players[0].parent_rom=&away;players[0].rom_num=away.rom_num;
    CHECK(!death(1,1,1,0).eligible && !randoms.draws);
    setup();spawn();mobs[0].hpcur=0;home.perm_mon[0].misc=999;
    CHECK(!death(1,1,1,0).eligible && !randoms.draws);
    setup();spawn();mobs[0].hpcur=0;CHECK(!death(1,0,1,0).eligible);
    CHECK(!death(1,1,1,0).eligible && !randoms.draws);
    setup();spawn();mobs[0].hpcur=0;CHECK(!death(1,1,0,0).eligible && !randoms.draws);
    setup();spawn();mobs[0].hpcur=0;CHECK(!death(1,1,1,1).eligible && !randoms.draws);
    setup();spawn();mobs[0].hpcur=0;randoms.roll=1;randoms.choice=2;
    res=hd_perm_origin_death(&ledger,id,&home,&mobs[0],&players[0],1,1,1,0,3,rng,&randoms);
    CHECK(res.eligible && res.bonus==HD_PERM_NONE && randoms.draws==2);
    CHECK(!death(1,1,1,0).eligible && randoms.draws==2);
    setup();spawn();mobs[0].hpcur=0;randoms.roll=0;
    res=death(1,1,1,0);CHECK(res.eligible&&res.bonus==HD_PERM_NONE&&randoms.draws==1);
    CHECK(!death(1,1,1,0).eligible);
    setup();spawn();mobs[0].hpcur=0;randoms.roll=1;randoms.choice=3;
    res=death(1,1,1,0);CHECK(res.eligible&&res.bonus==HD_PERM_NONE&&randoms.draws==2);
    /* Every roll traverses the actual claim gate, not just the pure policy. */
    setup();
    for(roll=1;roll<=HD_PERM_ROLL_MAX;roll++){
        mobs[0].hpcur=10;spawn();mobs[0].hpcur=0;
        randoms=(random_state){0,roll,1};
        res=death(1,1,1,0);
        CHECK(res.eligible);
        CHECK(res.bonus==(roll<=25?HD_PERM_ARTIFACT:roll<=325?HD_PERM_FIREWORK:roll<=825?HD_PERM_CANDY:HD_PERM_NONE));
        CHECK(randoms.draws==(roll<=25?2u:1u));
        CHECK(!death(1,1,1,0).eligible);
        CHECK(hd_perm_origin_retire(&ledger,id,1));
    }
    setup(); ledger.capacity=1; spawn();
    CHECK(!hd_perm_origin_register(&ledger,&home,&mobs[1],1,123,1,&other));
    CHECK(hd_perm_origin_retire(&ledger,id,1));
    CHECK(hd_perm_origin_register(&ledger,&home,&mobs[1],1,123,1,&other));
    setup(); ledger.next_generation=UINT64_MAX;
    CHECK(!hd_perm_origin_register(&ledger,&home,&mobs[0],0,123,1,&id));
    printf("%u native permanent origin/death checks passed\n",checks);
    return 0;
}
