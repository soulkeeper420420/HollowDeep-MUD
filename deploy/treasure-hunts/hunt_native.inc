/* Included only by the explicitly enabled native guarded hunt build.
 * Character-bound treasure map = immutable issue checkpoint in player save.
 * No player/client-supplied map, reward, random roll, or progress authority. */
#include "hunt_checkpoint.h"
#include "hunt_catalog.inc"
#include "treasure_tiers.h"
#include "hunt_survey.inc"
#include "hunt_fence.inc"
#include "hd_player_store.h"
#include <sys/random.h>
#include <time.h>
#include <limits.h>
#define HH_PATH ROOMPATH "/treasure_hunts.map"
#define HH_DATA "hollowdeep-data"
static int hh_process_fenced;
extern int hd_staff_hunt_eligible(creature *);

static int hh_catalog(struct hd_hunt_catalog *c) {
    int fd=open(HH_PATH,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);struct stat a,b;
    char bytes[HD_HUNT_CATALOG_MAX+1U];size_t n=0;ssize_t r;
    if(fd<0)return errno==ENOENT?0:-1;
    if(fstat(fd,&a)||!S_ISREG(a.st_mode)||a.st_nlink!=1||a.st_size<1||a.st_size>HD_HUNT_CATALOG_MAX){close(fd);return -1;}
    while(n<sizeof bytes) {
        r=read(fd,bytes+n,sizeof bytes-n);
        if(r<0&&errno==EINTR)continue;
        if(r<0){close(fd);return -1;}
        if(!r)break;
        n+=(size_t)r;
    }
    if(fstat(fd,&b)||a.st_size!=b.st_size||a.st_mtime!=b.st_mtime||a.st_ctime!=b.st_ctime){close(fd);return -1;}
    if(close(fd)||n!=(size_t)a.st_size||hd_hunt_catalog_parse(bytes,n,c))return -1;
    return 1;
}
static uint64_t hh_window(void) {
    struct timespec ts;
    if(clock_gettime(CLOCK_REALTIME,&ts)||ts.tv_sec<=0)return 0;
    return (uint64_t)ts.tv_sec/HD_HUNT_WINDOW_SECONDS;
}
static int hh_roll(unsigned bound,unsigned *out) {
    uint32_t x,threshold;size_t n;ssize_t r;unsigned tries;
    if(!bound||!out)return 0;
    threshold=(0U-bound)%bound;
    for(tries=0;tries<32U;++tries) {
        n=0;
        while(n<sizeof x) {
            r=getrandom((char*)&x+n,sizeof x-n,0);
            if(r<0&&errno==EINTR)continue;
            if(r<=0)return 0;
            n+=(size_t)r;
        }
        if(x>=threshold){*out=x%bound;return 1;}
    }
    return 0;
}
static int hh_paused(void) {
    return hh_process_fenced||hh_pending(HH_DATA)!=0;
}
static int hh_eligible(creature *p) {
    return p&&p->type==PLAYER&&p->class<CARETAKER&&p->level>0&&p->hpcur>0&&hd_staff_hunt_eligible(p);
}
static int hh_state(creature *p,char raw[65],hd_hunt *h) {
    int r=hd_store_read_hunt(p->name,raw);
    if(r==1&&hd_hunt_decode(raw,h))return -1;
    return r;
}
static int hh_same(const hd_hunt *h,const struct hd_hunt_catalog *c) {
    const struct hd_hunt_site *s=hd_hunt_site(c,h->site);
    const struct hd_hunt_reward *r=h->item?hd_hunt_reward(c,h->item):NULL;
    return s&&s->tier==h->tier&&!strcmp(h->catalog,c->fingerprint)&&(!h->item||(r&&r->tier==h->tier));
}
static int hh_text(const char *s,size_t n) {
    size_t i;for(i=0;i<n;++i){unsigned char c=(unsigned char)s[i];if(!c)return 1;if(c<32U||c>126U)return 0;}return 0;
}
static object *hh_item(const struct hd_hunt_reward *r) {
    object raw,*o;struct stat st;char path[sizeof OBJPATH+32U],digest[65];
    unsigned char hash[32];int fd,i;size_t used=0;ssize_t n;off_t offset;
    if(!r||!r->template_id||r->template_id>=OMAX)return NULL;
    if(snprintf(path,sizeof path,"%s/o%02u",OBJPATH,r->template_id/OFILESIZE)>=(int)sizeof path)return NULL;
    fd=open(path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK);if(fd<0)return NULL;
    offset=(off_t)(r->template_id%OFILESIZE)*sizeof raw;
    if(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_nlink!=1||st.st_size<offset+(off_t)sizeof raw){close(fd);return NULL;}
    while(used<sizeof raw){n=pread(fd,(char*)&raw+used,sizeof raw-used,offset+(off_t)used);
        if(n<0&&errno==EINTR)continue;if(n<=0){close(fd);return NULL;}used+=(size_t)n;}
    if(close(fd))return NULL;
    hdgp_sha256((const unsigned char*)&raw,sizeof raw,hash);hdgp_hex(hash,32U,digest);
    if(strcmp(digest,r->digest)||!raw.name[0]||!raw.key[0][0]||
       !hh_text(raw.name,sizeof raw.name)||!hh_text(raw.description,sizeof raw.description)||
       !hh_text(raw.use_output,sizeof raw.use_output)||raw.first_obj||raw.parent_obj||raw.parent_rom||raw.parent_crt||
       raw.weight<1||raw.value<0||raw.magicpower||raw.magicrealm||raw.special||raw.questnum||
       raw.shotscur<1||raw.shotsmax<raw.shotscur)return NULL;
    if(r->kind==1U?raw.type!=MISC:!((raw.type>=SHARP&&raw.type<=MISSILE)||raw.type==ARMOR))return NULL;
    for(i=0;i<(int)sizeof raw.flags;++i)if(raw.flags[i])return NULL;
    for(i=0;i<3;++i)if(!hh_text(raw.key[i],sizeof raw.key[i]))return NULL;
    if(r->kind==1U) {
        static const long values[5]={5,15,25,40,60};
        if(r->tier>=5U||!r->variant_name[0])return NULL;
        memset(raw.name,0,sizeof raw.name);strcpy(raw.name,r->variant_name);
        memset(raw.description,0,sizeof raw.description);strcpy(raw.description,"A salvaged treasure-hunting material.");
        memset(raw.key[0],0,sizeof raw.key[0]);strcpy(raw.key[0],"material");
        memset(raw.key[1],0,sizeof raw.key[1]);strcpy(raw.key[1],"fragment");
        /* Salvage is not equipment. Legacy MISC templates may carry a
         * shield wear slot and auto-equip on reconnect. */
        raw.wearflag=0;raw.armor=0;raw.adjustment=0;
        raw.ndice=0;raw.sdice=0;
        raw.value=values[r->tier];
    }
    if(r->kind==3U) {
        if(raw.adjustment<0||raw.adjustment>1||!r->variant_name[0])return NULL;
        memset(raw.name,0,sizeof raw.name);strcpy(raw.name,r->variant_name);
        memset(raw.key[1],0,sizeof raw.key[1]);strcpy(raw.key[1],"relic");
        ++raw.adjustment;
    }
    o=malloc(sizeof *o);if(o)*o=raw;return o;
}
static object *hh_survey_item(creature *p,const hd_hunt *h) {
    object *map=calloc(1,sizeof *map);char token[HD_SURVEY_TOKEN_SIZE];
    if(!map||!hd_survey_token(p->name,h,token)){free(map);return NULL;}
    strcpy(map->name,HD_SURVEY_ITEM_NAME);
    strcpy(map->description,"A weathered parchment survey of the Oceancrest wilderness.");
    strcpy(map->key[0],"map");strcpy(map->key[1],"survey");
    memcpy(map->use_output,token,sizeof token);
    map->weight=1;map->type=MISC;map->wearflag=HELD;map->shotscur=map->shotsmax=1;
    return map;
}
static int hh_survey_matches(creature *p,const hd_hunt *h,const object *o) {
    char token[HD_SURVEY_TOKEN_SIZE];
    return o&&o->type==MISC&&o->wearflag==HELD&&
        !strncmp(o->name,HD_SURVEY_ITEM_NAME,sizeof o->name)&&
        hd_survey_token(p->name,h,token)&&
        !memcmp(o->use_output,token,sizeof token);
}
static object *hh_held_survey(creature *p,const hd_hunt *h) {
    object *o=p->ready[HELD-1];
    return hh_survey_matches(p,h,o)?o:NULL;
}
static int hh_has_survey(creature *p,const hd_hunt *h) {
    otag *tag;if(hh_held_survey(p,h))return 1;
    for(tag=p->first_obj;tag;tag=tag->next_tag)if(hh_survey_matches(p,h,tag->obj))return 1;
    return 0;
}
/* 1 verified, 0 definitively rejected, -1 paused/ambiguous.
 * All transitions, even map issue and progress, are fenced durably before
 * native CAS. A known rename is applied to live gold/item exactly once;
 * ambiguous storage or readback retains the intent for operator recovery. */
