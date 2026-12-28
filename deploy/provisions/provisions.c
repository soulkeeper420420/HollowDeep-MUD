#include "provisions.h"
#include <string.h>
#include <stdio.h>
#include <inttypes.h>
#include <limits.h>
static unsigned add_cap(unsigned value,unsigned delta,unsigned cap) {
    return delta>=cap-value?cap:value+delta;
}
void hd_provision_init(hd_provision_state *s) {
    if(s){memset(s,0,sizeof *s);s->revision=1;s->scale=HD_PROVISION_SCALE_CURRENT;s->food=HD_PROVISION_FOOD_MAX;s->water=HD_PROVISION_WATER_MAX;}
}
static unsigned food_max(const hd_provision_state *s){return s->scale==HD_PROVISION_SCALE_LEGACY?HD_PROVISION_FOOD_LEGACY_MAX:HD_PROVISION_FOOD_MAX;}
static unsigned water_max(const hd_provision_state *s){return s->scale==HD_PROVISION_SCALE_LEGACY?HD_PROVISION_WATER_LEGACY_MAX:HD_PROVISION_WATER_MAX;}
int hd_provision_valid(const hd_provision_state *s) {
    return s&&s->revision&&(s->scale==HD_PROVISION_SCALE_LEGACY||s->scale==HD_PROVISION_SCALE_CURRENT)&&
        s->food<=food_max(s)&&s->water<=water_max(s)&&
        s->food_empty<=HD_PROVISION_GRACE&&s->water_empty<=HD_PROVISION_GRACE&&s->gather_wait<=HD_GATHER_COOLDOWN&&
        (!s->food||!s->food_empty)&&(!s->water||!s->water_empty);
}
int hd_provision_project(const hd_provision_state *old,hd_provision_state *out) {
    hd_provision_state n;
    if(!out||!hd_provision_valid(old))return 0;
    n=*old;
    if(n.scale==HD_PROVISION_SCALE_LEGACY){
        /* Preserve fullness to within half a new second, rounding odd
         * values up unless that would invent a full reserve. Positive,
         * empty, full and low-status boundaries remain distinct. */
        n.food=n.food/2U+(n.food%2U&&n.food!=HD_PROVISION_FOOD_LEGACY_MAX-1U);
        n.water=n.water/2U+(n.water%2U&&n.water!=HD_PROVISION_WATER_LEGACY_MAX-1U);
        n.scale=HD_PROVISION_SCALE_CURRENT;
    }
    *out=n;return 1;
}
int hd_provision_migrate(hd_provision_state *s) {
    hd_provision_state n;
    if(!hd_provision_valid(s)||s->scale!=HD_PROVISION_SCALE_LEGACY||s->revision==UINT64_MAX||
       !hd_provision_project(s,&n))return 0;
    ++n.revision;*s=n;return 1;
}
static int current(const hd_provision_state *s){return hd_provision_valid(s)&&s->scale==HD_PROVISION_SCALE_CURRENT;}
static void spend(unsigned *reserve,unsigned *empty,unsigned delta) {
    unsigned excess=delta>*reserve?delta-*reserve:0;
    *reserve=delta>=*reserve?0:*reserve-delta;
    if(!*reserve)*empty=add_cap(*empty,excess,HD_PROVISION_GRACE);
}
int hd_provision_advance(hd_provision_state *s,unsigned online_seconds) {
    hd_provision_state n;
    /* Server monotonic online time only. Large jumps are rejected rather
     * than charging offline players or treating wall-clock drift as play. */
    if(!current(s)||online_seconds>HD_PROVISION_TICK_MAX)return 0;
    if(!online_seconds)return 1;
    if(s->revision==UINT64_MAX)return 0;
    n=*s;spend(&n.food,&n.food_empty,online_seconds);spend(&n.water,&n.water_empty,online_seconds);
    n.gather_wait=online_seconds>=n.gather_wait?0:n.gather_wait-online_seconds;
    ++n.revision;*s=n;return 1;
}
int hd_provision_pack(hd_provision_state *s) {
    if(!current(s)||s->revision==UINT64_MAX)return 0;
    ++s->revision;return 1;
}
int hd_provision_gather(hd_provision_state *s) {
    if(!current(s)||s->revision==UINT64_MAX||s->gather_wait)return 0;
    ++s->revision;s->gather_wait=HD_GATHER_COOLDOWN;return 1;
}
int hd_provision_consume(hd_provision_state *s,enum hd_provision_kind kind,unsigned amount) {
    hd_provision_state n;
    if(!current(s)||s->revision==UINT64_MAX||!amount)return 0;
    n=*s;
    if(kind==HD_PROVISION_FOOD&&amount<=HD_PROVISION_FOOD_MAX){
        if(n.food==HD_PROVISION_FOOD_MAX)return 0;
        n.food=add_cap(n.food,amount,HD_PROVISION_FOOD_MAX);n.food_empty=0;
    }else if(kind==HD_PROVISION_WATER&&amount<=HD_PROVISION_WATER_MAX){
        if(n.water==HD_PROVISION_WATER_MAX)return 0;
        n.water=add_cap(n.water,amount,HD_PROVISION_WATER_MAX);n.water_empty=0;
    }else return 0;
    ++n.revision;*s=n;return 1;
}
static enum hd_provision_level need_level(unsigned amount,unsigned max,unsigned empty) {
    if(!amount)return empty==HD_PROVISION_GRACE?HD_PROVISION_CRITICAL:HD_PROVISION_EMPTY;
    return amount<=max/4U?HD_PROVISION_LOW:HD_PROVISION_OK;
}
int hd_provision_effects(const hd_provision_state *s,hd_provision_effect *out) {
    hd_provision_effect r;enum hd_provision_level worse;
    if(!hd_provision_valid(s)||!out)return 0;
    r.hunger=need_level(s->food,food_max(s),s->food_empty);
    r.thirst=need_level(s->water,water_max(s),s->water_empty);
    worse=r.hunger>r.thirst?r.hunger:r.thirst;
    r.hp_regen_percent=r.mp_regen_percent=worse>=HD_PROVISION_EMPTY?0U:worse==HD_PROVISION_LOW?50U:100U;
    r.critical=worse==HD_PROVISION_CRITICAL;*out=r;return 1;
}
int hd_provision_amount_allowed(enum hd_provision_kind kind,unsigned seconds) {
    if(kind==HD_PROVISION_FOOD)
        return seconds>=HD_PROVISION_FOOD_POINT&&seconds<=5U*HD_PROVISION_FOOD_POINT&&seconds%HD_PROVISION_FOOD_POINT==0;
    if(kind==HD_PROVISION_WATER)
        return seconds==2U*HD_PROVISION_WATER_POINT||seconds==3U*HD_PROVISION_WATER_POINT||
               seconds==5U*HD_PROVISION_WATER_POINT||seconds==7U*HD_PROVISION_WATER_POINT;
    return 0;
}
int hd_provision_points_text(unsigned seconds,unsigned capacity,char out[HD_PROVISION_POINTS_TEXT]) {
    unsigned hundredths;int n;
    if(!out)return 0;
    out[0]=0;
    if((capacity!=HD_PROVISION_FOOD_MAX&&capacity!=HD_PROVISION_WATER_MAX)||seconds>capacity)return 0;
    /* At most 3,600,000, safe on the native 32-bit build. Keep underlying
     * seconds unchanged; this conversion is for player text only. */
    hundredths=seconds*1000U/capacity;
    if(seconds&&!hundredths)n=snprintf(out,HD_PROVISION_POINTS_TEXT,"<0.01");
    else n=snprintf(out,HD_PROVISION_POINTS_TEXT,"%u.%02u",hundredths/100U,hundredths%100U);
    if(n<0||(unsigned)n>=HD_PROVISION_POINTS_TEXT){out[0]=0;return 0;}
    return 1;
}
int hd_provision_status_text(const char *label,unsigned reserve,unsigned capacity,
                             unsigned empty,enum hd_provision_level level,
                             char out[HD_PROVISION_STATUS_LINE]) {
    int n;char points[HD_PROVISION_POINTS_TEXT];
    const char *description;
    if(!out)return 0;
    out[0]=0;
    if(!label||strlen(label)>16U||!hd_provision_points_text(reserve,capacity,points)||
       empty>HD_PROVISION_GRACE||(reserve&&empty)||
       level!=need_level(reserve,capacity,empty))return 0;
    if(level==HD_PROVISION_EMPTY){
        unsigned left=HD_PROVISION_GRACE-empty;
        n=snprintf(out,HD_PROVISION_STATUS_LINE,"%s: %s/10 (empty; %um %02us grace)",
                   label,points,left/60U,left%60U);
    }else{
        description=level==HD_PROVISION_CRITICAL?"critical":level==HD_PROVISION_LOW?"low":"normal";
        n=snprintf(out,HD_PROVISION_STATUS_LINE,"%s: %s/10 (%s)",label,points,description);
    }
    if(n<0||(unsigned)n>=HD_PROVISION_STATUS_LINE){out[0]=0;return 0;}
    return 1;
}
unsigned hd_provision_damage(const hd_provision_state *s,unsigned max_hp,unsigned online_seconds) {
    hd_provision_effect e;unsigned per,minutes;
    if(!max_hp||online_seconds>HD_PROVISION_TICK_MAX||!hd_provision_effects(s,&e)||!e.critical)return 0;
    minutes=online_seconds/60U;if(!minutes)return 0;
    per=max_hp/50U+(max_hp%50U!=0);
    return per>max_hp/minutes?max_hp:per*minutes;
}
unsigned hd_provision_tick_damage(const hd_provision_state *s,unsigned max_hp,unsigned online_seconds) {
    unsigned food_wait,water_wait,wait,critical_seconds;
    hd_provision_state critical;
    if(!current(s)||!max_hp||online_seconds>HD_PROVISION_TICK_MAX)return 0;
    food_wait=s->food+HD_PROVISION_GRACE-s->food_empty;
    water_wait=s->water+HD_PROVISION_GRACE-s->water_empty;
    wait=food_wait<water_wait?food_wait:water_wait;
    if(online_seconds<=wait)return 0;
    critical_seconds=online_seconds-wait;
    critical=*s;
    if(wait&&!hd_provision_advance(&critical,wait))return 0;
    return hd_provision_damage(&critical,max_hp,critical_seconds);
}
unsigned hd_provision_scale_regen(unsigned amount,unsigned percent) {
    if(percent==100U)return amount;
    if(percent==50U)return amount/2U+(amount%2U!=0);
    return 0;
}
static int hex(char c){return c>='0'&&c<='9'?c-'0':c>='a'&&c<='f'?c-'a'+10:-1;}
static uint64_t get(const char *s,unsigned n){uint64_t x=0;unsigned i;for(i=0;i<n;++i)x=x*16U+(unsigned)hex(s[i]);return x;}
int hd_provision_encode(const hd_provision_state *s,char out[65]){
    char tmp[65];int n;
    if(!out||!hd_provision_valid(s))return 0;
    n=snprintf(tmp,sizeof tmp,"%s%016" PRIx64 "%08x%08x%08x%08x%04x0000000000",s->scale==HD_PROVISION_SCALE_LEGACY?(s->gather_wait?"02":"01"):(s->gather_wait?"04":"03"),s->revision,s->food,s->water,s->food_empty,s->water_empty,s->gather_wait);
    if(n!=64)return 0;
    memcpy(out,tmp,sizeof tmp);return 1;
}
int hd_provision_decode(const char *wire,hd_provision_state *s) {
    hd_provision_state n;unsigned i;
    if(!wire||!s)return 0;
    for(i=0;i<64U;++i)if(!wire[i]||hex(wire[i])<0)return 0;
    if(wire[64]||wire[0]!='0'||(wire[1]<'1'||wire[1]>'4'))return 0;
    for(i=54;i<64U;++i)if(wire[i]!='0')return 0;
    memset(&n,0,sizeof n);n.gather_wait=(unsigned)get(wire+50,4);
    if(((wire[1]=='1'||wire[1]=='3')&&n.gather_wait)||((wire[1]=='2'||wire[1]=='4')&&!n.gather_wait))return 0;
    n.scale=wire[1]<='2'?HD_PROVISION_SCALE_LEGACY:HD_PROVISION_SCALE_CURRENT;
    n.revision=get(wire+2,16);n.food=(unsigned)get(wire+18,8);n.water=(unsigned)get(wire+26,8);
    n.food_empty=(unsigned)get(wire+34,8);n.water_empty=(unsigned)get(wire+42,8);
    if(!hd_provision_valid(&n))return 0;
    *s=n;return 1;
}
