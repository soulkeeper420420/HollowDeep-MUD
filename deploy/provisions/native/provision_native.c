/* HollowDeep-only provisioning candidate; survival effects selectable separately.
 * Explicit selectors; never install while release gate remains open. */
#include "mstruct.h"
#include "mextern.h"
#include "hd_player_store.h"
#include "provision_native.h"
#include "provision_items.h"
#include "wilderness_crafts.h"
#include "provision_clock.h"
#include "hollowdeep_home.h"
#include "hollowdeep_remort.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <stdint.h>
#include "provision_fence.inc"
#ifdef HD_PROFESSIONS
#include "profession_native.h"
#include "profession_profile.h"
#endif

#define HPV_DATA "hollowdeep-data"
#define HPV_TAGS 256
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
#ifdef HD_PROFESSIONS
int hd_profession_session_owns(creature *p) {
    struct hpv_session *s=hpv_session(p);
    return s&&!s->blocked&&p->hpcur>0&&p->level>0&&p->class<CARETAKER&&!F_ISSET(p,PALIAS);
}
#endif
static int hpv_read(creature *p,char raw[65],hd_provision_state *s) {
    int r=hd_store_read_provision(p->name,raw);
    return r==1&&!hd_provision_decode(raw,s)?-1:r;
}

/* Match earlier bound supplies so already-owned items remain usable.
 * This constructs only a comparison value; there is no grant path. */
static int hpv_legacy_identity(object *o,creature *p,enum hd_provision_kind kind) {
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
    return o&&hpv_legacy_identity(&expected,p,kind)&&
      !memcmp(o->name,expected.name,sizeof o->name)&&
      !memcmp(o->key,expected.key,sizeof o->key)&&
      !memcmp(o->use_output,expected.use_output,sizeof o->use_output)&&
      o->type==MISC&&o->weight==1&&o->value==0&&o->shotscur==1&&o->shotsmax==1&&
      !o->wearflag&&!o->adjustment&&!o->armor&&!o->magicpower&&!o->magicrealm&&!o->special&&
      !o->questnum&&!o->ndice&&!o->sdice&&!o->pdice&&!o->first_obj&&
      !memcmp(o->flags,expected.flags,sizeof o->flags);
}
/* Native stock is a real permanent object in the depot. Purchase
 * strips only the permanent flag. Identity rejects edited metadata and
 * arbitrary names, so unrelated MISC and potion objects are not food. */
