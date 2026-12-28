#include "native_delivery.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <limits.h>
#define CHECK(x) do{++checks;if(!(x)){fprintf(stderr,"FAIL %u line %d: %s\n",checks,__LINE__,#x);exit(1);}}while(0)
static unsigned checks,roll_value,roll_choice,roll_calls,notices,expired,commits,consumes,prints;
static int cap,placement_ok,commit_mode,consume_mode,temp_mode,remove_mode,fenced;
static creature p,q;
static room home;
static ctag tags[2];
static hd_reward_runtime rt;
static object *leaked;
void print(int fd,const char *fmt,...){(void)fd;(void)fmt;++prints;}
static unsigned random_roll(unsigned lo,unsigned hi,void *ctx)
{
    (void)ctx;++roll_calls;
    return lo==1&&hi==10000?roll_value:lo==0&&hi==2?roll_choice:UINT_MAX;
}
static int bind(object *o,const creature *a,void *ctx){(void)o;(void)a;(void)ctx;return 1;}
static int capacity(const creature *a,const object *o,void *ctx)
{(void)a;(void)o;(void)ctx;return cap&&!fenced;}
static int placed(const creature *a,const object *o,void *ctx)
{
    unsigned i,count=0;const otag *t;(void)ctx;
    if(!placement_ok||!a||!o)return 0;
    for(t=a->first_obj;t;t=t->next_tag)if(t->obj==o)count++;
    for(i=0;i<MAXWEAR;i++)if(a->ready[i]==o)count++;
    return count==1&&o->parent_crt==a&&!o->parent_obj&&!o->parent_rom;
}
static void attach(creature *a,object *o)
{
    otag *t=calloc(1,sizeof(otag));CHECK(t);o->parent_crt=a;t->obj=o;t->next_tag=a->first_obj;a->first_obj=t;
}
static void drop_exact(creature *a,object *o)
{
    otag **link=&a->first_obj,*t;unsigned i;int found=0;
    while((t=*link)&&t->obj!=o)link=&t->next_tag;
    if(t){*link=t->next_tag;free(t);found=1;}
    for(i=0;i<MAXWEAR;i++)if(a->ready[i]==o){a->ready[i]=NULL;found++;}
    CHECK(found==1);
    hd_reward_destroyed(&rt,o);free(o);
}
static enum hd_reward_transaction award_common(creature *a,object *o,void *ctx)
{
    (void)ctx;
    if(commit_mode==HD_REWARD_UNCERTAIN){fenced=1;leaked=o;return HD_REWARD_UNCERTAIN;}
    if(commit_mode==HD_REWARD_NO_COMMIT)return HD_REWARD_NO_COMMIT;
    attach(a,o);++commits;return HD_REWARD_COMMITTED;
}
static enum hd_reward_transaction consume_common(creature *a,object *o,void *ctx)
{
    (void)ctx;
    if(consume_mode==HD_REWARD_UNCERTAIN){fenced=1;return HD_REWARD_UNCERTAIN;}
    if(consume_mode==HD_REWARD_NO_COMMIT)return HD_REWARD_NO_COMMIT;
    drop_exact(a,o);++consumes;return HD_REWARD_COMMITTED;
}
static enum hd_reward_transaction attach_temp(creature *a,object *o,void *ctx)
{
    (void)ctx;if(temp_mode==HD_REWARD_UNCERTAIN){leaked=o;return HD_REWARD_UNCERTAIN;}
    if(temp_mode==HD_REWARD_NO_COMMIT)return HD_REWARD_NO_COMMIT;
    attach(a,o);return HD_REWARD_COMMITTED;
}
static enum hd_reward_transaction remove_temp(creature *a,object *o,void *ctx)
{
    (void)ctx;
    if(remove_mode==HD_REWARD_UNCERTAIN)return HD_REWARD_UNCERTAIN;
    if(remove_mode==HD_REWARD_NO_COMMIT)return HD_REWARD_NO_COMMIT;
    drop_exact(a,o);return HD_REWARD_COMMITTED;
}
static int eligible(const creature *a,enum hd_perm_consumable k,int actor,void *ctx)
{(void)a;(void)k;(void)actor;(void)ctx;return !fenced;}
static void notice(creature *a,enum hd_perm_catalog_kind k,int exp,void *ctx)
{(void)a;(void)k;(void)ctx;if(exp)++expired;else ++notices;}
static const hd_reward_ops ops={random_roll,bind,capacity,placed,eligible,award_common,consume_common,attach_temp,remove_temp,notice};
static void cleanup(void)
{
    while(p.first_obj)drop_exact(&p,p.first_obj->obj);
    while(q.first_obj)drop_exact(&q,q.first_obj->obj);
    if(p.ready[0])drop_exact(&p,p.ready[0]);
    free(leaked);leaked=NULL;
}
static void reset(void)
{
    cleanup();memset(&rt,0,sizeof rt);memset(&p,0,sizeof p);memset(&q,0,sizeof q);memset(&home,0,sizeof home);memset(tags,0,sizeof tags);
    strcpy(p.name,"Smokehero");strcpy(q.name,"Scout");
    p.type=q.type=PLAYER;p.class=q.class=FIGHTER;p.fd=1;q.fd=2;
    p.hpmax=q.hpmax=100;p.hpcur=q.hpcur=20;p.parent_rom=q.parent_rom=&home;
    home.rom_num=p.rom_num=q.rom_num=300;
    home.first_ply=tags;tags[0].crt=&p;tags[0].next_tag=&tags[1];tags[1].crt=&q;
    cap=placement_ok=1;
    commit_mode=consume_mode=temp_mode=remove_mode=HD_REWARD_COMMITTED;
    fenced=0;roll_value=1;roll_choice=0;roll_calls=notices=expired=commits=consumes=prints=0;
    CHECK(!hd_reward_runtime_init(&rt,&ops,NULL,123,0));
    CHECK(hd_reward_runtime_init(&rt,&ops,NULL,123,1));
    CHECK(!hd_reward_runtime_init(&rt,&ops,NULL,123,1));
}
int main(void)
{
    object *o,copy,ordinary={0};uint64_t serial,epoch;unsigned i,a=0,c=0,f=0,n=0;
    hd_perm_native_snapshot *snapshot=calloc(1,sizeof *snapshot);CHECK(snapshot);
    reset();
    CHECK(hd_reward_deliver(&rt,&p)==HD_REWARD_AWARD_DELIVERED);
    o=p.first_obj->obj;
    CHECK(hd_reward_marker_kind(o,&serial,&epoch)==HD_CATALOG_BLADE&&serial==1&&epoch==123);
    CHECK(hd_reward_artifact_access(&rt,&p,o));
    CHECK(!hd_reward_artifact_access(&rt,&q,o));
    CHECK(!hd_reward_transfer_allowed(o)&&hd_reward_transfer_allowed(&ordinary));
    copy=*o;CHECK(!hd_reward_artifact_access(&rt,&p,&copy));
    CHECK(hd_reward_save_classify(o,NULL)==HD_NATIVE_TEMPORARY);
    CHECK(hd_perm_native_snapshot_build(&p,snapshot,hd_reward_save_classify,NULL)&&snapshot->omitted==1&&snapshot->retained==0);
    copy.use_output[HD_REWARD_TAG_OFFSET]^=1;CHECK(hd_reward_marker_kind(&copy,NULL,NULL)==HD_REWARD_BAD_MARK);
    CHECK(hd_reward_save_classify(&copy,NULL)==HD_NATIVE_UNKNOWN);
    CHECK(hd_reward_deliver(&rt,&p)==HD_REWARD_AWARD_NONE&&roll_calls==4&&notices==1);
    /* No timed restriction: repeated access never consumes a time/use clock. */
    for(i=0;i<1000;i++)CHECK(hd_reward_artifact_access(&rt,&p,o));
    /* Death during a connected session does not release or remove the gear. */
    p.hpcur=0;CHECK(!hd_reward_artifact_access(&rt,&p,o)&&rt.slots[0].state==HD_REWARD_SLOT_ACTIVE&&p.first_obj->obj==o);
    p.hpcur=20;CHECK(hd_reward_artifact_access(&rt,&p,o));
    /* Actual worn pointer: logout expiry works without unequipping manually. */
    free(p.first_obj);p.first_obj=NULL;p.ready[0]=o;
    hd_reward_owner_end(&rt,&p);
    CHECK(!p.ready[0]&&rt.slots[0].state==HD_REWARD_SLOT_EMPTY&&expired==1);
    CHECK(hd_reward_deliver(&rt,&p)==HD_REWARD_AWARD_DELIVERED&&rt.slots[0].serial==2);
    hd_reward_owner_end(&rt,&p);CHECK(!p.first_obj&&expired==2);
    reset();roll_value=325;CHECK(hd_reward_deliver(&rt,&p)==HD_REWARD_AWARD_DELIVERED);
    CHECK(hd_reward_marker_kind(p.first_obj->obj,NULL,NULL)==HD_CATALOG_FIREWORK);
    CHECK(hd_reward_native_use(&rt,&p,p.first_obj->obj,0)==HD_REWARD_REFUSED&&!consumes);
    CHECK(hd_reward_native_use(&rt,&p,p.first_obj->obj,1)==HD_REWARD_USED&&consumes==1&&prints==2&&!p.first_obj);
    reset();roll_value=326;CHECK(hd_reward_deliver(&rt,&p)==HD_REWARD_AWARD_DELIVERED);
    o=p.first_obj->obj;CHECK(hd_reward_save_classify(o,NULL)==HD_NATIVE_ORDINARY&&!hd_reward_transfer_allowed(o));
    CHECK(hd_perm_native_snapshot_build(&p,snapshot,hd_reward_save_classify,NULL)&&snapshot->retained==1&&snapshot->omitted==0);
    CHECK(hd_reward_marker_kind(&snapshot->objects[0],NULL,NULL)==HD_CATALOG_CANDY);
    consume_mode=HD_REWARD_NO_COMMIT;CHECK(hd_reward_native_use(&rt,&p,o,1)==HD_REWARD_REFUSED&&p.hpcur==20&&q.hpcur==20&&!consumes);
    consume_mode=HD_REWARD_COMMITTED;CHECK(hd_reward_native_use(&rt,&p,o,1)==HD_REWARD_USED&&p.hpcur==60&&q.hpcur==60&&!p.first_obj);
    reset();roll_value=826;CHECK(hd_reward_deliver(&rt,&p)==HD_REWARD_AWARD_NONE&&roll_calls==1);
    roll_value=0;CHECK(hd_reward_deliver(&rt,&p)==HD_REWARD_AWARD_REFUSED);
    roll_value=1;roll_choice=UINT_MAX;CHECK(hd_reward_deliver(&rt,&p)==HD_REWARD_AWARD_REFUSED);
    p.class=CARETAKER;i=roll_calls;CHECK(hd_reward_deliver(&rt,&p)==HD_REWARD_AWARD_REFUSED&&roll_calls==i);
    reset();roll_value=326;cap=0;CHECK(hd_reward_deliver(&rt,&p)==HD_REWARD_AWARD_REFUSED&&!p.first_obj&&!commits);
    cap=1;commit_mode=HD_REWARD_NO_COMMIT;CHECK(hd_reward_deliver(&rt,&p)==HD_REWARD_AWARD_REFUSED&&!p.first_obj&&!commits);
    commit_mode=HD_REWARD_UNCERTAIN;CHECK(hd_reward_deliver(&rt,&p)==HD_REWARD_AWARD_UNCERTAIN&&!p.first_obj&&fenced);
    CHECK(hd_reward_deliver(&rt,&p)==HD_REWARD_AWARD_REFUSED);
    reset();roll_value=326;CHECK(hd_reward_deliver(&rt,&p)==HD_REWARD_AWARD_DELIVERED);
    consume_mode=HD_REWARD_UNCERTAIN;CHECK(hd_reward_native_use(&rt,&p,p.first_obj->obj,1)==HD_REWARD_REFUSED&&fenced&&p.hpcur==20&&!prints);
    CHECK(hd_reward_native_use(&rt,&p,p.first_obj->obj,1)==HD_REWARD_REFUSED&&!prints);
    reset();temp_mode=HD_REWARD_NO_COMMIT;CHECK(hd_reward_deliver(&rt,&p)==HD_REWARD_AWARD_REFUSED&&rt.slots[0].state==HD_REWARD_SLOT_EMPTY);
    temp_mode=HD_REWARD_UNCERTAIN;CHECK(hd_reward_deliver(&rt,&p)==HD_REWARD_AWARD_UNCERTAIN&&rt.slots[0].state==HD_REWARD_SLOT_BLOCKED);
    CHECK(hd_reward_deliver(&rt,&q)==HD_REWARD_AWARD_NONE);
    reset();CHECK(hd_reward_deliver(&rt,&p)==HD_REWARD_AWARD_DELIVERED);
    o=p.first_obj->obj;remove_mode=HD_REWARD_NO_COMMIT;hd_reward_owner_end(&rt,&p);
    CHECK(rt.slots[0].state==HD_REWARD_SLOT_BLOCKED&&!hd_reward_artifact_access(&rt,&p,o));
    drop_exact(&p,o);CHECK(rt.slots[0].state==HD_REWARD_SLOT_BLOCKED);
    reset();CHECK(hd_reward_deliver(&rt,&p)==HD_REWARD_AWARD_DELIVERED);
    { hd_reward_runtime other={0};CHECK(!hd_reward_runtime_init(&other,&ops,NULL,0,1));
      CHECK(hd_reward_runtime_init(&other,&ops,NULL,456,1));
      CHECK(!hd_reward_artifact_access(&other,&p,p.first_obj->obj)); }
    reset();
    /* Full exclusive distribution through the actual catalog allocator. */
    for(i=1;i<=10000;i++){
        enum hd_reward_award_result r;roll_value=i;roll_choice=i%3;
        r=hd_reward_deliver(&rt,&p);
        if(i<=825){
            int k;CHECK(r==HD_REWARD_AWARD_DELIVERED&&p.first_obj);
            k=hd_reward_marker_kind(p.first_obj->obj,NULL,NULL);
            if(k<3)++a;else if(k==HD_CATALOG_CANDY)++c;else if(k==HD_CATALOG_FIREWORK)++f;
            drop_exact(&p,p.first_obj->obj);
        }else{CHECK(r==HD_REWARD_AWARD_NONE&&!p.first_obj);++n;}
    }
    CHECK(a==25&&c==500&&f==300&&n==9175&&roll_calls==10025);
    cleanup();free(snapshot);
    printf("Native reward delivery: %u checks passed; 25 artifact, 500 candy, 300 firework, 9175 no reward.\n",checks);
    return 0;
}
