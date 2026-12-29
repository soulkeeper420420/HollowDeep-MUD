/* Exercise actual transformed native info()/health() and the real read-only
 * provision adapter. The private checkpoint API is a synthetic fixture. */
#include "mstruct.h"
#include "provision_native.h"
#include "provisions.h"
#ifdef HD_CHARACTER_SURVIVAL
#include "survival_profile.h"
#endif
#include "provision_items.h"
#ifdef HD_PROFESSIONS
#include "profession_native.h"
#include "wilderness_crafts.h"
#include "profession_profile.h"
#endif
#include <time.h>
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>

struct { creature *ply; iobuf *io; extra *extr; } Ply[PMAX];
struct { char *splstr; int splno; int (*splfn)(); } spllist[128];
char class_str[20][15]={"","Fighter"};
char race_str[20][15]={"","Human"};
long needed_exp[25]={1000};
static char output[8192],records[2][65];
static creature players[2];
static iobuf io[2];
static room place;
static cmd cmnd;
static int reads,saves,updates,read_status=1,staff_eligible=1,home_pending,remort_pending;
static int target_fd,store_enabled,store_reject;
static unsigned purchase_price;static int carry_count,carry_weight;
static unsigned checks;
#define CHECK(c) do {++checks;if(!(c)){fprintf(stderr,"line %d: %s\n%s",__LINE__,#c,output);exit(1);}}while(0)
extern int health(creature *,cmd *),info(creature *,cmd *);
extern void info_2(int,int,char *);