static int hh_commit(creature *p,const char *expected,const hd_hunt *next,
                         const struct hd_hunt_reward *reward,unsigned payout,object *grant,object *consume) {
    creature snapshot=*p;otag worn[MAXWEAR],*tag=NULL;object *item=grant;
    char proposed[65],seen[65],intent[256];struct hd_hunt_fence f;
    int i,count,weight,limit,r,rd,ok,known=0,result=0;
    if(hh_paused()||hd_hunt_encode(next,proposed)){free(item);return -1;}
    if((grant&&reward)||(consume&&p->ready[HELD-1]!=consume)){free(item);return 0;}
    if(payout) {
        if(payout!=next->gold||p->gold<0||p->gold>LONG_MAX-(long)payout||
           (next->item&&!reward)||(!next->item&&reward)){free(item);return 0;}
        snapshot.gold=p->gold+(long)payout;
    }
    if(reward||grant) {
        count=count_inv(p,0);weight=weight_ply(p);limit=max_weight(p);
        for(i=0;i<MAXWEAR;++i)if(p->ready[i])++count;
        if(consume){--count;weight-=consume->weight;}
        if(count>=80||weight<0||limit<weight){free(item);return 0;}
        if(reward)item=hh_item(reward);
        if(!item||item->weight>limit-weight){free(item);return 0;}
        tag=malloc(sizeof *tag);if(!tag){free(item);return 0;}
        tag->obj=item;tag->next_tag=snapshot.first_obj;snapshot.first_obj=tag;
    }
    if(consume)snapshot.ready[HELD-1]=NULL;
    for(i=0;i<MAXWEAR;++i)if(snapshot.ready[i]) {
        worn[i].obj=snapshot.ready[i];worn[i].next_tag=snapshot.first_obj;
        snapshot.first_obj=&worn[i];snapshot.ready[i]=NULL;
    }
    r=snprintf(intent,sizeof intent,"HDHUNT-PENDING1\n%s\n%s\n%s\n",p->name,expected,proposed);
    if(r<0||r>=(int)sizeof intent||hh_begin(HH_DATA,intent,&f)){hh_process_fenced=1;result=-1;goto done;}
    r=hd_store_save_hunt(p->name,&snapshot,expected,proposed);
    known=r==HD_STORE_OK||r==HD_STORE_UNCERTAIN;
    if(known&&(payout||grant||consume)) {
        p->gold=snapshot.gold;
        if(consume){p->ready[HELD-1]=NULL;free_obj(consume);}
        if(tag) {
            otag **pos=&p->first_obj;
            while(*pos){int n=strcmp((*pos)->obj->name,item->name);
                if(n>0||(!n&&(*pos)->obj->adjustment>item->adjustment))break;pos=&(*pos)->next_tag;}
            item->parent_crt=p;tag->next_tag=*pos;*pos=tag;item=NULL;tag=NULL;
        }
    }
    rd=hd_store_read_hunt(p->name,seen);
    ok=r==HD_STORE_OK&&rd==1&&!strcmp(seen,proposed);
    if(ok) { if(hh_finish(&f,1)){hh_process_fenced=1;result=-1;}else result=1; }
    else if(r==HD_STORE_FAILURE&&rd>=0&&!strcmp(seen,expected)) {
        if(hh_finish(&f,1)){hh_process_fenced=1;result=-1;}else result=0;
    } else {
        hh_process_fenced=1;(void)hh_finish(&f,0);result=-1;
        fprintf(stderr,"[treasure hunts] checkpoint transition uncertain; persistent intent retained\n");
    }
done:
    free(tag);free(item);return result;
}
static void hh_report(creature *p,const hd_hunt *h,const struct hd_hunt_site *site) {
    const hd_tier_profile *tier=&hd_tiers[h->tier];char chart[64];
    print(p->fd,"\n%s Treasure Map | %s\n%s\nGuardian: %s | Progress %u/%u\n",
        tier->name,site->place,site->clue,site->guardian,h->progress,tier->guardians);
    if(h->mode==HD_HUNT_SURVEY) {
        if(hd_survey_chart(site->room,chart))print(p->fd,
            "Survey route: %s\n%s\nX = cache; o = route waypoint.\n",
            site->room<8966U?"Wharfside trail (west to east)":"Ruins trail (west to east)",chart);
        print(p->fd,"Hold your survey map when confronting guardians and claiming the chest.\n");
        if(h->progress==tier->guardians)print(p->fd,"The ward is ready. Return to X and type open chest.\n");
        print(p->fd,"This map will not expire. You may acquire another after claiming or abandoning it.\n");
    } else {
        if(h->progress==tier->guardians)print(p->fd,"The ward is ready. Return here and type open chest.\n");
        else print(p->fd,"Defeat the marked guardian here, then open chest at this location.\n");
        print(p->fd,"This previously issued map expires at the original six-hour boundary.\n");
    }
}
static int hh_active(const hd_hunt *h,uint64_t window) {
    return h->status==HD_HUNT_ACTIVE&&(h->mode==HD_HUNT_SURVEY||h->window==window);
}
int hd_hunt_native_look_map(creature *p,cmd *cmnd) {
    struct hd_hunt_catalog c;hd_hunt h;char expected[65];
    if(!p||!cmnd||cmnd->num!=2||strcmp(cmnd->str[1],"map")||!hh_eligible(p)||hh_paused())return 0;
    if(hh_catalog(&c)!=1||hh_state(p,expected,&h)!=1||h.mode!=HD_HUNT_SURVEY||
       !hh_active(&h,hh_window())||!hh_same(&h,&c)||!hh_has_survey(p,&h))return 0;
    hh_report(p,&h,hd_hunt_site(&c,h.site));return 1;
}
/* The compass is a real standalone command, usable only with a bound
 * physical map in the held slot. Bearings are intentionally approximate. */
