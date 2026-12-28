#include "profession_capacity.h"
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
void hd_profession_capacity_init(hd_profession_capacity *audit,uint64_t expected)
{
    if(!audit)return;
    memset(audit,0,sizeof *audit);audit->expected=expected;audit->initialized=1;
}
void hd_profession_capacity_observe(hd_profession_capacity *audit,const hdtr4_book *book)
{
    hd_provision_state reserve;
    hd_profession_state progress;
    char provision[65],profession[65];
    int p,s;
    size_t free_slots,needed;
    if(!audit||!audit->initialized)return;
    if(audit->observed>=audit->expected){audit->overrun=1;return;}
    ++audit->observed;
    if(!book||(p=hd_provision_ledger_get(book,provision))<0||
        (s=hd_profession_get(book,profession))<0||
        (p&&!hd_provision_decode(provision,&reserve))||
        (s&&(!p||!hd_profession_decode(profession,&progress)||
             reserve.scale!=HD_PROVISION_SCALE_CURRENT||
             progress.provision_revision>reserve.revision))){
        ++audit->invalid;return;
    }
    ++audit->valid;
    if(!p)++audit->no_provision;
    if(p&&reserve.scale==HD_PROVISION_SCALE_LEGACY)++audit->legacy_provision;
    if(s)++audit->enrolled;else ++audit->unenrolled;
    free_slots=HDTR4_TREASURE_MAX-book->count;
    /* A save without provisions needs two slots rather than one.
       Initialization/migration remains native policy. */
    needed=(size_t)(!p)+(size_t)(!s);
    if(!free_slots){
        if(s)++audit->full_enrolled;else ++audit->full_unenrolled;
    }
    if(free_slots==1U)++audit->one_free;
    if(needed&&free_slots==needed)++audit->exact_fit;
    if(free_slots<needed)++audit->blocked_slots;
    if(p&&(reserve.revision==UINT64_MAX||
          (reserve.scale==HD_PROVISION_SCALE_LEGACY&&reserve.revision==UINT64_MAX-1U)))
        ++audit->blocked_revision;
}
int hd_profession_capacity_pass(const hd_profession_capacity *audit)
{
    /* No enumerated saves is not proof the correct store was examined.
       A genuinely empty store needs separate review. */
    return audit&&audit->initialized&&audit->expected&&
        !audit->overrun&&audit->observed==audit->expected&&
        audit->valid==audit->expected&&!audit->invalid&&
        !audit->blocked_slots&&!audit->blocked_revision;
}
int hd_profession_capacity_report(const hd_profession_capacity *audit,char *out,size_t capacity)
{
    char scratch[HD_PROFESSION_CAPACITY_REPORT_MAX];
    int n;
    if(!audit||!audit->initialized||!out)return 0;
    n=snprintf(scratch,sizeof scratch,
      "{\"expected\":%" PRIu64 ",\"observed\":%" PRIu64 ",\"valid\":%" PRIu64 ",\"invalid\":%" PRIu64
      ",\"no_provision\":%" PRIu64 ",\"legacy_provision\":%" PRIu64 ",\"enrolled\":%" PRIu64 ",\"unenrolled\":%" PRIu64
      ",\"full_enrolled\":%" PRIu64 ",\"full_unenrolled\":%" PRIu64 ",\"one_free\":%" PRIu64 ",\"exact_fit\":%" PRIu64
      ",\"blocked_slots\":%" PRIu64 ",\"blocked_revision\":%" PRIu64 ",\"extra_input\":%s,\"capacity_pass\":%s}\n",
      audit->expected,audit->observed,audit->valid,audit->invalid,
      audit->no_provision,audit->legacy_provision,audit->enrolled,audit->unenrolled,
      audit->full_enrolled,audit->full_unenrolled,audit->one_free,audit->exact_fit,
      audit->blocked_slots,audit->blocked_revision,audit->overrun?"true":"false",
      hd_profession_capacity_pass(audit)?"true":"false");
    if(n<0||(size_t)n>=sizeof scratch||(size_t)n>=capacity)return 0;
    memcpy(out,scratch,(size_t)n+1U);return 1;
}