void print(int fd,const char *fmt,...) {
    va_list ap;size_t n=strlen(output);int wrote;
    CHECK(fd==target_fd);va_start(ap,fmt);
    wrote=vsnprintf(output+n,sizeof output-n,fmt,ap);va_end(ap);
    CHECK(wrote>=0&&(size_t)wrote<sizeof output-n);
}
int hd_store_read_provision(const char *name,char *raw) {
    ++reads;
    CHECK(!strcmp(name,players[target_fd].name));
    if(read_status!=1){*raw=0;return read_status;}
    memcpy(raw,records[target_fd],65);return 1;
}
int hd_store_save_provision(const char *name,creature *p,const char *old,const char *next) {
    ++saves;CHECK(store_enabled);CHECK(!strcmp(name,players[target_fd].name));
    CHECK(!strcmp(old,records[target_fd]));CHECK(p->gold==players[target_fd].gold-(long)purchase_price&&p->experience==players[target_fd].experience&&p->hpcur==players[target_fd].hpcur);
    if(store_reject)return -1;
    memcpy(records[target_fd],next,65);return 0;
}
#ifdef HD_PROFESSIONS
static char profession_records[2][65];
static int profession_saves,profession_skew,profession_contexts;
struct hd_profession_context { creature *owner; char provision[65],profession[65]; };
int hd_store_prepare_profession(const char *name,const char *old,
                                struct hd_profession_context **out,char prior[65]){
    struct hd_profession_context *ctx;
    CHECK(out&&!*out&&!strcmp(name,players[target_fd].name));
    CHECK(!strcmp(old,records[target_fd]));
    CHECK(hd_profession_session_owns(&players[target_fd]));
    ctx=calloc(1,sizeof *ctx);CHECK(ctx);
    ctx->owner=&players[target_fd];memcpy(ctx->provision,old,65);
    memcpy(ctx->profession,profession_records[target_fd],65);
    memcpy(prior,ctx->profession,65);*out=ctx;++profession_contexts;
    return !!prior[0];
}
void hd_store_dispose_profession(struct hd_profession_context *ctx){
    if(ctx){CHECK(profession_contexts==1);--profession_contexts;free(ctx);}
}
int hd_store_read_profession(const char *name,char out[65]){
    CHECK(!strcmp(name,players[target_fd].name));
    memcpy(out,profession_records[target_fd],65);
    return !!out[0];
}
static unsigned profession_fixture_quantity(const creature *p,const char *key){
    unsigned n=0;const otag *tag;
    for(tag=p->first_obj;tag;tag=tag->next_tag)if(!strcmp(tag->obj->key[0],key))++n;
    return n;
}
int hd_store_save_profession_checked(const char *name,creature *before,creature *p,
                            const char *old,const char *next,const char *prior,
                            const char *proposed,unsigned action,const struct hd_profession_context *ctx){
    char derived[65];int r;hdtr4_book book={0};
    CHECK(ctx&&profession_contexts==1&&ctx->owner==before&&before==&players[target_fd]);
    CHECK(hd_profession_session_owns(before));
    CHECK(!strcmp(old,ctx->provision)&&!strcmp(prior,ctx->profession));
    CHECK(!strcmp(prior,profession_records[target_fd]));
    CHECK(hd_profession_next(old,next,prior,action,derived)&&!strcmp(derived,proposed));
    CHECK(!hdtr4_add(&book,HD_PROVISION_RECEIPT,old));
    if(prior[0])CHECK(!hdtr4_add(&book,HD_PROFESSION_RECEIPT,prior));
    CHECK(hd_profession_cas(&book,old,next,prior,proposed,action)==0);
    CHECK(hd_profession_cas(&book,old,next,prior,proposed,action)==1);
    CHECK(hd_profession_get(&book,derived)==1&&!strcmp(derived,proposed));
    if(action==HD_PROFESSION_FISH)CHECK(profession_fixture_quantity(p,"rawfish")==profession_fixture_quantity(before,"rawfish")+1);
    else if(action==HD_PROFESSION_FORAGE){
        const char *names[]={"berries","herbs","mushrooms"};unsigned changed=0,j;
        for(j=0;j<3;++j){unsigned a=profession_fixture_quantity(before,names[j]),b=profession_fixture_quantity(p,names[j]);CHECK(b==a||b==a+1);changed+=b-a;}
        CHECK(changed==1);
    }else{
        unsigned i,matched=0;
        CHECK(action==HD_PROFESSION_COOK);
        for(i=0;i<sizeof hd_craft_recipes/sizeof hd_craft_recipes[0];++i){
            const hd_craft_recipe *recipe=&hd_craft_recipes[i];unsigned same=!strcmp(recipe->one,recipe->two);
            if(profession_fixture_quantity(p,recipe->result)!=profession_fixture_quantity(before,recipe->result)+1)continue;
            CHECK(profession_fixture_quantity(p,recipe->one)+1+same==profession_fixture_quantity(before,recipe->one));
            CHECK(profession_fixture_quantity(p,recipe->two)+1+same==profession_fixture_quantity(before,recipe->two));
            ++matched;
        }
        CHECK(matched==1);
    }
    ++profession_saves;
    r=hd_store_save_provision(name,p,old,next);
    if(!r&&!profession_skew)memcpy(profession_records[target_fd],proposed,65);
    return r;
}
int is_enm_crt(char *name,creature *p){(void)name;(void)p;return 0;}
#endif
int hd_staff_hunt_eligible(creature *p){(void)p;return staff_eligible;}
int hd_home_pending_reload(const creature *p){(void)p;return home_pending;}
int hd_remort_pending_reload(const creature *p){(void)p;return remort_pending;}
void update_ply(creature *p){CHECK(p==&players[target_fd]);++updates;}
int count_inv(creature *p,int ignored){(void)p;(void)ignored;return carry_count;}
int weight_ply(creature *p){(void)p;return carry_weight;}
int profic(creature *p,int realm){(void)p;(void)realm;return 0;}
int mprofic(creature *p,int realm){(void)p;(void)realm;return 0;}
char *title_ply(creature *p){(void)p;return "Fighter";}
void output_buf(void){}
void command(int fd,int param,char *input){(void)fd;(void)param;(void)input;}
int fixture_time(clockid_t clk,struct timespec *ts){(void)clk;ts->tv_sec=10000;ts->tv_nsec=0;return 0;}
int max_weight(creature *p){(void)p;return 100;}
void free_obj(object *o){free(o);}
void die(creature *p,creature *a){(void)p;(void)a;abort();}
object *find_obj(creature *p,otag *tag,char *key,long ordinal){
    (void)p;
    for(;tag;tag=tag->next_tag)if(!strcmp(tag->obj->key[0],key)&&--ordinal==0)return tag->obj;
    return NULL;
}
static void stock(creature *p,const hd_provision_item *d){
    otag *tag=calloc(1,sizeof *tag);object *o=calloc(1,sizeof *o);
    CHECK(tag&&o&&!p->first_obj);
    strcpy(o->name,d->name);strcpy(o->description,d->description);strcpy(o->key[0],d->key);
    snprintf(o->use_output,sizeof o->use_output,"HDP2:%s",d->key);o->type=MISC;o->weight=d->weight;o->value=d->gold;
    o->shotscur=o->shotsmax=1;o->parent_crt=p;tag->obj=o;p->first_obj=tag;
}
static void stock_clear(creature *p){
    otag *t=p->first_obj;CHECK(t&&!t->next_tag);free(t->obj);free(t);p->first_obj=NULL;
}
static void consume(creature *p,const hd_provision_item *d,cmd *c){
    memset(c,0,sizeof *c);c->num=2;c->val[1]=1;strcpy(c->str[1],d->key);
    if(d->kind==HD_PROVISION_FOOD)CHECK(!hd_provision_eat(p,c));
    else CHECK(hd_provision_drink(p,c));
}

