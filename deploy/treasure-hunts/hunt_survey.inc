/* Original HollowDeep physical wilderness-survey rules. No external game
 * content or data. Map acquisition is independent of rare item selection. */
#include "hunt_checkpoint.h"
#include "treasure_gold_policy.h"
#include <stdio.h>
#include <string.h>
#include <inttypes.h>
#define HD_SURVEY_MAP_BP 500U
#define HD_SURVEY_TOKEN_SIZE 75U
#define HD_SURVEY_ITEM_NAME "wilderness survey map"
#define HD_SURVEY_TOKEN_PREFIX "HDSURVEY2:"
static int hd_survey_eligible_level(unsigned player,unsigned monster) {
    unsigned capped=player>15U?15U:player;
    return capped>=1U&&monster>=1U&&monster<=15U&&
           monster+3U>=capped&&monster<=capped+3U;
}
static int hd_survey_map_roll(unsigned player,unsigned monster,unsigned roll) {
    return hd_survey_eligible_level(player,monster)&&roll<HD_SURVEY_MAP_BP;
}
/* Legacy issues remain claimable in their original window. New map serials
 * never expire; a paid/abandoned map cannot be reused. */
static int hd_survey_issue_allowed(const hd_hunt *old,uint64_t utc_window) {
    if(!utc_window)return 0;
    if(!old)return 1;
    if(old->mode==HD_HUNT_SURVEY)return old->status!=HD_HUNT_ACTIVE&&old->window<UINT64_MAX;
    return old->window<utc_window;
}
static uint64_t hd_survey_next_serial(const hd_hunt *old,uint64_t utc_window) {
    if(!hd_survey_issue_allowed(old,utc_window))return 0;
    if(!old)return utc_window;
    return old->window<utc_window?utc_window:old->window+1U;
}
/* Item identity deliberately excludes undisclosed gold/reward roll. Physical
 * ownership is checked against the owner's active native ledger. */
static int hd_survey_token(const char *owner,const hd_hunt *h,char out[HD_SURVEY_TOKEN_SIZE]) {
    unsigned char hash[32];char data[160],hex[65];int n;size_t i,len;
    if(!owner||!h||h->mode!=HD_HUNT_SURVEY||!h->window||!out)return 0;
    for(len=0;len<32U&&owner[len];++len){} if(!len||len==32U)return 0;
    for(i=0;i<len;++i)if(!((owner[i]>='a'&&owner[i]<='z')||(owner[i]>='A'&&owner[i]<='Z')))return 0;
    n=snprintf(data,sizeof data,"HDSURVEY2|%s|%016" PRIx64 "|%04x|%02x|%s",owner,h->window,h->site,h->tier,h->catalog);
    if(n<0||(size_t)n>=sizeof data)return 0;
    hdgp_sha256((const unsigned char*)data,(size_t)n,hash);hdgp_hex(hash,32U,hex);
    n=snprintf(out,HD_SURVEY_TOKEN_SIZE,"%s%s",HD_SURVEY_TOKEN_PREFIX,hex);
    return n==74;
}
/* Schematic of the original Oceancrest trail and ruined fort route. */
static int hd_survey_chart(unsigned room,char out[64]) {
    unsigned i,n,x;size_t pos=0;
    if(!out)return 0;
    if(room>=8920U&&room<=8929U){n=10U;x=room-8920U;}
    else if(room>=8966U&&room<=8970U){n=5U;x=room-8966U;}
    else return 0;
    for(i=0;i<n;++i) {
        if(i)out[pos++]='-';
        out[pos++]='[';out[pos++]=i==x?'X':'o';out[pos++]=']';
    }
    out[pos]=0;return 1;
}

/* Direction is relative to the reviewed linear routes, not invented
 * geographic coordinates. A different route has no local bearing. */
enum hd_survey_bearing {HD_SURVEY_UNKNOWN,HD_SURVEY_HERE,HD_SURVEY_EAST,HD_SURVEY_WEST};
static enum hd_survey_bearing hd_survey_bearing_for(unsigned from,unsigned to,unsigned *steps) {
    unsigned a,b;
    if(!steps)return HD_SURVEY_UNKNOWN;
    *steps=0;
    a=from>=8920U&&from<=8929U?1U:from>=8966U&&from<=8970U?2U:0U;
    b=to>=8920U&&to<=8929U?1U:to>=8966U&&to<=8970U?2U:0U;
    if(!a||a!=b)return HD_SURVEY_UNKNOWN;
    if(from==to)return HD_SURVEY_HERE;
    *steps=from<to?to-from:from-to;
    return from<to?HD_SURVEY_EAST:HD_SURVEY_WEST;
}