static int hpv_marker(const object *o) {
    return o&&!memcmp(o->use_output,"HDP2:",5);
}
static void hpv_make(object *o,const hd_provision_item *d,int stock) {
    memset(o,0,sizeof *o);
    strcpy(o->name,d->name);strcpy(o->description,d->description);
    strcpy(o->key[0],d->key);
    snprintf(o->use_output,sizeof o->use_output,"HDP2:%s",d->key);
    o->type=MISC;o->weight=d->weight;o->value=d->gold;
    o->shotsmax=o->shotscur=1;
    if(stock)F_SET(o,OPERMT);
}
static const hd_provision_item *hpv_item(const object *o,int stock) {
    size_t i;object expected;
    if(!hpv_marker(o))return NULL;
    for(i=0;i<HD_PROVISION_ITEM_COUNT;++i) {
        const hd_provision_item *d=&hd_provision_items[i];
        if(stock&&!d->gold)continue;
        hpv_make(&expected,d,stock);
        if(!memcmp(o->name,expected.name,sizeof o->name)&&
           !memcmp(o->description,expected.description,sizeof o->description)&&
           !memcmp(o->key,expected.key,sizeof o->key)&&
           !memcmp(o->use_output,expected.use_output,sizeof o->use_output)&&
           o->type==MISC&&o->weight==expected.weight&&o->value==expected.value&&
           o->shotscur==1&&o->shotsmax==1&&!o->wearflag&&!o->adjustment&&!o->armor&&
           !o->magicpower&&!o->magicrealm&&!o->special&&!o->questnum&&!o->ndice&&
           !o->sdice&&!o->pdice&&!o->first_obj&&
           !memcmp(o->flags,expected.flags,sizeof o->flags))return d;
    }
    return NULL;
}
static unsigned hpv_quantity(creature *p,const hd_provision_item *item) {
    otag *t;unsigned count=0,n=0;
    if(!item)return 0;
    for(t=p->first_obj;t&&n++<HPV_TAGS;t=t->next_tag)if(hpv_item(t->obj,0)==item)++count;
    return count;
}
static otag *hpv_ingredient(creature *p,const char *key,otag *skip) {
    const hd_provision_item *d=hd_provision_item_for_key(key);otag *t;unsigned n=0;
    if(!d)return NULL;
    for(t=p->first_obj;t&&n++<HPV_TAGS;t=t->next_tag)if(t!=skip&&hpv_item(t->obj,0)==d)return t;
    return NULL;
}
static otag *hpv_owned_tag(creature *p,object *o) {
    otag *tag;unsigned count=0;
    for(tag=p->first_obj;tag&&count++<HPV_TAGS;tag=tag->next_tag)
        if(tag->obj==o)return tag;
    return NULL;
}
static object *hpv_select(creature *p,cmd *c) {
    const hd_provision_item *wanted=hd_provision_item_for_key(c->str[1]);
    otag *tag;unsigned walked=0,count=0;
    if(wanted)for(tag=p->first_obj;tag&&walked++<HPV_TAGS;tag=tag->next_tag) {
        if(hpv_item(tag->obj,0)==wanted&&++count==(unsigned)c->val[1])return tag->obj;
    }
    if(count)return NULL; /* requested ordinal exceeds exact stock held */
    return find_obj(p,p->first_obj,c->str[1],c->val[1]);
}
static int hpv_shop(creature *p) {
    room *r=p->parent_rom;
    return r&&F_ISSET(r,RSHOPP)&&
      (r->rom_num==2252||r->rom_num==1888||r->rom_num==1885||r->rom_num==2316);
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
static int hpv_commit_ex(creature *p,const char *old,const hd_provision_state *next,
                      otag *consume,otag *consume2,const object *purchase,const hd_provision_item *produce,unsigned damage) {
    creature snapshot=*p;otag copied[HPV_TAGS],worn[MAXWEAR],*tag,*head=NULL,**tail=&head;
    otag *grant=NULL;object *item=NULL;unsigned i,n=0,walked=0,removed=0,removed2=0,prior_qty=0;
    int r,rd,known,result=0,weight,limit,count;char proposed[65],seen[65],intent[512];
#ifdef HD_PROFESSIONS
    char old_profession[65]="",next_profession[65]="",seen_profession[65]="";
    unsigned action=0;int profession_read=0;
    struct hd_profession_context *profession_context=NULL;
#endif
    struct hpv_fence fence;const hd_provision_item *sku=NULL,*in1=NULL,*in2=NULL;
    if(hpv_paused()||!hd_provision_encode(next,proposed))return -1;
    if((purchase&&(consume||consume2||produce))||(consume2&&(!consume||consume==consume2||!produce))||
       (produce&&(produce->gold||hd_provision_item_for_key(produce->key)!=produce))||
       (produce&&consume&&!consume2))return 0;
    if(damage){if(p->hpcur<=0||purchase||consume||produce)return 0;
        snapshot.hpcur=damage>=(unsigned)p->hpcur?1:p->hpcur-(int)damage;}
    for(tag=p->first_obj;tag;tag=tag->next_tag) {
        if(n>=HPV_TAGS||walked++>=HPV_TAGS)return 0;
        if(tag==consume){++removed;continue;}
        if(tag==consume2){++removed2;continue;}
        copied[n].obj=tag->obj;copied[n].next_tag=NULL;
        *tail=&copied[n];tail=&copied[n++].next_tag;
    }
    if((consume&&removed!=1U)||(consume2&&removed2!=1U))return 0;
    if(produce&&consume){in1=hpv_item(consume->obj,0);in2=hpv_item(consume2->obj,0);if(!in1||!in2)return 0;}
    if(purchase||produce) {
        sku=purchase?hpv_item(purchase,1):produce;
        if(!sku||(purchase&&(!hpv_shop(p)||p->gold<(long)sku->gold)))return 0;
        prior_qty=hpv_quantity(p,sku);
        count=count_inv(p,0);weight=weight_ply(p);limit=max_weight(p);
        for(i=0;i<MAXWEAR;++i)if(p->ready[i])++count;
        if(count<0||weight<0||limit<0)return 0;
        if(in1){count-=2;weight-=(int)(in1->weight+in2->weight);}
        if(count<0||count>=80||weight<0||limit<weight||
           limit-weight<(int)sku->weight||n>=HPV_TAGS)return 0;
        grant=calloc(1,sizeof *grant);item=calloc(1,sizeof *item);
        if(!grant||!item)goto done;
        if(purchase){*item=*purchase;F_CLR(item,OPERMT);}else hpv_make(item,sku,0);
        item->parent_obj=NULL;item->parent_rom=NULL;item->parent_crt=NULL;
        if(hpv_item(item,0)!=sku)goto done;
        grant->obj=item;
        copied[n].obj=item;copied[n].next_tag=NULL;*tail=&copied[n];tail=&copied[n++].next_tag;
        if(purchase)snapshot.gold-=(long)sku->gold;
        F_CLR(&snapshot,PHIDDN);
    }
    snapshot.first_obj=head;
    for(i=0;i<MAXWEAR;++i)if(snapshot.ready[i]) {
        worn[i].obj=snapshot.ready[i];worn[i].next_tag=snapshot.first_obj;
        snapshot.first_obj=&worn[i];snapshot.ready[i]=NULL;
    }
    if(purchase)r=snprintf(intent,sizeof intent,
        "HDPROV-PENDING1\n%s\n%s\n%s\npurchase:%s:%u:gold:%ld:%ld:count:%u:%u\n",
        p->name,old,proposed,sku->key,sku->gold,p->gold,snapshot.gold,prior_qty,prior_qty+1U);
    else if(produce) {
        unsigned a=hpv_quantity(p,in1),b=hpv_quantity(p,in2);
        if(in1&&(a<(in1==in2?2U:1U)||b<1U))goto done;
        r=snprintf(intent,sizeof intent,
            "HDPROV-PENDING1\n%s\n%s\n%s\ncraft:%s:out:%u:%u:in1:%s:%u:%u:in2:%s:%u:%u\n",
            p->name,old,proposed,sku->key,prior_qty,prior_qty+1U,
            in1?in1->key:"-",a,in1?a-(in1==in2?2U:1U):0U,
            in2?in2->key:"-",b,in2?b-(in1==in2?2U:1U):0U);
    } else r=snprintf(intent,sizeof intent,"HDPROV-PENDING1\n%s\n%s\n%s\n%s\n",
        p->name,old,proposed,consume?"consume":"timer-or-station");
#ifdef HD_PROFESSIONS
    if(produce){
        /* Only exact accepted recipe/gather paths can reach this producer.
         * Purchase, eat/drink, initialization, tick and damage never award XP. */
        action=consume2?HD_PROFESSION_COOK:!strcmp(sku->key,"rawfish")?HD_PROFESSION_FISH:HD_PROFESSION_FORAGE;
        if(action==HD_PROFESSION_FORAGE&&strcmp(sku->key,"berries")&&strcmp(sku->key,"herbs")&&strcmp(sku->key,"mushrooms"))goto done;
        profession_read=hd_store_prepare_profession(p->name,old,&profession_context,old_profession);
        if(profession_read<0||profession_read>1||(!profession_read&&old_profession[0])||
           (profession_read==1&&!old_profession[0])||
           !hd_profession_next(old,proposed,old_profession,action,next_profession)){
            result=-1;goto done;
        }
        if(r<0||r>=(int)sizeof intent){result=-1;goto done;}
        {
            int extra=snprintf(intent+r,sizeof intent-(size_t)r,"profession:%u:%s:%s\n",
                action,old_profession[0]?old_profession:"-",next_profession);
            if(extra<0||(size_t)extra>=sizeof intent-(size_t)r){result=-1;goto done;}
            r+=extra;
        }
    }
#endif
    if(r<0||r>=(int)sizeof intent||hpv_begin(HPV_DATA,intent,&fence)){
        hpv_process_fenced=1;result=-1;goto done;
    }
#ifdef HD_PROFESSIONS
    if(action)r=hd_store_save_profession_checked(p->name,p,&snapshot,old,proposed,old_profession,next_profession,action,profession_context);
    else
#endif
    r=hd_store_save_provision(p->name,&snapshot,old,proposed);
    known=r==HD_STORE_OK||r==HD_STORE_UNCERTAIN;
    if(known) {
        if(damage)p->hpcur=snapshot.hpcur;
        if(consume) {
            otag **pos=&p->first_obj;
            while(*pos&&*pos!=consume)pos=&(*pos)->next_tag;
            if(*pos){*pos=consume->next_tag;free_obj(consume->obj);free(consume);}
        }
        if(consume2) {
            otag **pos=&p->first_obj;
            while(*pos&&*pos!=consume2)pos=&(*pos)->next_tag;
            if(*pos){*pos=consume2->next_tag;free_obj(consume2->obj);free(consume2);}
        }
        if(grant) {
            p->gold=snapshot.gold;F_CLR(p,PHIDDN);hpv_insert(p,grant);
            grant=NULL;item=NULL;
        }
    }
    rd=hd_store_read_provision(p->name,seen);
#ifdef HD_PROFESSIONS
    /* Both receipts must agree on a known result; missing/corrupt/partial
     * readback leaves the durable fence and is not reported as a success. */
    if(action){
        profession_read=hd_store_read_profession(p->name,seen_profession);
        if((r==HD_STORE_OK&&(profession_read!=1||strcmp(seen_profession,next_profession)))||
           (r==HD_STORE_FAILURE&&(profession_read<0||profession_read>1||
             (profession_read==0&&old_profession[0])||(profession_read==1&&!old_profession[0])||
             strcmp(seen_profession,old_profession))))rd=-1;
    }
#endif

    if(r==HD_STORE_OK&&rd==1&&!strcmp(seen,proposed)) {
        if(hpv_finish(&fence,1)){hpv_process_fenced=1;result=-1;}else result=1;
    } else if(r==HD_STORE_FAILURE&&rd>=0&&!strcmp(seen,old)) {
        if(hpv_finish(&fence,1)){hpv_process_fenced=1;result=-1;}else result=0;
    } else {
        hpv_process_fenced=1;(void)hpv_finish(&fence,0);result=-1;
        fprintf(stderr,"[provisions] checkpoint transition uncertain; persistent intent retained\n");
    }
done:
#ifdef HD_PROFESSIONS
    hd_store_dispose_profession(profession_context);
#endif
    free(item);free(grant);return result;
}
static int hpv_commit(creature *p,const char *old,const hd_provision_state *next,
                      otag *consume,const object *purchase,unsigned damage) {
    return hpv_commit_ex(p,old,next,consume,NULL,purchase,NULL,damage);
}
static int hpv_ready(creature *p,struct hpv_session **out,char old[65],hd_provision_state *state) {
    struct hpv_session *s=hpv_session(p);int r;
    if(!s||s->blocked||!hpv_eligible(p)||hpv_paused())return 0;
    r=hpv_read(p,old,state);
    if(r<0){s->blocked=1;return 0;}
    if(!r) {
        hd_provision_init(state);
        r=hpv_commit(p,old,state,NULL,NULL,0);
        if(r!=1){if(r<0)s->blocked=1;return 0;}
        if(!hd_provision_encode(state,old))return 0;
    } else if(state->scale==HD_PROVISION_SCALE_LEGACY) {
        /* Authenticate and durably migrate exactly once before any native
         * tick, item action or other provision transaction. */
        if(!hd_provision_migrate(state)){s->blocked=1;return 0;}
        r=hpv_commit(p,old,state,NULL,NULL,0);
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
    else r=hpv_commit(p,old,&state,NULL,NULL,damage);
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
/* Shared status text uses the exact persisted counters, not the wall clock. */
static void hpv_show_values(creature *p,const hd_provision_state *state) {
    hd_provision_effect effect;hd_provision_state view;
    char food[HD_PROVISION_STATUS_LINE],water[HD_PROVISION_STATUS_LINE];
    if(!hd_provision_project(state,&view)||!hd_provision_effects(&view,&effect)||
       !hd_provision_status_text("Hunger (food)",view.food,HD_PROVISION_FOOD_MAX,view.food_empty,effect.hunger,food)||
       !hd_provision_status_text("Thirst (water)",view.water,HD_PROVISION_WATER_MAX,view.water_empty,effect.thirst,water)){
        print(p->fd,"Hunger / thirst: paused or unavailable.\n");return;
    }
    print(p->fd,"%s\n",food);
    print(p->fd,"%s\n",water);
}
/* Personal display only. Never start a tick, initialize a receipt, adjust a
 * session clock, or save. Show the latest committed native values. */
void hd_provision_show(creature *p) {
    struct hpv_session *s;hd_provision_state state;
    char raw[65];int r;
    if(!hpv_authenticated(p))return;
    if(p->class>=CARETAKER){
        print(p->fd,"Hunger / thirst: staff exemption.\n");return;
    }
    s=hpv_session(p);
    if(!s||s->blocked||!hpv_eligible(p)||hpv_paused()){
        print(p->fd,"Hunger / thirst: paused or unavailable.\n");return;
    }
    r=hpv_read(p,raw,&state);
    if(!r){
        print(p->fd,"Hunger / thirst: not yet recorded. Type provisions.\n");return;
    }
    if(r<0){
        print(p->fd,"Hunger / thirst: paused or unavailable.\n");return;
    }
    hpv_show_values(p,&state);
}

#ifdef HD_CHARACTER_SURVIVAL
#include "survival_profile.h"
/* Export only the committed authoritative reserves from the authenticated body.
 * No tick, save, migration, initialization, inventory or gameplay change. */
int hd_survival_profile_read(creature *p,struct hd_survival_profile *out) {
    struct hd_survival_profile view={0};
    struct hpv_session *session;
    hd_provision_state state,current;
    char raw[65];int r;
    if(!out||!hpv_authenticated(p)||F_ISSET(p,PALIAS))return 0;
    view.status=HD_SURVIVAL_UNAVAILABLE;
    if(p->class>=CARETAKER)view.status=HD_SURVIVAL_EXEMPT;
    else if((session=hpv_session(p))&&!session->blocked&&hpv_eligible(p)&&!hpv_paused()){
        r=hpv_read(p,raw,&state);
        if(!r)view.status=HD_SURVIVAL_NOT_RECORDED;
        else if(r==1&&hd_provision_project(&state,&current)){
            view.status=HD_SURVIVAL_RECORDED;
            view.food=current.food;view.water=current.water;
            view.food_empty=current.food_empty;view.water_empty=current.water_empty;
            view.gather_wait=current.gather_wait;
        }
    }
    *out=view;return 1;
}
#endif

#ifdef HD_PROFESSIONS
int hd_profession_profile_read(creature *p,struct hd_profession_profile *out){
    struct hd_profession_profile view={0};hd_profession_state skills;
    struct hpv_session *session;hd_provision_state state;
    char provision[65],receipt[65]="";int r;
    if(!out||!hpv_authenticated(p)||F_ISSET(p,PALIAS))return 0;
    view.status=HD_PROFESSION_UNAVAILABLE;
    if((session=hpv_session(p))&&!session->blocked&&hpv_eligible(p)&&!hpv_paused()&&hpv_read(p,provision,&state)==1){
        r=hd_store_read_profession(p->name,receipt);
        if(r==0&&!receipt[0])view.status=HD_PROFESSION_UNTRAINED;
        else if(r==1&&hd_profession_decode(receipt,&skills)&&skills.provision_revision<=state.revision){
            view.status=HD_PROFESSION_RECORDED;memcpy(view.count,skills.count,sizeof view.count);
        }
    }
    *out=view;return 1;
}
#endif

int hd_provision_status(creature *p,cmd *c) {
    struct hpv_session *s;hd_provision_state state;char old[65];
    if(hd_provision_tick(p))return 0;
    if(!hpv_ready(p,&s,old,&state)){hpv_wait(p);return 0;}
    if(c->num!=1){
        print(p->fd,"Supply packs are no longer issued. Visit a provision merchant, then list and buy food or drink.\n");
        return 0;
    }
    hpv_show_values(p,&state);
    print(p->fd,"Full reserves are 10 points; one food point lasts 6 online minutes, one water point lasts 4m 30s.\n");
    print(p->fd,"Buy real supplies at Oceancrest Mountaineer's Supply, Bysantal's General Goods, Angry Camper or Nowhere Fast Traveler's Guild. Eat or drink a carried item.\n");
    return 0;
}
static int hpv_amount(object *o,creature *p,enum hd_provision_kind kind,unsigned *amount) {
    const hd_provision_item *d=hpv_item(o,0);
    if(d&&d->kind==kind&&hd_provision_amount_allowed(kind,d->seconds)){*amount=d->seconds;return 1;}
    if(hpv_matches(o,p,kind)){*amount=kind==HD_PROVISION_FOOD?2U*HD_PROVISION_FOOD_POINT:3U*HD_PROVISION_WATER_POINT;return 1;}
    return 0;
}
static void hpv_consume(creature *p,enum hd_provision_kind kind,object *selected,int emergency) {
    struct hpv_session *s;hd_provision_state state;char old[65];otag *item=NULL;int r;unsigned amount,before,after,cap;
    if(hd_provision_tick(p))return;
    if(!hpv_ready(p,&s,old,&state)){hpv_wait(p);return;}
    if(emergency){
        if(!hpv_station(p)){print(p->fd,"An emergency provision station is required.\n");return;}
        if(kind==HD_PROVISION_FOOD?state.food:state.water){print(p->fd,"Emergency relief is only for an empty reserve. Buy and carry provisions for your journey.\n");return;}
        amount=HD_PROVISION_EMERGENCY_SECONDS;
    } else {
        if(!selected||!(item=hpv_owned_tag(p,selected))||!hpv_amount(selected,p,kind,&amount)){
            print(p->fd,kind==HD_PROVISION_FOOD?"You do not have that edible provision.\n":"You do not have that drinkable provision.\n");return;
        }
    }
    before=kind==HD_PROVISION_FOOD?state.food:state.water;
    cap=kind==HD_PROVISION_FOOD?HD_PROVISION_FOOD_MAX:HD_PROVISION_WATER_MAX;
    if(!hd_provision_consume(&state,kind,amount)){
        print(p->fd,"You do not need that provision yet.\n");return;
    }
    r=hpv_commit(p,old,&state,item,NULL,0);
    if(r==1){
        char gain[HD_PROVISION_POINTS_TEXT],total[HD_PROVISION_POINTS_TEXT];
        print(p->fd,kind==HD_PROVISION_FOOD?"You eat the provision and replenish your food reserve.\n":"You drink the provision and replenish your water reserve.\n");
        after=kind==HD_PROVISION_FOOD?state.food:state.water;
        if(after>before&&hd_provision_points_text(after-before,cap,gain)&&hd_provision_points_text(after,cap,total))
            print(p->fd,"%s +%s points; %s/10 now.\n",kind==HD_PROVISION_FOOD?"Hunger":"Thirst",gain,total);
    }
    else if(!r)print(p->fd,"The provision could not be saved. Nothing was consumed.\n");
    else{s->blocked=1;hpv_wait(p);}
}
int hd_provision_eat(creature *p,cmd *c) {
    object *o=NULL;
    if(!p||!c)return 0;
    if(c->num==2&&c->val[1]>0)o=hpv_select(p,c);
    if(o)hpv_consume(p,HD_PROVISION_FOOD,o,0);
    else if(c->num==2&&!strcmp(c->str[1],"meal"))hpv_consume(p,HD_PROVISION_FOOD,NULL,1);
    else print(p->fd,"Eat what? Carry an edible item, or seek emergency relief at a provision station.\n");
    return 0;
}
int hd_provision_drink(creature *p,cmd *c) {
    object *o=NULL;unsigned amount;
    if(!p||!c||c->num!=2||c->val[1]<=0)return 0;
    o=hpv_select(p,c);
    if(o&&(hpv_marker(o)||hpv_amount(o,p,HD_PROVISION_WATER,&amount))){
        hpv_consume(p,HD_PROVISION_WATER,o,0);return 1;
    }
    if(!o&&!strcmp(c->str[1],"fountain")&&hpv_station(p)){
        hpv_consume(p,HD_PROVISION_WATER,NULL,1);return 1;
    }
    return 0;
}
int hd_provision_buy(creature *p,const object *stock) {
    struct hpv_session *s;hd_provision_state state;char old[65];const hd_provision_item *d;
    int r,weight,limit,count,i;
    if(!hpv_marker(stock))return 0; /* ordinary shop items unchanged */
    if(!p||!(d=hpv_item(stock,1))||!hpv_shop(p)){
        if(p)print(p->fd,"This provision stock is unavailable.\n");
        return 1;
    }
    if(hd_provision_tick(p))return 1;
    if(!hpv_ready(p,&s,old,&state)){hpv_wait(p);return 1;}
    if(p->gold<(long)d->gold){print(p->fd,"You don't have enough gold.\n");return 1;}
    count=count_inv(p,0);weight=weight_ply(p);limit=max_weight(p);
    for(i=0;i<MAXWEAR;++i)if(p->ready[i])++count;
    if(count<0||count>=80||weight<0||limit<weight||limit-weight<(int)d->weight){
        print(p->fd,"You can't carry anymore.\n");return 1;
    }
    if(!hd_provision_pack(&state)){hpv_wait(p);return 1;}
    r=hpv_commit(p,old,&state,NULL,stock,0);
    if(r==1){print(p->fd,"Bought %s for %u gold.\n",d->name,d->gold);}
    else if(!r)print(p->fd,"Purchase not saved. Your gold and inventory are unchanged.\n");
    else{s->blocked=1;hpv_wait(p);}
    return 1;
}

/* Gathering and cooking use reviewed locations and strict inventory items.
 * Shared gathering cooldown persists in the same save as the gathered item. */
static int hpv_workplace(creature *p,unsigned kind) {
    room *r=p->parent_rom;ctag *t;unsigned n=0;
    if(!r||!(hd_craft_site(r->rom_num)&kind)||
        F_ISSET(r,RPHARM)||F_ISSET(r,RFIRER)||F_ISSET(r,RWATER)||F_ISSET(r,RPPOIS))return 0;
    if(p->first_enm)return 0;
    for(t=r->first_mon;t;t=t->next_tag) {
        if(++n>HPV_TAGS||!t->crt||is_enm_crt(p->name,t->crt))return 0;
    }
    for(t=r->first_ply;t;t=t->next_tag) {
        if(++n>HPV_TAGS||!t->crt||(t->crt!=p&&is_enm_crt(p->name,t->crt)))return 0;
    }
    return 1;
}
int hd_craft_info(creature *p,cmd *c) {
    struct hpv_session *s;hd_provision_state state;char old[65];size_t i;
    if(hd_provision_tick(p))return 0;
    if(!hpv_ready(p,&s,old,&state)){hpv_wait(p);return 0;}
    if(c->num!=1){print(p->fd,"Usage: crafts\n");return 0;}
    print(p->fd,"Wilderness crafts | Gathering cooldown: %u online minute(s).\n",(state.gather_wait+59U)/60U);
#ifdef HD_PROFESSIONS
    {
        hd_profession_state skills={0};char receipt[65]="";
        const char *names[]={"Fishing","Foraging","Cooking"};unsigned j;
        int read=hd_store_read_profession(p->name,receipt);
        if((read==0&&!receipt[0])||(read==1&&hd_profession_decode(receipt,&skills)&&skills.provision_revision<=state.revision)){
            for(j=0;j<3;++j){
                unsigned level=hd_profession_level(skills.count[j]),next=hd_profession_next_threshold(level);
                if(next)print(p->fd,"%s: level %u | %u/%u successful actions\n",names[j],level,skills.count[j],next);
                else print(p->fd,"%s: level %u (mastery) | %u successful actions\n",names[j],level,skills.count[j]);
            }
        }else print(p->fd,"Profession progress unavailable.\n");
    }
#endif

    print(p->fd,"Fish with a carried fishing rod; buy rod at a provision merchant.\n");
    print(p->fd,"Forage berries, herbs or mushrooms. Cook at a designated cooking site.\n");
    for(i=0;i<sizeof hd_craft_locations/sizeof hd_craft_locations[0];++i) {
        const hd_craft_location *l=&hd_craft_locations[i];
        print(p->fd,"  %s:%s%s%s%s%s\n",l->name,
            l->kinds&HD_FISH_SITE?" fishing":"",l->kinds&HD_BERRY_SITE?" berries":"",
            l->kinds&HD_HERB_SITE?" herbs":"",l->kinds&HD_MUSHROOM_SITE?" mushrooms":"",
            l->kinds&HD_COOK_SITE?" cooking":"");
    }
    print(p->fd,"Recipes: cook roastfish (rawfish + herbs), cook wildstew (mushrooms + herbs),\n");
    print(p->fd," cook wildbrew (berries + water), cook compote (two berries).\n");
    return 0;
}
static int hpv_gather(creature *p,unsigned kind,const char *key,int needrod) {
    struct hpv_session *s;hd_provision_state state;char old[65];int r;
    const hd_provision_item *result=hd_provision_item_for_key(key);
    if(hd_provision_tick(p))return 0;
    if(!hpv_ready(p,&s,old,&state)){hpv_wait(p);return 0;}
    if(!result||!hpv_workplace(p,kind)){print(p->fd,"You cannot gather that here or while fighting. Type crafts for locations.\n");return 0;}
    if(needrod&&!hpv_ingredient(p,"rod",NULL)){print(p->fd,"You need a carried shoreline fishing rod. Buy rod at a provision merchant.\n");return 0;}
    if(state.gather_wait){print(p->fd,"Gathering is recovering for %u more online minute(s).\n",(state.gather_wait+59U)/60U);return 0;}
    if(!hd_provision_gather(&state)){hpv_wait(p);return 0;}
    r=hpv_commit_ex(p,old,&state,NULL,NULL,NULL,result,0);
    if(r==1)print(p->fd,"You gather %s into your inventory.\n",result->name);
    else if(r==0)print(p->fd,"Nothing was gathered. Check inventory space or try again.\n");
    else{s->blocked=1;hpv_wait(p);}
    return 0;
}
int hd_craft_fish(creature *p,cmd *c) {
    if(c->num!=1){print(p->fd,"Usage: fish\n");return 0;}
    return hpv_gather(p,HD_FISH_SITE,"rawfish",1);
}
int hd_craft_forage(creature *p,cmd *c) {
    unsigned k=c->num==2&&c->val[1]==1?hd_forage_kind(c->str[1]):0;
    if(!k){print(p->fd,"Usage: forage berries | forage herbs | forage mushrooms\n");return 0;}
    return hpv_gather(p,k,c->str[1],0);
}
int hd_craft_cook(creature *p,cmd *c) {
    struct hpv_session *s;hd_provision_state state;char old[65];otag *a,*b;int r;
    const hd_craft_recipe *recipe=c->num==2&&c->val[1]==1?hd_craft_recipe_for(c->str[1]):NULL;
    const hd_provision_item *result;
    if(!recipe){print(p->fd,"Usage: cook roastfish | wildstew | wildbrew | compote. Type crafts for ingredients.\n");return 0;}
    if(hd_provision_tick(p))return 0;
    if(!hpv_ready(p,&s,old,&state)){hpv_wait(p);return 0;}
    if(!hpv_workplace(p,HD_COOK_SITE)){print(p->fd,"A safe designated cooking site is required. Type crafts for locations.\n");return 0;}
    a=hpv_ingredient(p,recipe->one,NULL);b=hpv_ingredient(p,recipe->two,a);
    if(!a||!b){print(p->fd,"Missing recipe ingredients: %s + %s.\n",recipe->one,recipe->two);return 0;}
    result=hd_provision_item_for_key(recipe->result);
    if(!result||!hd_provision_pack(&state)){hpv_wait(p);return 0;}
    r=hpv_commit_ex(p,old,&state,a,b,NULL,result,0);
    if(r==1)print(p->fd,"You cook %s.\n",result->name);
    else if(r==0)print(p->fd,"Nothing cooked. Your ingredients are unchanged.\n");
    else{s->blocked=1;hpv_wait(p);}
    return 0;
}
