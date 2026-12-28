/* Combined disposable replay, not the private production adapter. The
 * fixture owns every object and tag. No network, real players or world IO. */
#include "native_artifact.h"
#include "native_catalog.h"
#include "native_consumables.h"
#include "native_origin.h"
#include "../corpse-deity/policy.h"
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

extern void compute_ac(creature *);
extern void compute_thaco(creature *);
extern int write_crt(int,creature *,char);
extern int read_crt(int,creature *);
extern int write_crt_to_mem(char *,creature *,char);
extern int read_crt_from_mem(char *,creature *);
void merror(const char *msg,int severity){fprintf(stderr,"%s (%d)\n",msg,severity);abort();}
static unsigned checks;
#define CHECK(x) do { ++checks; if(!(x)){fprintf(stderr,"check %u line %d: %s\n",checks,__LINE__,#x);exit(1);} }while(0)
static unsigned messages[PMAX];
void print(int fd,const char *fmt,...)
{
    CHECK(fd>=0&&fd<PMAX&&fmt&&*fmt);
    messages[fd]++;
}
static room here,away;
static creature people[3],mob;
static ctag crowd[3],monster;
static object corpse,reward,normal;
static otag bonus_tag,normal_tag;
static hd_art_runtime runtime;
static hd_perm_origin_registry origins;
static hd_perm_origin_record records[1];
static hd_perm_origin_id origin;
static hd_perm_id lease;
static hd_perm_native_snapshot snapshot;
static struct hd_decay_timer corpse_time,ground_time;
static unsigned draws,roll,choice;
static int catalog_kind,remove_mode,base_ac,base_thaco;
/* Authoritative identity in the fixture is a sidecar, not name/flag. */
static int kind(const object *o,void *ctx)
{
    (void)ctx;
    if(o==&reward&&catalog_kind>=0&&catalog_kind<3)return catalog_kind;
    return HD_ART_ORDINARY;
}
static unsigned count_tag(const otag *t,const object *o)
{
    unsigned n=0,found=0;
    for(;t;t=t->next_tag){CHECK(++n<=3);if(t->obj==o)found++;}
    return found;
}
static int placement(const object *o,enum hd_perm_state state,const creature *p,void *ctx)
{
    (void)ctx;
    if(state==HD_PERM_CORPSE)return o->parent_obj==&corpse&&!o->parent_rom&&!o->parent_crt&&count_tag(corpse.first_obj,o)==1;
    if(state==HD_PERM_GROUND)return o->parent_rom==&here&&!o->parent_obj&&!o->parent_crt&&count_tag(here.first_obj,o)==1;
    if(state==HD_PERM_HELD)return p&&o->parent_crt==p&&!o->parent_obj&&!o->parent_rom&&
        count_tag(p->first_obj,o)+(unsigned)(p->ready[WIELD-1]==o)+(unsigned)(p->ready[SHIELD-1]==o)==1;
    return 0;
}
static void detach(object *o)
{
    otag **link=NULL;
    creature *p=o->parent_crt;
    if(o->parent_obj)link=&o->parent_obj->first_obj;
    else if(o->parent_rom)link=&o->parent_rom->first_obj;
    else if(p){
        unsigned i;
        for(i=0;i<MAXWEAR;i++)if(p->ready[i]==o){
            p->ready[i]=NULL;compute_ac(p);compute_thaco(p);
            goto done;
        }
        link=&p->first_obj;
    }
    CHECK(link);
    while(*link&&(*link)->obj!=o)link=&(*link)->next_tag;
    CHECK(*link);
    *link=(*link)->next_tag;
done:
    o->parent_obj=NULL;o->parent_crt=NULL;o->parent_rom=NULL;
}
static void attach(object *o,otag *tag,enum hd_perm_state state,creature *p)
{
    otag **list;
    CHECK(!o->parent_obj&&!o->parent_crt&&!o->parent_rom);
    if(state==HD_PERM_CORPSE){o->parent_obj=&corpse;list=&corpse.first_obj;}
    else if(state==HD_PERM_GROUND){o->parent_rom=&here;list=&here.first_obj;}
    else {CHECK(state==HD_PERM_HELD&&p);o->parent_crt=p;list=&p->first_obj;}
    tag->obj=o;tag->next_tag=*list;*list=tag;
}
static enum hd_perm_removal move(object *o,enum hd_perm_state target,creature *p,void *ctx)
{
    (void)ctx;
    CHECK(o==&reward);
    detach(o);attach(o,&bonus_tag,target,p);
    return HD_PERM_REMOVED;
}
static enum hd_perm_removal remove_reward(object *o,creature *p,void *ctx)
{
    (void)p;(void)ctx;
    CHECK(o==&reward);
    if(remove_mode!=HD_PERM_REMOVED)return (enum hd_perm_removal)remove_mode;
    detach(o);return HD_PERM_REMOVED;
}
static enum hd_perm_consumable consumable(const object *o,void *ctx)
{
    (void)ctx;
    if(o!=&reward)return HD_CONSUMABLE_OTHER;
    return catalog_kind==HD_CATALOG_CANDY?HD_CONSUMABLE_CANDY:
        catalog_kind==HD_CATALOG_FIREWORK?HD_CONSUMABLE_FIREWORK:HD_CONSUMABLE_INVALID;
}
static int eligible(const creature *p,enum hd_perm_consumable k,int actor,void *ctx)
{
    (void)p;(void)k;(void)actor;(void)ctx;return 1;
}
static int consume(creature *p,object *o,void *ctx)
{
    if(!placement(o,HD_PERM_HELD,p,ctx)||remove_mode!=HD_PERM_REMOVED)return 0;
    detach(o);o->shotscur=0;return 1;
}
static unsigned rng(unsigned lo,unsigned hi,void *ctx)
{
    (void)ctx;++draws;
    if(lo==1&&hi==HD_PERM_ROLL_MAX)return roll;
    CHECK(lo==0&&hi==HD_PERM_ARTIFACT_COUNT-1);return choice;
}
static void setup(void)
{
    unsigned i;
    memset(&here,0,sizeof here);memset(&away,0,sizeof away);memset(&mob,0,sizeof mob);
    memset(people,0,sizeof people);memset(crowd,0,sizeof crowd);
    memset(&corpse,0,sizeof corpse);memset(&reward,0,sizeof reward);memset(&normal,0,sizeof normal);
    memset(&runtime,0,sizeof runtime);memset(&origins,0,sizeof origins);
    memset(&corpse_time,0,sizeof corpse_time);memset(&ground_time,0,sizeof ground_time);
    memset(messages,0,sizeof messages);
    catalog_kind=-1;remove_mode=HD_PERM_REMOVED;draws=0;roll=1;choice=0;
    CHECK(hd_art_init(&runtime,1,1,kind,placement,NULL));
    CHECK(hd_perm_origin_init(&origins,records,1));
    here.rom_num=1000;away.rom_num=1001;here.perm_mon[0].misc=33;
    here.first_ply=crowd;here.first_mon=&monster;monster.crt=&mob;monster.next_tag=NULL;
    mob.type=MONSTER;mob.hpcur=mob.hpmax=10;mob.parent_rom=&here;mob.rom_num=1000;
    F_SET(&mob,MPERMT);
    for(i=0;i<3;i++){
        creature *p=&people[i];p->type=PLAYER;p->fd=(short)i;p->class=FIGHTER;p->level=10;
        p->hpcur=20;p->hpmax=100;p->gold=123;p->experience=456;p->mpcur=5;
        p->strength=p->dexterity=10;p->parent_rom=i==2?&away:&here;p->rom_num=p->parent_rom->rom_num;
        crowd[i].crt=p;crowd[i].next_tag=i==0?&crowd[1]:NULL;
    }
    away.first_ply=&crowd[2];people[1].hpcur=95;
    compute_ac(&people[0]);compute_thaco(&people[0]);base_ac=people[0].armor;base_thaco=people[0].thaco;
    strcpy(normal.name,"ordinary loot");normal.value=12;
    attach(&normal,&normal_tag,HD_PERM_CORPSE,NULL);
}
static hd_perm_death_result death(unsigned r,unsigned c,int combat)
{
    roll=r;choice=c;
    mob.hpcur=10;
    CHECK(hd_perm_origin_register(&origins,&here,&mob,0,33,1,&origin));
    mob.hpcur=0;
    return hd_perm_origin_death(&origins,origin,&here,&mob,&people[0],1,combat,1,0,
        hd_perm_available_mask(&runtime.leases),rng,NULL);
}
static void no_repeat(void)
{
    unsigned prior=draws;
    CHECK(!hd_perm_origin_death(&origins,origin,&here,&mob,&people[0],1,1,1,0,7,rng,NULL).eligible);
    CHECK(draws==prior);CHECK(hd_perm_origin_retire(&origins,origin,1));
}
static void issue(hd_perm_death_result result)
{
    CHECK(result.eligible&&result.bonus!=HD_PERM_NONE);
    catalog_kind=result.bonus==HD_PERM_ARTIFACT?(int)result.artifact_choice:
        result.bonus==HD_PERM_CANDY?HD_CATALOG_CANDY:HD_CATALOG_FIREWORK;
    if(catalog_kind<3)CHECK(hd_art_begin(&runtime,(unsigned)catalog_kind,&lease));
    CHECK(hd_perm_catalog_object((enum hd_perm_catalog_kind)catalog_kind,&reward));
    attach(&reward,&bonus_tag,HD_PERM_CORPSE,NULL);
    if(catalog_kind<3)CHECK(hd_art_bind_corpse(&runtime,lease,&reward));
    CHECK(corpse.first_obj==&bonus_tag&&bonus_tag.next_tag==&normal_tag);
    CHECK(hd_decay_start(&corpse_time,1,HD_MONSTER_CORPSE,100));
}
static void release(uint64_t now)
{
    CHECK(hd_decay_poll(&corpse_time,1,now)==HD_RELEASE_CORPSE);
    if(catalog_kind<3)CHECK(hd_art_move_ground(&runtime,lease,&reward,move));
    else CHECK(move(&reward,HD_PERM_GROUND,NULL,NULL)==HD_PERM_REMOVED);
    detach(&normal);attach(&normal,&normal_tag,HD_PERM_GROUND,NULL);
    CHECK(!corpse.first_obj&&count_tag(here.first_obj,&reward)==1&&count_tag(here.first_obj,&normal)==1);
    CHECK(hd_decay_finish(&corpse_time,1,HD_DECAY_COMMITTED));
    CHECK(hd_decay_start(&ground_time,2,HD_MONSTER_LOOT,now));
}
static void pickup(int ground)
{
    creature *p=&people[0];
    if(catalog_kind<3)CHECK(hd_art_pickup(&runtime,lease,&reward,p,10,20,move));
    else CHECK(move(&reward,HD_PERM_HELD,p,NULL)==HD_PERM_REMOVED);
    if(ground)CHECK(hd_decay_cancel(&ground_time,2));
    CHECK(placement(&reward,HD_PERM_HELD,p,NULL));
}
static void check_decoded(creature *p)
{
    otag *t=p->first_obj;
    CHECK(t&&t->obj&&!strcmp(t->obj->name,"ordinary loot")&&t->obj->value==12&&!t->next_tag);
    CHECK(p->armor==base_ac&&p->thaco==base_thaco&&p->gold==123&&p->experience==456);
    free(t->obj);free(t);
}
static void save_roundtrip(void)
{
    creature decoded;char buf[65536],path[]="/tmp/hd-perm-replay.XXXXXX";
    int n,fd;
    CHECK(hd_perm_native_snapshot_build(&people[0],&snapshot,hd_art_save_classify,&runtime));
    CHECK(snapshot.omitted==1&&snapshot.roots==1);
    n=write_crt_to_mem(buf,&snapshot.player,0);CHECK(n>0);
    CHECK(!memmem(buf,(size_t)n,reward.name,strlen(reward.name)));
    CHECK(read_crt_from_mem(buf,&decoded)==n);check_decoded(&decoded);
    fd=mkstemp(path);CHECK(fd>=0&&!unlink(path));CHECK(write_crt(fd,&snapshot.player,0)==0);
    CHECK(lseek(fd,0,SEEK_SET)==0&&read_crt(fd,&decoded)==0);check_decoded(&decoded);CHECK(!close(fd));
}
int main(void)
{
    unsigned k,a;
    hd_perm_death_result result;
    setup();F_CLR(&mob,MPERMT);CHECK(!hd_perm_origin_register(&origins,&here,&mob,0,33,1,&origin));CHECK(!draws);
    setup();CHECK(!death(1,0,0).eligible&&!draws);no_repeat();
    setup();result=death(826,0,1);CHECK(result.eligible&&result.bonus==HD_PERM_NONE&&draws==1);no_repeat();
    for(k=0;k<3;k++){
        creature *p=&people[0];
        unsigned slot;
        setup();if(k==2){p->class=MAGE;compute_ac(p);compute_thaco(p);base_ac=p->armor;base_thaco=p->thaco;}
        result=death(1,k,1);CHECK(result.bonus==HD_PERM_ARTIFACT&&draws==2);issue(result);no_repeat();
        /* No redraw while the same unique item is in its corpse. */
        result=death(1,k,1);CHECK(result.eligible&&result.bonus==HD_PERM_NONE&&draws==4);no_repeat();
        CHECK(hd_decay_poll(&corpse_time,1,159)==HD_DECAY_NOT_DUE);
        release(160);CHECK(hd_decay_poll(&ground_time,2,459)==HD_DECAY_NOT_DUE);
        pickup(1);CHECK(hd_decay_poll(&ground_time,2,460)==HD_DECAY_NOT_DUE);
        detach(&normal);attach(&normal,&normal_tag,HD_PERM_HELD,p);
        for(a=HD_PERM_EQUIP;a<=HD_PERM_STEAL;a++)CHECK(hd_art_gate(&runtime,&reward,p,10,20,(enum hd_perm_action)a)==(a<=HD_PERM_USE));
        CHECK(!hd_art_gate(&runtime,&reward,p,10,21,HD_PERM_EQUIP));
        CHECK(!hd_perm_native_storage_allowed(&reward,hd_art_save_classify,&runtime));
        CHECK(hd_perm_native_storage_allowed(&normal,hd_art_save_classify,&runtime));
        slot=(unsigned)reward.wearflag-1;
        CHECK(slot<MAXWEAR&&(slot==WIELD-1||slot==SHIELD-1));
        CHECK(F_ISSET(&reward,OCLSEL+p->class));detach(&reward);reward.parent_crt=p;p->ready[slot]=&reward;
        compute_ac(p);compute_thaco(p);
        CHECK(k==1?p->armor==base_ac-25:p->thaco==base_thaco-(k==0?5:4));
        CHECK(!hd_perm_native_snapshot_build(p,&snapshot,hd_art_save_classify,&runtime));
        /* Simulated private save normalization: actual native stat
         * calculation and detached serializer, without a production hook. */
        detach(&reward);attach(&reward,&bonus_tag,HD_PERM_HELD,p);
        CHECK(p->armor==base_ac&&p->thaco==base_thaco);save_roundtrip();
        CHECK(placement(&reward,HD_PERM_HELD,p,NULL));
        result=death(1,k,1);CHECK(result.eligible&&result.bonus==HD_PERM_NONE);no_repeat();
        /* Expire from worn state, retaining ordinary loot. */
        detach(&reward);reward.parent_crt=p;p->ready[slot]=&reward;compute_ac(p);compute_thaco(p);
        CHECK(!hd_art_expire(&runtime,lease,&reward,p,10,21,remove_reward));
        CHECK(hd_art_expire(&runtime,lease,&reward,p,10,20,remove_reward));
        CHECK(!p->ready[slot]&&p->armor==base_ac&&p->thaco==base_thaco&&p->first_obj==&normal_tag);
        CHECK(hd_perm_available_mask(&runtime.leases)==7);
        result=death(1,k,1);CHECK(result.bonus==HD_PERM_ARTIFACT);no_repeat();
    }
    /* Direct corpse pickup keeps remaining ordinary loot in the corpse,
     * and only a successful interaction extends the corpse timer. */
    setup();issue(death(1,0,1));no_repeat();pickup(0);
    CHECK(corpse.first_obj==&normal_tag&&hd_decay_touch(&corpse_time,1,130));
    CHECK(hd_decay_poll(&corpse_time,1,189)==HD_DECAY_NOT_DUE);
    CHECK(hd_decay_manual_loot(&corpse_time,1,189)==HD_RELEASE_CORPSE);
    detach(&normal);attach(&normal,&normal_tag,HD_PERM_GROUND,NULL);
    CHECK(hd_decay_finish(&corpse_time,1,HD_DECAY_COMMITTED));
    CHECK(hd_decay_poll(&corpse_time,1,190)==HD_DECAY_NOT_DUE);
    remove_mode=HD_PERM_NOT_REMOVED;
    CHECK(!hd_art_expire(&runtime,lease,&reward,&people[0],10,20,remove_reward));
    CHECK(hd_art_gate(&runtime,&reward,&people[0],10,20,HD_PERM_EQUIP));
    remove_mode=HD_PERM_REMOVED;
    CHECK(hd_art_expire(&runtime,lease,&reward,&people[0],10,20,remove_reward));
    CHECK(here.first_obj==&normal_tag);
    /* Idle corpse release, ground expiry, and lease reclamation. */
    setup();issue(death(1,0,1));no_repeat();CHECK(hd_decay_touch(&corpse_time,1,130));
    CHECK(hd_decay_poll(&corpse_time,1,160)==HD_DECAY_NOT_DUE);release(190);
    CHECK(hd_decay_poll(&ground_time,2,489)==HD_DECAY_NOT_DUE);
    CHECK(hd_decay_poll(&ground_time,2,490)==HD_REMOVE_LOOT);
    CHECK(hd_art_expire(&runtime,lease,&reward,NULL,0,0,remove_reward));
    CHECK(hd_decay_finish(&ground_time,2,HD_DECAY_COMMITTED));
    CHECK(here.first_obj==&normal_tag&&hd_perm_available_mask(&runtime.leases)==7);
    /* If destruction is uncertain, neither the timer nor unique slot retries. */
    setup();issue(death(1,0,1));no_repeat();release(160);
    CHECK(hd_decay_poll(&ground_time,2,460)==HD_REMOVE_LOOT);remove_mode=HD_PERM_UNCERTAIN;
    CHECK(!hd_art_expire(&runtime,lease,&reward,NULL,0,0,remove_reward));
    CHECK(hd_decay_finish(&ground_time,2,HD_DECAY_UNCERTAIN));
    CHECK(hd_decay_poll(&ground_time,2,461)==HD_DECAY_NOT_DUE);
    CHECK(!(hd_perm_available_mask(&runtime.leases)&1));
    result=death(1,0,1);CHECK(result.eligible&&result.bonus==HD_PERM_NONE);no_repeat();
    /* Consumables go through the same origin/catalog/physical loot path. */
    for(k=0;k<2;k++){
        setup();issue(death(k?26:326,0,1));no_repeat();
        release(160);pickup(1);
        remove_mode=HD_PERM_NOT_REMOVED;
        CHECK(hd_perm_use_consumable(&people[0],&reward,1,consumable,eligible,consume,NULL)==HD_REWARD_REFUSED);
        CHECK(people[0].hpcur==20&&people[1].hpcur==95&&reward.shotscur==1&&!messages[0]);
        remove_mode=HD_PERM_REMOVED;
        CHECK(hd_perm_use_consumable(&people[0],&reward,1,consumable,eligible,consume,NULL)==HD_REWARD_USED);
        CHECK(!reward.shotscur&&!people[0].first_obj&&here.first_obj==&normal_tag);
        CHECK(people[0].hpcur==(k?20:60)&&people[1].hpcur==(k?95:100)&&people[2].hpcur==20);
        CHECK(messages[0]==1&&messages[1]==1&&!messages[2]);
        CHECK(people[0].gold==123&&people[0].experience==456&&people[0].mpcur==5);
        CHECK(hd_perm_use_consumable(&people[0],&reward,1,consumable,eligible,consume,NULL)==HD_REWARD_REFUSED);
    }
    printf("%u combined permanent reward lifecycle replay checks passed\n",checks);
    return 0;
}
