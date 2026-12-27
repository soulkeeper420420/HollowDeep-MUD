/* HollowDeep-only provisioning candidate; survival effects selectable separately.
 * Explicit selectors; never install while release gate remains open. */
#include "mstruct.h"
#include "mextern.h"
#include "hd_player_store.h"
#include "provision_native.h"
#include "provision_clock.h"
#include "hollowdeep_home.h"
#include "hollowdeep_remort.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <stdint.h>
#include "provision_fence.inc"

#define HPV_DATA "hollowdeep-data"
#define HPV_TAGS 256
#define HPV_FOOD 1800U
#define HPV_WATER 1800U
static int hpv_process_fenced;
extern int hd_staff_hunt_eligible(creature *);
struct hpv_session {
    creature *player;
    char name[80];
    hd_provision_clock clock;
    int initialized;
    int blocked;
};
static struct hpv_session hpv_sessions[PMAX];

static uint64_t hpv_now(void) {
    struct timespec ts;
    return clock_gettime(CLOCK_MONOTONIC,&ts)||ts.tv_sec<0?UINT64_MAX:(uint64_t)ts.tv_sec;
}
static int hpv_authenticated(creature *p) {
    return p&&p->type==PLAYER&&p->fd>=0&&p->fd<PMAX&&Ply[p->fd].ply==p&&p->parent_rom;
}
static struct hpv_session *hpv_session(creature *p) {
    struct hpv_session *s;
    if(!hpv_authenticated(p))return NULL;
    s=&hpv_sessions[p->fd];
    return s->player==p&&!strncmp(s->name,p->name,sizeof s->name)?s:NULL;
}
void hd_provision_session_start(creature *p) {
    struct hpv_session *s;uint64_t now;
    if(!hpv_authenticated(p))return;
    s=&hpv_sessions[p->fd];memset(s,0,sizeof *s);
    s->player=p;snprintf(s->name,sizeof s->name,"%s",p->name);
    if((now=hpv_now())!=UINT64_MAX)hd_provision_clock_start(&s->clock,now);
}
void hd_provision_session_stop(creature *p) {
    if(p&&p->fd>=0&&p->fd<PMAX&&hpv_sessions[p->fd].player==p)
        memset(&hpv_sessions[p->fd],0,sizeof hpv_sessions[p->fd]);
}
static int hpv_paused(void) {return hpv_process_fenced||hpv_pending(HPV_DATA)!=0;}
static int hpv_eligible(creature *p) {
    return hpv_authenticated(p)&&p->hpcur>0&&p->level>0&&p->class<CARETAKER&&
      !hd_remort_pending_reload(p)&&!hd_home_pending_reload(p)&&hd_staff_hunt_eligible(p);
}
static int hpv_read(creature *p,char raw[65],hd_provision_state *s) {
    int r=hd_store_read_provision(p->name,raw);
    return r==1&&!hd_provision_decode(raw,s)?-1:r;
}

/* Server-created fixed identity payload: player-owned, single use,
 * no value or combat stats. Never match only the editable display name. */
static int hpv_make(object *o,creature *p,enum hd_provision_kind kind) {
    int n;const char *what=kind==HD_PROVISION_FOOD?"food":"water";
    if(kind!=HD_PROVISION_FOOD&&kind!=HD_PROVISION_WATER)return 0;
    memset(o,0,sizeof *o);
    strcpy(o->name,kind==HD_PROVISION_FOOD?"a trail ration":"a sealed waterskin");
    strcpy(o->description,kind==HD_PROVISION_FOOD?"A wrapped ration from the HollowDeep provision station.":"A sealed waterskin from the HollowDeep provision station.");
    strcpy(o->key[0],kind==HD_PROVISION_FOOD?"ration":"waterskin");
    strcpy(o->key[1],"provision");
    n=snprintf(o->use_output,sizeof o->use_output,"HDP1:%s:%s",p->name,what);
    if(n<0||n>=(int)sizeof o->use_output)return 0;
    o->type=MISC;o->weight=1;o->shotscur=o->shotsmax=1;
    return 1;
}
static int hpv_matches(object *o,creature *p,enum hd_provision_kind kind) {
    object expected;
    return o&&hpv_make(&expected,p,kind)&&
      !memcmp(o->name,expected.name,sizeof o->name)&&
      !memcmp(o->key,expected.key,sizeof o->key)&&
      !memcmp(o->use_output,expected.use_output,sizeof o->use_output)&&
      o->type==MISC&&o->weight==1&&o->value==0&&o->shotscur==1&&o->shotsmax==1&&
      !o->wearflag&&!o->adjustment&&!o->armor&&!o->magicpower&&!o->magicrealm&&!o->special&&
      !o->questnum&&!o->ndice&&!o->sdice&&!o->pdice&&!o->first_obj&&
      !memcmp(o->flags,expected.flags,sizeof o->flags);
}
static otag *hpv_find(creature *p,enum hd_provision_kind kind) {
    otag *tag;unsigned count=0;
    for(tag=p->first_obj;tag&&count++<HPV_TAGS;tag=tag->next_tag)
        if(hpv_matches(tag->obj,p,kind))return tag;
    return NULL;
}
/* Starter room (native character creation starts at 1); Oceancrest Main
 * Street 1005; native respawn room 50. Do not provision in harmful/fire/underwater rooms. */