static void expect(const char *a){CHECK(strstr(output,a)!=NULL);}
static void reset_output(int fd) {
    output[0]=0;target_fd=fd;reads=0;updates=0;
}
static void assert_personal_unchanged(const creature *before,const creature *after,int pager) {
    creature expected=*before;
    if(pager)F_SET(&expected,PREADI);
    CHECK(!memcmp(&expected,after,sizeof expected));CHECK(!saves);
}
int main(void) {
    int i;hd_provision_state s;creature before,other;
    CHECK(!mkdir("hollowdeep-data",0700));
    hd_provision_init(&s);CHECK(hd_provision_encode(&s,records[0]));
    s.food=900;s.water=0;s.water_empty=1;CHECK(hd_provision_encode(&s,records[1]));
    for(i=0;i<2;++i){
        snprintf(players[i].name,sizeof players[i].name,"Player%c",'A'+i);
        players[i].fd=i;players[i].type=PLAYER;players[i].class=1;players[i].level=1;
        players[i].hpcur=players[i].hpmax=100;players[i].mpcur=players[i].mpmax=80;
        players[i].race=1;players[i].parent_rom=&place;
        Ply[i].ply=&players[i];Ply[i].io=&io[i];
        hd_provision_session_start(&players[i]);
    }
#ifdef HD_CHARACTER_SURVIVAL
    {
        struct hd_survival_profile view={0},unchanged;
        char saved[65];int before_reads;
        reset_output(0);memcpy(saved,records[0],65);before=players[0];
        CHECK(hd_survival_profile_read(&players[0],&view));
        CHECK(view.status==HD_SURVIVAL_RECORDED&&view.food==3600&&view.water==2700&&!view.gather_wait);
        CHECK(reads==1&&!updates&&!saves&&!memcmp(saved,records[0],65));
        assert_personal_unchanged(&before,&players[0],0);
        reset_output(1);CHECK(hd_survival_profile_read(&players[1],&view));
        CHECK(view.food==900&&!view.water&&view.water_empty==1);
        reset_output(0);hd_provision_init(&s);s.scale=HD_PROVISION_SCALE_LEGACY;s.food=3600;s.water=2700;s.gather_wait=180;
        CHECK(hd_provision_encode(&s,records[0]));memcpy(saved,records[0],65);
        CHECK(hd_survival_profile_read(&players[0],&view));
        CHECK(view.food==1800&&view.water==1350&&view.gather_wait==180);
        CHECK(!memcmp(saved,records[0],65)&&!saves);
        reset_output(0);read_status=0;CHECK(hd_survival_profile_read(&players[0],&view));
        CHECK(view.status==HD_SURVIVAL_NOT_RECORDED&&!view.food&&!view.gather_wait);
        read_status=-1;CHECK(hd_survival_profile_read(&players[0],&view));CHECK(view.status==HD_SURVIVAL_UNAVAILABLE&&!view.water);
        read_status=1;players[0].class=CARETAKER;before_reads=reads;
        CHECK(hd_survival_profile_read(&players[0],&view));CHECK(view.status==HD_SURVIVAL_EXEMPT&&reads==before_reads);
        players[0].class=1;unchanged=view;F_SET(&players[0],PALIAS);
        CHECK(!hd_survival_profile_read(&players[0],&view));CHECK(!memcmp(&view,&unchanged,sizeof view));F_CLR(&players[0],PALIAS);
        hd_provision_init(&s);CHECK(hd_provision_encode(&s,records[0]));
        CHECK(!saves&&!updates);
    }
#endif
    cmnd.num=1;
    reset_output(0);before=players[0];other=players[1];
    CHECK(!health(&players[0],&cmnd));
    expect("Hit Points");expect("Gold Pieces");
    expect("Hunger (food): 10.00/10 (normal)");
    expect("Thirst (water): 10.00/10 (normal)");
    CHECK(reads==1&&!updates);assert_personal_unchanged(&before,&players[0],0);
    CHECK(!memcmp(&other,&players[1],sizeof other));
    reset_output(1);before=players[1];other=players[0];
    CHECK(info(&players[1],&cmnd)==DOPROMPT);
    expect("Hunger (food): 2.50/10 (low)");
    expect("Thirst (water): 0.00/10 (empty; 14m 59s grace)");
    CHECK(strstr(output,"Hunger (food)")<strstr(output,"Proficiencies:"));
    expect("Hit Return, Q to Quit");CHECK(io[1].fn==info_2&&io[1].fnparam==1&&reads==1&&updates==1);
    assert_personal_unchanged(&before,&players[1],1);CHECK(!memcmp(&other,&players[0],sizeof other));
    CHECK(!strstr(output,"10.00/10 (normal)"));
    reset_output(1);s.food=0;s.food_empty=900;s.water=1;s.water_empty=0;
    CHECK(hd_provision_encode(&s,records[1]));before=players[1];
    CHECK(!health(&players[1],&cmnd));expect("Hunger (food): 0.00/10 (critical)");expect("Thirst (water): <0.01/10 (low)");assert_personal_unchanged(&before,&players[1],0);
    reset_output(0);read_status=0;before=players[0];hd_provision_show(&players[0]);expect("not yet recorded");CHECK(reads==1);assert_personal_unchanged(&before,&players[0],0);
    reset_output(0);read_status=-1;hd_provision_show(&players[0]);expect("paused or unavailable");CHECK(reads==1);
    reset_output(0);read_status=1;records[0][0]='z';hd_provision_show(&players[0]);expect("paused or unavailable");CHECK(reads==1);
    reset_output(0);hd_provision_init(&s);CHECK(hd_provision_encode(&s,records[0]));hd_provision_show(&players[0]);expect("10.00/10");CHECK(reads==1);
    reset_output(0);players[0].class=CARETAKER;hd_provision_show(&players[0]);expect("staff exemption");CHECK(!reads);
    players[0].class=1;
    reset_output(0);staff_eligible=0;hd_provision_show(&players[0]);expect("paused or unavailable");CHECK(!reads);staff_eligible=1;
    reset_output(0);home_pending=1;hd_provision_show(&players[0]);expect("paused or unavailable");CHECK(!reads);home_pending=0;
    reset_output(0);remort_pending=1;hd_provision_show(&players[0]);expect("paused or unavailable");CHECK(!reads);remort_pending=0;
    reset_output(0);FILE *f=fopen("hollowdeep-data/provisions.pending","w");CHECK(f);fclose(f);
    hd_provision_show(&players[0]);expect("paused or unavailable");CHECK(!reads);CHECK(!unlink("hollowdeep-data/provisions.pending"));
    reset_output(0);hd_provision_session_stop(&players[0]);hd_provision_show(&players[0]);expect("paused or unavailable");CHECK(!reads);
    hd_provision_session_start(&players[0]);reset_output(0);Ply[0].ply=&players[1];hd_provision_show(&players[0]);CHECK(!output[0]&&!reads);
    Ply[0].ply=&players[0];reset_output(0);F_SET(&players[0],PBLIND);
    CHECK(!health(&players[0],&cmnd));expect("blind");CHECK(!strstr(output,"Hunger")&&!reads);F_CLR(&players[0],PBLIND);
    reset_output(0);players[0].hpcur=0;hd_provision_show(&players[0]);expect("paused or unavailable");CHECK(!reads&&!saves);
    /* Every physical edible/drinkable item runs through the real native
       lookup, consumption, transactional receipt commit/readback, and
       verified successful feedback. No real account store is accessed. */
    players[0].hpcur=100;players[0].gold=123;players[0].experience=456;store_enabled=1;
    for(i=0;i<(int)HD_PROVISION_ITEM_COUNT;++i){
        const hd_provision_item *d=&hd_provision_items[i];hd_provision_state decoded;
        unsigned prior_saves=saves;char gain[HD_PROVISION_POINTS_TEXT],expected[80];
        if(d->kind==HD_PROVISION_MATERIAL)continue;
        hd_provision_init(&s);s.food=s.water=0;CHECK(hd_provision_encode(&s,records[0]));
        stock(&players[0],d);reset_output(0);consume(&players[0],d,&cmnd);
        CHECK(!players[0].first_obj&&saves==(int)prior_saves+1);
        CHECK(hd_provision_decode(records[0],&decoded)&&decoded.revision==2);
        CHECK(decoded.food==(d->kind==HD_PROVISION_FOOD?d->seconds:0));
        CHECK(decoded.water==(d->kind==HD_PROVISION_WATER?d->seconds:0));
        CHECK(hd_provision_points_text(d->seconds,d->kind==HD_PROVISION_FOOD?HD_PROVISION_FOOD_MAX:HD_PROVISION_WATER_MAX,gain));
        snprintf(expected,sizeof expected,"%s +%s points; %s/10 now.",d->kind==HD_PROVISION_FOOD?"Hunger":"Thirst",gain,gain);expect(expected);
        CHECK(players[0].gold==123&&players[0].experience==456&&players[0].hpcur==100);
        CHECK(access("hollowdeep-data/provisions.pending",F_OK)!=0);
    }
    /* Partial top-up shows the actual clamped gain; already full refuses
       without item loss, extra save, or a misleading successful notice. */
    {const hd_provision_item *bread=hd_provision_item_for_key("bread");int saved=saves;
     hd_provision_init(&s);s.food=3599;CHECK(hd_provision_encode(&s,records[0]));
     stock(&players[0],bread);reset_output(0);consume(&players[0],bread,&cmnd);
     expect("Hunger +<0.01 points; 10.00/10 now.");CHECK(saves==saved+1&&!players[0].first_obj);
     CHECK(hd_provision_decode(records[0],&s)&&s.food==3600&&s.water==2700);
     stock(&players[0],bread);reset_output(0);consume(&players[0],bread,&cmnd);
     expect("You do not need that provision yet");CHECK(saves==saved+1&&players[0].first_obj&&!strstr(output,"+"));stock_clear(&players[0]);
     s.food=0;CHECK(hd_provision_encode(&s,records[0]));stock(&players[0],bread);
     store_reject=1;reset_output(0);consume(&players[0],bread,&cmnd);store_reject=0;
     expect("The provision could not be saved");CHECK(saves==saved+2&&players[0].first_obj&&!strstr(output,"+"));
     CHECK(hd_provision_decode(records[0],&s)&&!s.food&&s.water==2700);stock_clear(&players[0]);
     reset_output(0);cmnd.num=1;CHECK(!hd_provision_status(&players[0],&cmnd));
     expect("Hunger (food): 0.00/10");expect("Thirst (water): 10.00/10");expect("one food point lasts 6 online minutes");
     CHECK(saves==saved+2);
    }
    /* A legacy receipt is projected read-only even before its first
       authenticated transaction. Migration is its own verified commit. */
    {hd_provision_state decoded;char oldwire[65];int saved=saves;
     hd_provision_init(&s);s.scale=HD_PROVISION_SCALE_LEGACY;s.food=7199;s.water=0;
     s.water_empty=899;s.gather_wait=137;s.revision=17;
     CHECK(hd_provision_encode(&s,records[0]));memcpy(oldwire,records[0],65);
     reset_output(0);hd_provision_show(&players[0]);
     expect("Hunger (food): 9.99/10");expect("Thirst (water): 0.00/10 (empty; 0m 01s grace)");
     CHECK(saves==saved&&!strcmp(oldwire,records[0]));CHECK(hd_provision_regen_amount(&players[0],4)==0);
     CHECK(saves==saved&&!strcmp(oldwire,records[0]));
     reset_output(0);cmnd.num=1;CHECK(!hd_provision_status(&players[0],&cmnd));
     CHECK(saves==saved+1&&hd_provision_decode(records[0],&decoded)&&decoded.scale==HD_PROVISION_SCALE_CURRENT);
     CHECK(decoded.food==3599&&!decoded.water&&decoded.water_empty==899&&decoded.gather_wait==137&&decoded.revision==18);
     CHECK(records[0][1]=='4');
     reset_output(0);CHECK(!hd_provision_status(&players[0],&cmnd)&&saves==saved+1);
    }
    /* A failed migration never consumes the item. A later verified
       migration followed by the separate consume increments twice. */
    {const hd_provision_item *bread=hd_provision_item_for_key("bread");int saved=saves;
     char oldwire[65];
     hd_provision_init(&s);s.scale=HD_PROVISION_SCALE_LEGACY;s.food=1800;s.water=5400;
     CHECK(hd_provision_encode(&s,records[0]));memcpy(oldwire,records[0],65);stock(&players[0],bread);
     store_reject=1;reset_output(0);consume(&players[0],bread,&cmnd);store_reject=0;
     CHECK(saves==saved+1&&players[0].first_obj&&!strcmp(oldwire,records[0]));CHECK(!strstr(output,"+"));
     reset_output(0);consume(&players[0],bread,&cmnd);expect("Hunger +1.00 points; 3.50/10 now.");
     CHECK(!players[0].first_obj&&saves==saved+3&&hd_provision_decode(records[0],&s));
     CHECK(s.scale==HD_PROVISION_SCALE_CURRENT&&s.food==1260&&s.water==2700&&s.revision==3);
    }
    /* Empty-only station retains its proportional restoration and original
       no-inventory-grant contract; grace counters are cleared on relief. */
    {int saved=saves;hd_provision_init(&s);s.food=s.water=0;s.food_empty=899;s.water_empty=900;
     CHECK(hd_provision_encode(&s,records[0]));place.rom_num=1;
     reset_output(0);memset(&cmnd,0,sizeof cmnd);cmnd.num=2;cmnd.val[1]=1;strcpy(cmnd.str[1],"meal");
     CHECK(!hd_provision_eat(&players[0],&cmnd));expect("Hunger +1.25 points; 1.25/10 now.");
     reset_output(0);strcpy(cmnd.str[1],"fountain");CHECK(hd_provision_drink(&players[0],&cmnd));
     expect("Thirst +1.66 points; 1.66/10 now.");
     CHECK(saves==saved+2&&!players[0].first_obj&&hd_provision_decode(records[0],&s));
     CHECK(s.food==450&&s.water==450&&!s.food_empty&&!s.water_empty);
     reset_output(0);CHECK(hd_provision_drink(&players[0],&cmnd));expect("Emergency relief is only for an empty reserve");CHECK(saves==saved+2);
    }
    /* Both additional stock identities go through the actual native buy
       adapter in each approved shop and then the actual eat handler. */
    {const int shops[]={2252,1888,1885,2316};const char *keys[]={"jerky","sandwich"};int j,k;
     object offer,unchanged;otag *t;char notice[120];long gold_before;
     for(j=0;j<4;++j)for(k=0;k<2;++k){
        const hd_provision_item *d=hd_provision_item_for_key(keys[k]);int saved=saves;
        hd_provision_init(&s);s.food=0;CHECK(hd_provision_encode(&s,records[0]));
        place.rom_num=shops[j];F_SET(&place,RSHOPP);players[0].gold=123;gold_before=players[0].gold;
        stock(&players[0],d);t=players[0].first_obj;offer=*t->obj;stock_clear(&players[0]);
        offer.parent_crt=NULL;F_SET(&offer,OPERMT);unchanged=offer;
        purchase_price=d->gold;reset_output(0);CHECK(hd_provision_buy(&players[0],&offer));purchase_price=0;
        snprintf(notice,sizeof notice,"Bought %s for %u gold.",d->name,d->gold);expect(notice);
        CHECK(!memcmp(&offer,&unchanged,sizeof offer)&&players[0].gold==gold_before-(long)d->gold&&saves==saved+1);
        t=players[0].first_obj;CHECK(t&&!t->next_tag&&!F_ISSET(t->obj,OPERMT)&&t->obj!=&offer&&!strcmp(t->obj->key[0],d->key));
        CHECK(hd_provision_decode(records[0],&s)&&!s.food&&s.revision==2);
        reset_output(0);consume(&players[0],d,&cmnd);
        CHECK(!players[0].first_obj&&saves==saved+2&&hd_provision_decode(records[0],&s));
        CHECK(s.food==d->seconds&&s.revision==3&&players[0].gold==gold_before-(long)d->gold);
     }
     /* Wrong place, forged metadata, poor player, full backpack, rejected
        native save and invalid non-permanent stock do not grant items. */
     {const hd_provision_item *d=hd_provision_item_for_key("sandwich");int saved=saves;
      stock(&players[0],d);offer=*players[0].first_obj->obj;stock_clear(&players[0]);offer.parent_crt=NULL;F_SET(&offer,OPERMT);unchanged=offer;
      place.rom_num=1005;reset_output(0);CHECK(hd_provision_buy(&players[0],&offer));expect("unavailable");
      place.rom_num=2252;offer.value++;reset_output(0);CHECK(hd_provision_buy(&players[0],&offer));expect("unavailable");offer=unchanged;
      F_CLR(&offer,OPERMT);reset_output(0);CHECK(hd_provision_buy(&players[0],&offer));expect("unavailable");offer=unchanged;
      players[0].gold=0;reset_output(0);CHECK(hd_provision_buy(&players[0],&offer));expect("enough gold");
      players[0].gold=123;carry_count=80;reset_output(0);CHECK(hd_provision_buy(&players[0],&offer));expect("carry anymore");carry_count=0;
      carry_weight=100;reset_output(0);CHECK(hd_provision_buy(&players[0],&offer));expect("carry anymore");carry_weight=0;
      CHECK(saves==saved&&!players[0].first_obj&&players[0].gold==123);
      purchase_price=d->gold;store_reject=1;reset_output(0);CHECK(hd_provision_buy(&players[0],&offer));store_reject=0;purchase_price=0;
      expect("Purchase not saved");CHECK(saves==saved+1&&!players[0].first_obj&&players[0].gold==123&&!memcmp(&offer,&unchanged,sizeof offer));
      CHECK(access("hollowdeep-data/provisions.pending",F_OK)!=0);
     }
     F_CLR(&place,RSHOPP);
    }
#ifdef HD_PROFESSIONS
    /* Actual native gather/cook paths. The fixture atomically stores both
       receipts; rejected paths never receive a profession point. */
    {
        hd_profession_state skills;int prior=profession_saves;char saved[65];
        otag *tag;
        hd_provision_init(&s);CHECK(hd_provision_encode(&s,records[0]));
        place.rom_num=8920;memset(&cmnd,0,sizeof cmnd);cmnd.num=1;
        reset_output(0);CHECK(!hd_craft_fish(&players[0],&cmnd));expect("fishing rod");
        CHECK(profession_saves==prior&&!profession_records[0][0]);
        stock(&players[0],hd_provision_item_for_key("rod"));
        carry_count=1;carry_weight=2;reset_output(0);CHECK(!hd_craft_fish(&players[0],&cmnd));
        expect("You gather fresh coastal fish");CHECK(profession_saves==prior+1);
        CHECK(hd_profession_decode(profession_records[0],&skills)&&skills.count[0]==1&&!skills.count[1]);
        reset_output(0);CHECK(!hd_craft_fish(&players[0],&cmnd));expect("recovering");
        CHECK(profession_saves==prior+1);
        CHECK(hd_provision_decode(records[0],&s)&&hd_provision_advance(&s,180)&&hd_provision_encode(&s,records[0]));
        place.rom_num=8924;cmnd.num=2;cmnd.val[1]=1;strcpy(cmnd.str[1],"herbs");
        carry_count=2;carry_weight=3;memcpy(saved,profession_records[0],65);
        store_reject=1;reset_output(0);CHECK(!hd_craft_forage(&players[0],&cmnd));store_reject=0;
        expect("Nothing was gathered");CHECK(!strcmp(saved,profession_records[0]));
        reset_output(0);CHECK(!hd_craft_forage(&players[0],&cmnd));expect("You gather saltleaf herbs");
        CHECK(hd_profession_decode(profession_records[0],&skills)&&skills.count[1]==1);
        place.rom_num=1005;strcpy(cmnd.str[1],"roastfish");carry_count=3;carry_weight=4;
        reset_output(0);CHECK(!hd_craft_cook(&players[0],&cmnd));expect("You cook saltleaf roasted fish");
        CHECK(hd_profession_decode(profession_records[0],&skills)&&skills.count[2]==1);
        reset_output(0);CHECK(!hd_craft_cook(&players[0],&cmnd));expect("Missing recipe ingredients");
        CHECK(profession_saves==prior+4);
        cmnd.num=1;reset_output(0);CHECK(!hd_craft_info(&players[0],&cmnd));
        expect("Fishing: level 1 | 1/5 successful actions");expect("Foraging: level 1 | 1/5 successful actions");expect("Cooking: level 1 | 1/5 successful actions");
        CHECK(!profession_records[1][0]&&access("hollowdeep-data/provisions.pending",F_OK)!=0);
        {struct hd_profession_profile view;char previous[65];int saved=saves;
         memcpy(previous,records[0],65);reset_output(0);
         CHECK(hd_profession_profile_read(&players[0],&view)&&view.status==HD_PROFESSION_RECORDED);
         CHECK(view.count[0]==1&&view.count[1]==1&&view.count[2]==1&&!memcmp(previous,records[0],65)&&saves==saved);
         reset_output(1);CHECK(hd_profession_profile_read(&players[1],&view)&&view.status==HD_PROFESSION_UNTRAINED);
         CHECK(!view.count[0]&&!view.count[1]&&!view.count[2]);reset_output(0);}

        /* A deliberately inconsistent private-store receipt result must retain
           the persistent intent and suppress success, rather than award twice. */
        CHECK(hd_provision_decode(records[0],&s)&&hd_provision_advance(&s,180)&&hd_provision_encode(&s,records[0]));
        place.rom_num=8924;cmnd.num=2;cmnd.val[1]=1;strcpy(cmnd.str[1],"herbs");
        carry_count=2;carry_weight=3;memcpy(saved,profession_records[0],65);
        profession_skew=1;reset_output(0);CHECK(!hd_craft_forage(&players[0],&cmnd));profession_skew=0;
        expect("paused or unavailable");CHECK(!strstr(output,"You gather"));
        CHECK(!strcmp(saved,profession_records[0])&&access("hollowdeep-data/provisions.pending",F_OK)==0);
        {char intent[512];FILE *pending=fopen("hollowdeep-data/provisions.pending","r");size_t size;CHECK(pending);
         size=fread(intent,1,sizeof intent-1,pending);intent[size]=0;fclose(pending);
         CHECK(strstr(intent,"profession:2:")&&strstr(intent,saved));}
        {int count=profession_saves;reset_output(0);CHECK(!hd_craft_forage(&players[0],&cmnd));CHECK(profession_saves==count);}
        while((tag=players[0].first_obj)!=NULL){players[0].first_obj=tag->next_tag;free_obj(tag->obj);free(tag);}
    }
#endif
    printf("Native hunger/thirst display and consumption: %u checks passed (actual info, score, provisions, eat, drink and purchase handlers)\n",checks);
#ifdef HD_PROFESSIONS
    CHECK(!profession_contexts);
#endif
    return 0;
}
