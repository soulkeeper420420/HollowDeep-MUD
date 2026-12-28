#include "provision_ledger.h"
#include <string.h>
static int same_provision(const hd_provision_state *a,const hd_provision_state *b) {
    return a->revision==b->revision&&a->food==b->food&&a->water==b->water&&
        a->food_empty==b->food_empty&&a->water_empty==b->water_empty&&a->gather_wait==b->gather_wait&&a->scale==b->scale;
}
static int provision_transition(const hd_provision_state *old,const hd_provision_state *next) {
    hd_provision_state trial;unsigned i;
    /* Only reviewed fixed restorative amounts may be used in a native
     * provisioning transaction. Future consumables require a review. */
    if(!hd_provision_valid(next))return 0;
    if(!old){hd_provision_init(&trial);return same_provision(&trial,next);}
    if(!hd_provision_valid(old)||old->revision==UINT64_MAX||next->revision!=old->revision+1U)return 0;
    /* A legacy receipt can only move through its exact proportional,
     * revisioned migration. Never combine migration with food, time or gold. */
    if(old->scale==HD_PROVISION_SCALE_LEGACY){
        trial=*old;return hd_provision_migrate(&trial)&&same_provision(&trial,next);
    }
    if(next->scale!=HD_PROVISION_SCALE_CURRENT)return 0;
    trial=*old;if(hd_provision_pack(&trial)&&same_provision(&trial,next))return 1;
    trial=*old;if(hd_provision_gather(&trial)&&same_provision(&trial,next))return 1;
    for(i=1;i<=HD_PROVISION_TICK_MAX;++i){
        trial=*old;if(hd_provision_advance(&trial,i)&&same_provision(&trial,next))return 1;
    }
    for(i=1;i<=HD_PROVISION_POINTS_MAX;++i){
        unsigned food=i*HD_PROVISION_FOOD_POINT,water=i*HD_PROVISION_WATER_POINT;
        trial=*old;
        if(hd_provision_amount_allowed(HD_PROVISION_FOOD,food)&&
           hd_provision_consume(&trial,HD_PROVISION_FOOD,food)&&same_provision(&trial,next))return 1;
        trial=*old;
        if(hd_provision_amount_allowed(HD_PROVISION_WATER,water)&&
           hd_provision_consume(&trial,HD_PROVISION_WATER,water)&&same_provision(&trial,next))return 1;
    }
    /* Preserve proportional empty-only emergency station relief (7m30s). Not
     * an item dose and cannot be used to top up nonempty reserves. */
    trial=*old;
    if(!old->food&&hd_provision_consume(&trial,HD_PROVISION_FOOD,HD_PROVISION_EMERGENCY_SECONDS)&&same_provision(&trial,next))return 1;
    trial=*old;
    if(!old->water&&hd_provision_consume(&trial,HD_PROVISION_WATER,HD_PROVISION_EMERGENCY_SECONDS)&&same_provision(&trial,next))return 1;
    return 0;
}
int hd_provision_ledger_get(const hdtr4_book *book,char out[65]){
    size_t i;hd_provision_state s;
    if(!out||!hdtr4_valid(book))return -1;
    for(i=0;i<book->count;++i)if(!strcmp(book->entries[i].claim,HD_PROVISION_RECEIPT)){
        if(!hd_provision_decode(book->entries[i].digest,&s))return -1;
        memcpy(out,book->entries[i].digest,65);return 1;
    }
    out[0]=0;return 0;
}
int hd_provision_ledger_cas(hdtr4_book *book,const char *expected,const char *next){
    char actual[65];size_t i;int found;hd_provision_state before,after;
    if(!book||!expected||!hd_provision_decode(next,&after)||(found=hd_provision_ledger_get(book,actual))<0)return -1;
    if(found==1&&!strcmp(actual,next))return 1;
    if(strcmp(actual,expected)||(found==1&&!hd_provision_decode(actual,&before))||
       !provision_transition(found==1?&before:NULL,&after))return -1;
    if(!found)return hdtr4_add(book,HD_PROVISION_RECEIPT,next);
    for(i=0;i<book->count;++i)if(!strcmp(book->entries[i].claim,HD_PROVISION_RECEIPT)){
        memcpy(book->entries[i].digest,next,65);return 0;
    }
    return -1;
}
