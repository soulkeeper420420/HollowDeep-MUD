#include "hunt_checkpoint.h"
#include <string.h>
#include <stdio.h>
#include <inttypes.h>
/* Matching the published conservative five-tier economy; the level bands
 * are chosen for the actual level 1–15 Oceancrest content. */
static const unsigned hd_hunt_gold_min[5]={25,75,175,350,650};
static const unsigned hd_hunt_gold_max[5]={75,175,350,650,1000};
static int hd_hunt_hex(char c) {
    return c>='0'&&c<='9'?c-'0':c>='a'&&c<='f'?c-'a'+10:-1;
}
static int hd_hunt_valid(const hd_hunt *h) {
    unsigned i;
    if(!h||!h->window||!h->site||h->site>32767U||h->tier>=5U||
       h->progress>h->tier+1U||h->gold<hd_hunt_gold_min[h->tier]||
       h->gold>hd_hunt_gold_max[h->tier]||h->item>9999U||
       (h->mode!=HD_HUNT_LEGACY&&h->mode!=HD_HUNT_SURVEY)||
       (h->status!=HD_HUNT_ACTIVE&&h->status!=HD_HUNT_PAID&&
          !(h->mode==HD_HUNT_SURVEY&&h->status==HD_HUNT_ABANDONED))||
       (h->status==HD_HUNT_PAID&&h->progress!=h->tier+1U))return 0;
    for(i=0;i<HD_HUNT_CATALOG_HEX;++i)if(hd_hunt_hex(h->catalog[i])<0)return 0;
    return h->catalog[HD_HUNT_CATALOG_HEX]=='\0';
}
int hd_hunt_encode(const hd_hunt *h,char out[65]) {
    char s[65];int n;
    if(!out||!hd_hunt_valid(h))return -1;
    n=snprintf(s,sizeof s,"%02x%016" PRIx64 "%04x%02x%02x%04x%04x%02x%s",
        h->mode==HD_HUNT_SURVEY?2U:1U,h->window,h->site,h->tier,h->progress,h->gold,h->item,h->status,h->catalog);
    if(n!=64)return -1;
    memcpy(out,s,sizeof s);return 0;
}
static uint64_t hd_hunt_gethex(const char *s,unsigned n) {
    unsigned i;uint64_t v=0;
    for(i=0;i<n;++i)v=v*16U+(unsigned)hd_hunt_hex(s[i]);
    return v;
}
int hd_hunt_decode(const char *s,hd_hunt *out) {
    hd_hunt h;unsigned i;
    if(!s||!out)return -1;
    for(i=0;i<64U;++i)if(!s[i]||hd_hunt_hex(s[i])<0)return -1;
    if(s[64]||s[0]!='0'||(s[1]!='1'&&s[1]!='2'))return -1;
    memset(&h,0,sizeof h);
    h.mode=s[1]=='2'?HD_HUNT_SURVEY:HD_HUNT_LEGACY;
    h.window=hd_hunt_gethex(s+2,16);
    h.site=(unsigned)hd_hunt_gethex(s+18,4);
    h.tier=(unsigned)hd_hunt_gethex(s+22,2);
    h.progress=(unsigned)hd_hunt_gethex(s+24,2);
    h.gold=(unsigned)hd_hunt_gethex(s+26,4);
    h.item=(unsigned)hd_hunt_gethex(s+30,4);
    h.status=(unsigned)hd_hunt_gethex(s+34,2);
    memcpy(h.catalog,s+36,HD_HUNT_CATALOG_HEX);
    if(!hd_hunt_valid(&h))return -1;
    *out=h;return 0;
}
int hd_hunt_transition(const hd_hunt *old,const hd_hunt *next) {
    if(!hd_hunt_valid(next)||(old&&!hd_hunt_valid(old)))return 0;
    if(!old)return next->status==HD_HUNT_ACTIVE&&!next->progress;
    if(next->window>old->window) {
        if(old->mode==HD_HUNT_SURVEY&&
           (next->mode!=HD_HUNT_SURVEY||old->status==HD_HUNT_ACTIVE))return 0;
        return next->status==HD_HUNT_ACTIVE&&!next->progress;
    }
    if(next->mode!=old->mode||next->window!=old->window||old->status!=HD_HUNT_ACTIVE||
       old->site!=next->site||old->tier!=next->tier||old->gold!=next->gold||
       old->item!=next->item||strcmp(old->catalog,next->catalog))return 0;
    if(next->status==HD_HUNT_ACTIVE)
        return old->progress<old->tier+1U&&next->progress==old->progress+1U;
    if(next->mode==HD_HUNT_SURVEY&&next->status==HD_HUNT_ABANDONED)
        return next->progress==old->progress;
    return next->status==HD_HUNT_PAID&&old->progress==old->tier+1U&&next->progress==old->progress;
}
int hd_hunt_get(const hdtr4_book *book,char out[65]) {
    size_t i;hd_hunt h;
    if(!out||!hdtr4_valid(book))return -1;
    for(i=0;i<book->count;++i)if(!strcmp(book->entries[i].claim,HD_HUNT_CLAIM_ID)) {
        if(hd_hunt_decode(book->entries[i].digest,&h))return -1;
        memcpy(out,book->entries[i].digest,65);return 1;
    }
    out[0]=0;return 0;
}
int hd_hunt_cas(hdtr4_book *book,const char *expected,const char *next) {
    char actual[65];hd_hunt before,after;size_t i;int rc;
    if(!book||!expected||hd_hunt_decode(next,&after)||(rc=hd_hunt_get(book,actual))<0)return -1;
    if(rc==1&&!strcmp(actual,next))return 1;
    if(strcmp(actual,expected))return -1;
    if(rc==1&&hd_hunt_decode(actual,&before))return -1;
    if(!hd_hunt_transition(rc==1?&before:NULL,&after))return -1;
    if(rc==0)return hdtr4_add(book,HD_HUNT_CLAIM_ID,next);
    for(i=0;i<book->count;++i)if(!strcmp(book->entries[i].claim,HD_HUNT_CLAIM_ID)) {
        memcpy(book->entries[i].digest,next,65);return 0;
    }
    return -1;
}
unsigned hd_hunt_tier_for_level(unsigned level) {
    if(level<1)return 0;
    return level>=13?4U:(level-1U)/3U;
}