int hd_hunt_compass(creature *p,cmd *cmnd) {
    struct hd_hunt_catalog c;hd_hunt h;char expected[65];
    unsigned steps;enum hd_survey_bearing bearing;const char *distance;
    if(!p||!cmnd)return 0;
    if(cmnd->num!=1){print(p->fd,"Usage: compass\n");return 0;}
    if(!hh_eligible(p)||F_ISSET(p,PBLIND)||hh_paused()||hh_catalog(&c)!=1||
       hh_state(p,expected,&h)!=1||h.mode!=HD_HUNT_SURVEY||!hh_active(&h,hh_window())||
       !hh_same(&h,&c)||!hh_held_survey(p,&h)){
        print(p->fd,"Hold your matching wilderness survey map to take a compass reading.\n");return 0;
    }
    bearing=hd_survey_bearing_for((unsigned)p->rom_num,h.site,&steps);
    if(bearing==HD_SURVEY_UNKNOWN){print(p->fd,"Your compass cannot read this terrain. Follow the survey clue onto its marked trail.\n");return 0;}
    if(bearing==HD_SURVEY_HERE){print(p->fd,"The survey points to this very location.\n");return 0;}
    distance=steps<=2U?"close by":steps<=5U?"a short journey":"farther along the trail";
    print(p->fd,"Compass: %s, %s.\n",bearing==HD_SURVEY_EAST?"east":"west",distance);
    return 0;
}
int hd_hunt_native_locate(creature *p,cmd *cmnd) {
    struct hd_hunt_catalog c;hd_hunt h;char expected[65];uint64_t window;int r,abandon;
    if(!p||!cmnd||cmnd->num<2||strcmp(cmnd->str[1],"treasure"))return 0;
    abandon=cmnd->num==4&&!strcmp(cmnd->str[2],"abandon")&&!strcmp(cmnd->str[3],"confirm");
    if(cmnd->num!=2&&!abandon){print(p->fd,"Usage: locate treasure | locate treasure abandon confirm\n");return 1;}
    if(!hh_eligible(p)){print(p->fd,"Treasure hunts are available to ordinary living adventurers.\n");return 1;}
    if(hh_paused()){print(p->fd,"Treasure hunts are paused for verification.\n");return 1;}
    if(hh_catalog(&c)!=1||!(window=hh_window())){print(p->fd,"Treasure maps are currently unavailable.\n");return 1;}
    r=hh_state(p,expected,&h);
    if(r<0||(r==1&&h.mode==HD_HUNT_LEGACY&&h.window>window)){print(p->fd,"Your treasure record could not be verified.\n");return 1;}
    if(r==1&&hh_active(&h,window)) {
        if(!hh_same(&h,&c)){print(p->fd,"Your issued map is unavailable pending review. No new map issued.\n");return 1;}
        if(h.mode==HD_HUNT_SURVEY) {
            if(abandon) {
                object *held=hh_held_survey(p,&h);h.status=HD_HUNT_ABANDONED;
                r=hh_commit(p,expected,&h,NULL,0,NULL,held);
                print(p->fd,r==1?"Your survey is abandoned. The old map is no longer valid.\n":
                    r<0?"Treasure hunts are paused for verification.\n":"Your survey could not be abandoned.\n");return 1;
            }
            if(!hh_has_survey(p,&h)){print(p->fd,"Your bound survey map is missing. Recover it, or type locate treasure abandon confirm.\n");return 1;}
        } else if(abandon){print(p->fd,"This earlier map retains its original expiry window.\n");return 1;}
        hh_report(p,&h,hd_hunt_site(&c,h.site));return 1;
    }
    print(p->fd,"Explore Oceancrest and defeat level-appropriate wilderness monsters for a chance to earn a physical survey map.\n");
    print(p->fd,"When one drops, use look map and hold map. No automatic map issuance.\n");
    return 1;
}
static void hh_try_survey_drop(creature *p,creature *victim,const struct hd_hunt_catalog *c,
                               const hd_hunt *old,const char *expected,uint64_t window) {
    hd_hunt next;unsigned elig[HD_HUNT_SITE_MAX],n=0,i,roll,goldroll,lootroll,tier;
    hd_tier_reward reward;object *map;int r;
    if(!hd_survey_issue_allowed(old,window)||!hh_roll(10000U,&roll)||
       !hd_survey_map_roll((unsigned)p->level,(unsigned)victim->level,roll))return;
    tier=hd_hunt_tier_for_level((unsigned)p->level);
    for(i=0;i<c->count;++i)if(c->sites[i].tier==tier&&c->sites[i].level<=(unsigned)p->level)elig[n++]=i;
    if(!n||!hh_roll(n,&roll)||!hh_roll(hd_tiers[tier].gold_max-hd_tiers[tier].gold_min+1U,&goldroll)||
       !hh_roll(10000U,&lootroll)||!hd_tier_select((enum hd_tier)tier,goldroll,lootroll,&reward))return;
    memset(&next,0,sizeof next);next.window=hd_survey_next_serial(old,window);
    next.site=c->sites[elig[roll]].room;next.tier=tier;next.gold=reward.gold;
    next.item=reward.kind==HD_LOOT_GOLD_ONLY?0U:tier*3U+(unsigned)reward.kind;
    next.status=HD_HUNT_ACTIVE;next.mode=HD_HUNT_SURVEY;strcpy(next.catalog,c->fingerprint);
    map=hh_survey_item(p,&next);if(!map)return;
    r=hh_commit(p,expected,&next,NULL,0,map,NULL);
    if(r==1)print(p->fd,"The defeated foe carried a wilderness survey map. You recover it! Type look map, then hold map.\n");
    else if(r<0)print(p->fd,"The survey map transaction needs verification.\n");
    else print(p->fd,"You were unable to recover the survey map. Check your carrying capacity.\n");
}
static void hd_hunt_native_death(creature *victim,creature *killer) {
    struct hd_hunt_catalog c;const struct hd_hunt_site *site;hd_hunt h;char expected[65];int r;uint64_t window;
    if(!victim||victim->type!=MONSTER||!killer||killer->type!=PLAYER||
       victim->rom_num!=killer->rom_num||hh_catalog(&c)!=1||
       !(site=hd_hunt_site(&c,(unsigned)victim->rom_num))||strcmp(victim->name,site->guardian)||
       (unsigned)victim->level!=site->level||!hh_eligible(killer)||hh_paused()||!(window=hh_window()))return;
    r=hh_state(killer,expected,&h);if(r<0)return;
    if(r==0||!hh_active(&h,window)) {hh_try_survey_drop(killer,victim,&c,r==1?&h:NULL,expected,window);return;}
    if(h.site!=site->room||!hh_same(&h,&c)||h.progress>=h.tier+1U)return;
    if(h.mode==HD_HUNT_SURVEY&&!hh_held_survey(killer,&h)) {
        print(killer->fd,"Hold your matching survey map to weaken its guardian ward.\n");return;
    }
    ++h.progress;r=hh_commit(killer,expected,&h,NULL,0,NULL,NULL);
    if(r==1)print(killer->fd,"Treasure guardian ward: %u/%u. %s\n",h.progress,h.tier+1U,
        h.progress==h.tier+1U?"The chest seal is ready.":"Continue your hunt.");
    else if(r<0)print(killer->fd,"Treasure guardian progress requires verification.\n");
}
static int hd_hunt_native_open(creature *p,cmd *cmnd) {
    struct hd_hunt_catalog c;const struct hd_hunt_site *site;const struct hd_hunt_reward *reward;
    hd_hunt h;char expected[65];int r;object *held=NULL;
    if(!p||!cmnd||cmnd->num!=2||strcmp(cmnd->str[1],"chest")||hh_catalog(&c)!=1||
       !(site=hd_hunt_site(&c,(unsigned)p->rom_num)))return 0;
    if(!hh_eligible(p)||hh_paused()){print(p->fd,"Treasure hunts are unavailable or paused for verification.\n");return 1;}
    if(hh_state(p,expected,&h)!=1||(h.mode==HD_HUNT_LEGACY&&h.window!=hh_window())||h.site!=site->room||!hh_same(&h,&c)) {
        print(p->fd,"You need the matching issued treasure map. Type locate treasure.\n");return 1;
    }
    if(h.status==HD_HUNT_PAID){print(p->fd,"You have already claimed this map's treasure.\n");return 1;}
    if(h.status==HD_HUNT_ABANDONED){print(p->fd,"This survey has been abandoned.\n");return 1;}
    if(h.mode==HD_HUNT_SURVEY&&!(held=hh_held_survey(p,&h))){print(p->fd,"Hold the matching wilderness survey map to open this chest.\n");return 1;}
    if(h.progress<h.tier+1U){print(p->fd,"The chest remains warded: %u/%u guardians defeated.\n",h.progress,h.tier+1U);return 1;}
    reward=h.item?hd_hunt_reward(&c,h.item):NULL;h.status=HD_HUNT_PAID;
    r=hh_commit(p,expected,&h,reward,h.gold,NULL,held);
    if(r==1) {
        if(reward&&reward->kind==3U)print(p->fd,"You claim %u treasure gold and a unique relic: %s!\n",h.gold,reward->variant_name);
        else if(reward)print(p->fd,"You claim %u treasure gold and a treasure item.\n",h.gold);
        else print(p->fd,"You claim %u treasure gold.\n",h.gold);
    } else if(r<0)print(p->fd,"Treasure reward verification is pending. Further hunts paused.\n");
    else print(p->fd,"The chest remains unclaimed. Check your carrying capacity; no reward granted.\n");
    return 1;
}