static int hpv_station(creature *p) {
    room *r=p->parent_rom;
    return r&&(r->rom_num==1||r->rom_num==50||r->rom_num==1005)&&
      !F_ISSET(r,RPHARM)&&!F_ISSET(r,RFIRER)&&!F_ISSET(r,RWATER);
}
static void hpv_insert(creature *p,otag *tag) {
    otag **pos=&p->first_obj;object *item=tag->obj;
    while(*pos) {
        int n=strcmp((*pos)->obj->name,item->name);
        if(n>0||(!n&&(*pos)->obj->adjustment>item->adjustment))break;
        pos=&(*pos)->next_tag;
    }
    item->parent_crt=p;tag->next_tag=*pos;*pos=tag;
}
/* One native CAS and full snapshot. Prepare all list storage before save.
 * Outcome 1: verified; 0: rejected without commit; -1: paused/uncertain.
 * A known rename adopts the staged inventory even if fsync/readback failed;
 * durable intent prevents any repeat until operator reconciliation. */
static int hpv_commit(creature *p,const char *old,const hd_provision_state *next,
                      otag *consume,unsigned pack,unsigned damage) {
    creature snapshot=*p;otag copied[HPV_TAGS],worn[MAXWEAR],*tag,*head=NULL,**tail=&head;
    otag *grant[2]={NULL,NULL};object *item;unsigned i,n=0,walked=0,removed=0,grants=0;
    int r,rd,known,result=0,weight,limit,count;char proposed[65],seen[65],intent[256];
    struct hpv_fence fence;
    if(hpv_paused()||!hd_provision_encode(next,proposed))return -1;
    if(consume&&pack)return 0;
    if(damage){if(p->hpcur<=0||pack||consume)return 0;
        snapshot.hpcur=damage>=(unsigned)p->hpcur?1:p->hpcur-(int)damage;}
    for(tag=p->first_obj;tag;tag=tag->next_tag) {
        if(n>=HPV_TAGS||walked++>=HPV_TAGS)return 0;
        if(tag==consume){++removed;continue;}
        copied[n].obj=tag->obj;copied[n].next_tag=NULL;
        *tail=&copied[n];tail=&copied[n++].next_tag;
    }
    if(consume&&removed!=1U)return 0;
    if(pack) {
        count=count_inv(p,0);weight=weight_ply(p);limit=max_weight(p);
        for(i=0;i<MAXWEAR;++i)if(p->ready[i])++count;
        for(i=0;i<2U;++i)if(pack&(1U<<i))++grants;
        if(count<0||weight<0||limit<weight||count>(80-(int)grants)||limit-weight<(int)grants)return 0;
        for(i=0;i<2U;++i)if(pack&(1U<<i)){
            if(n>=HPV_TAGS)goto done;
            grant[i]=calloc(1,sizeof *grant[i]);item=calloc(1,sizeof *item);
            if(!grant[i]||!item){free(item);goto done;}
            grant[i]->obj=item;
            if(!hpv_make(item,p,(enum hd_provision_kind)(i+1U)))goto done;
            copied[n].obj=item;copied[n].next_tag=NULL;*tail=&copied[n];tail=&copied[n++].next_tag;
        }
    }
    snapshot.first_obj=head;
    for(i=0;i<MAXWEAR;++i)if(snapshot.ready[i]) {
        worn[i].obj=snapshot.ready[i];worn[i].next_tag=snapshot.first_obj;
        snapshot.first_obj=&worn[i];snapshot.ready[i]=NULL;
    }
    r=snprintf(intent,sizeof intent,"HDPROV-PENDING1\n%s\n%s\n%s\n%s\n",
        p->name,old,proposed,pack?"pack":consume?"consume":"timer-or-station");
    if(r<0||r>=(int)sizeof intent||hpv_begin(HPV_DATA,intent,&fence)){
        hpv_process_fenced=1;result=-1;goto done;
    }
    r=hd_store_save_provision(p->name,&snapshot,old,proposed);
    known=r==HD_STORE_OK||r==HD_STORE_UNCERTAIN;
    if(known) {
        if(damage)p->hpcur=snapshot.hpcur;
        if(consume) {
            otag **pos=&p->first_obj;
            while(*pos&&*pos!=consume)pos=&(*pos)->next_tag;
            if(*pos){*pos=consume->next_tag;free_obj(consume->obj);free(consume);}
        }
        for(i=0;i<2U;++i)if(grant[i]){hpv_insert(p,grant[i]);grant[i]=NULL;}
    }
    rd=hd_store_read_provision(p->name,seen);
    if(r==HD_STORE_OK&&rd==1&&!strcmp(seen,proposed)) {
        if(hpv_finish(&fence,1)){hpv_process_fenced=1;result=-1;}else result=1;
    } else if(r==HD_STORE_FAILURE&&rd>=0&&!strcmp(seen,old)) {
        if(hpv_finish(&fence,1)){hpv_process_fenced=1;result=-1;}else result=0;
    } else {
        hpv_process_fenced=1;(void)hpv_finish(&fence,0);result=-1;
        fprintf(stderr,"[provisions] checkpoint transition uncertain; persistent intent retained\n");
    }
done:
    for(i=0;i<2U;++i)if(grant[i]){free(grant[i]->obj);free(grant[i]);}
    return result;
}
static int hpv_ready(creature *p,struct hpv_session **out,char old[65],hd_provision_state *state) {
    struct hpv_session *s=hpv_session(p);int r;
    if(!s||s->blocked||!hpv_eligible(p)||hpv_paused())return 0;
    r=hpv_read(p,old,state);
    if(r<0){s->blocked=1;return 0;}
    if(!r) {
        hd_provision_init(state);
        r=hpv_commit(p,old,state,NULL,0,0);
        if(r!=1){if(r<0)s->blocked=1;return 0;}
        if(!hd_provision_encode(state,old))return 0;
    }
    s->initialized=1;*out=s;return 1;
}
static void hpv_warn(creature *p,const hd_provision_state *old,const hd_provision_state *next) {
    hd_provision_effect a,b;
    if(!hd_provision_effects(old,&a)||!hd_provision_effects(next,&b))return;
    if(b.hunger>a.hunger)print(p->fd,b.hunger==HD_PROVISION_LOW?"You are getting hungry.\n":b.hunger==HD_PROVISION_EMPTY?"You are out of food.\n":"You are severely hungry.\n");
    if(b.thirst>a.thirst)print(p->fd,b.thirst==HD_PROVISION_LOW?"You are getting thirsty.\n":b.thirst==HD_PROVISION_EMPTY?"You are out of water.\n":"You are severely thirsty.\n");
}
int hd_provision_tick(creature *p) {
    struct hpv_session *s=hpv_session(p);hd_provision_state state,before;char old[65];
    int elapsed,r,fatal=0;unsigned damage=0;uint64_t now;
    if(!s||s->blocked)return 0;
    if(!hpv_eligible(p)||hpv_paused()){
        hd_provision_clock_stop(&s->clock);return 0;
    }
    now=hpv_now();if(now==UINT64_MAX){hd_provision_clock_stop(&s->clock);return 0;}
    if(!s->clock.active){hd_provision_clock_start(&s->clock,now);return 0;}
    elapsed=hd_provision_clock_prepare(&s->clock,now);
    if(elapsed<=0)return 0;
    if(!hpv_ready(p,&s,old,&state)){hd_provision_clock_resolve(&s->clock,s->blocked?-1:0);return 0;}
    before=state;
#ifdef HD_PROVISIONS_EFFECTS
    if(p->hpmax>0)damage=hd_provision_tick_damage(&before,(unsigned)p->hpmax,(unsigned)elapsed);
    fatal=damage>=(unsigned)p->hpcur&&damage>0;
#endif
    if(!hd_provision_advance(&state,(unsigned)elapsed))r=-1;
    else r=hpv_commit(p,old,&state,NULL,0,damage);
    hd_provision_clock_resolve(&s->clock,r);
    if(r==1) {
        hpv_warn(p,&before,&state);
        if(damage)print(p->fd,"Your lack of provisions weakens you.\n");
        if(fatal) {
            /* Verified provision snapshot leaves at least 1 HP. Only
             * the existing native death handler performs death/respawn.
             * A crash before dispatch delays death until a later online
             * minute; an uncertain save cannot dispatch death. */
            print(p->fd,"You succumb to starvation or dehydration.\n");
            p->hpcur=0;die(p,p);return 1;
        }
    }
    if(r<0)s->blocked=1;
    return 0;
}
unsigned hd_provision_regen_amount(creature *p,unsigned amount) {
#ifdef HD_PROVISIONS_EFFECTS
    hd_provision_state state;hd_provision_effect e;char old[65];struct hpv_session *s=hpv_session(p);
    if(s&&!s->blocked&&hpv_eligible(p)&&!hpv_paused()&&hpv_read(p,old,&state)==1&&hd_provision_effects(&state,&e))
        return hd_provision_scale_regen(amount,e.hp_regen_percent);
#endif
    return amount;
}
static void hpv_wait(creature *p) {print(p->fd,"Provisions are paused or unavailable for this character.\n");}
int hd_provision_status(creature *p,cmd *c) {
    struct hpv_session *s;hd_provision_state state;char old[65];unsigned pack=0;int r;
    if(hd_provision_tick(p))return 0;
    if(!hpv_ready(p,&s,old,&state)){hpv_wait(p);return 0;}
    if(c->num==1) {
        print(p->fd,"Food: %u/%u minutes | Water: %u/%u minutes\n",
          (state.food+59U)/60U,HD_PROVISION_FOOD_MAX/60U,(state.water+59U)/60U,HD_PROVISION_WATER_MAX/60U);
        print(p->fd,"Use provisions pack at a provision station; eat ration or drink waterskin. Eat meal or drink fountain at a station.\n");
        return 0;
    }
    if(c->num!=2||strcmp(c->str[1],"pack")){print(p->fd,"Usage: provisions [pack]\n");return 0;}
    if(!hpv_station(p)){print(p->fd,"A provision station is required to pack supplies.\n");return 0;}
    if(!hpv_find(p,HD_PROVISION_FOOD))pack|=1U;
    if(!hpv_find(p,HD_PROVISION_WATER))pack|=2U;
    if(!pack){print(p->fd,"Your provision pack is already stocked.\n");return 0;}
    if(!hd_provision_pack(&state)){hpv_wait(p);return 0;}
    r=hpv_commit(p,old,&state,NULL,pack,0);
    if(r==1)print(p->fd,"You pack provisions for the trail.\n");
    else if(!r)print(p->fd,"The pack could not be saved. Your inventory is unchanged.\n");
    else{s->blocked=1;hpv_wait(p);}
    return 0;
}
static void hpv_consume(creature *p,enum hd_provision_kind kind,int station) {
    struct hpv_session *s;hd_provision_state state;char old[65];otag *item=NULL;int r;
    if(hd_provision_tick(p))return;
    if(!hpv_ready(p,&s,old,&state)){hpv_wait(p);return;}
    if(station){if(!hpv_station(p)){print(p->fd,"A provision station is required.\n");return;}}
    else if(!(item=hpv_find(p,kind))){print(p->fd,"You have no matching personal provisions.\n");return;}
    if(!hd_provision_consume(&state,kind,station?3600U:(kind==HD_PROVISION_FOOD?HPV_FOOD:HPV_WATER))){
        print(p->fd,"You do not need that provision yet.\n");return;
    }
    r=hpv_commit(p,old,&state,item,0,0);
    if(r==1)print(p->fd,kind==HD_PROVISION_FOOD?"You eat a meal and replenish your food reserve.\n":"You drink fresh water and replenish your water reserve.\n");
    else if(!r)print(p->fd,"The provision could not be saved. Nothing was consumed.\n");
    else{s->blocked=1;hpv_wait(p);}
}
int hd_provision_eat(creature *p,cmd *c) {
    if(c->num==2&&!strcmp(c->str[1],"ration"))hpv_consume(p,HD_PROVISION_FOOD,0);
    else if(c->num==2&&!strcmp(c->str[1],"meal"))hpv_consume(p,HD_PROVISION_FOOD,1);
    else print(p->fd,"Usage: eat ration | eat meal (at a provision station)\n");
    return 0;
}
int hd_provision_drink(creature *p,cmd *c) {
    /* The reserved waterskin and station water spellings are explicit.
     * Every other drink request uses the original potion dispatcher. */
    if(c->num==2&&!strcmp(c->str[1],"waterskin")&&hpv_find(p,HD_PROVISION_WATER)){hpv_consume(p,HD_PROVISION_WATER,0);return 1;}
    if(c->num==2&&!strcmp(c->str[1],"fountain")&&hpv_station(p)){
        hpv_consume(p,HD_PROVISION_WATER,1);return 1;
    }
    return 0;
}
