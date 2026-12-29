#include "region_player_receipt.h"
#include <limits.h>
#include <string.h>
#include <stdint.h>
#include <unistd.h>
#define PREFIX 16u
#define TAIL 4u
static int nz(const unsigned char *p,size_t n){size_t i;unsigned x=0;for(i=0;i<n;i++)x|=p[i];return x!=0;}
static int member_equal(const hd_death_recipient *a,const hd_death_recipient *b){
    return a->xp==b->xp&&a->gold==b->gold&&!memcmp(a->actor,b->actor,16)&&!memcmp(a->before,b->before,32)&&!memcmp(a->after,b->after,32);
}
static int entry_valid(const hd_player_regional_entry *e){
    return e->rule&&e->template_id&&e->room_id&&e->generation&&e->due>=90&&nz(e->plan_id,32)&&nz(e->reward.actor,16)&&
        nz(e->reward.before,32)&&nz(e->reward.after,32)&&e->reward.xp<=INT32_MAX&&e->reward.gold<=INT32_MAX&&
        (!(e->reward.xp||e->reward.gold)||memcmp(e->reward.before,e->reward.after,32));
}
int hd_player_regional_valid(const hd_player_regional_book *b){
    size_t i;if(!b||b->count>HD_PLAYER_REGIONAL_MAX)return 0;
    for(i=0;i<b->count;i++)if(!entry_valid(&b->entries[i])||
       (i&&(b->entries[i-1].rule>=b->entries[i].rule||memcmp(b->entries[0].reward.actor,b->entries[i].reward.actor,16))))return 0;
    return 1;
}
static int member(const hd_death_plan *p,const hd_death_recipient *r){
    size_t i;if(!r||!hd_death_plan_valid(p))return 0;
    for(i=0;i<p->count;i++)if(member_equal(&p->recipients[i],r))return 1;
    return 0;
}
static int entry_matches(const hd_player_regional_entry *e,const hd_death_plan *p,const hd_death_recipient *r){
    return e->rule==p->rule_id&&e->template_id==p->template_id&&e->room_id==p->room_id&&e->generation==p->generation&&
        e->due==p->due&&!memcmp(e->plan_id,p->plan_id,32)&&member_equal(&e->reward,r);
}
int hd_player_regional_lookup(const hd_player_regional_book *b,const hd_death_plan *p,const hd_death_recipient *r){
    size_t i;if(!hd_player_regional_valid(b)||!member(p,r)||(b->count&&memcmp(b->entries[0].reward.actor,r->actor,16)))return -1;
    for(i=0;i<b->count;i++)if(b->entries[i].rule==p->rule_id)
        return entry_matches(&b->entries[i],p,r)?1:-1;
    return 0;
}
static int same_plan(const hd_death_plan *a,const hd_death_plan *b){
    size_t i;if(a->rule_id!=b->rule_id||a->template_id!=b->template_id||a->room_id!=b->room_id||a->generation!=b->generation||
       a->due!=b->due||a->count!=b->count||memcmp(a->plan_id,b->plan_id,32)||memcmp(a->corpse,b->corpse,32))return 0;
    for(i=0;i<a->count;i++)if(!member_equal(&a->recipients[i],&b->recipients[i]))return 0;
    return 1;
}
int hd_player_regional_stage(int dir,hd_player_regional_book *b,const hd_death_plan *p,const hd_death_recipient *r){
    hd_clock_entry c;hd_death_plan canonical,old;hd_player_regional_entry next,*e;size_t i;
    if(!hd_player_regional_valid(b)||!member(p,r))return HD_PLAYER_REGIONAL_INVALID;
    if(b->count&&memcmp(b->entries[0].reward.actor,r->actor,16))return HD_PLAYER_REGIONAL_CONFLICT;
    if(hd_clock_read(dir,p->rule_id,&c)!=HD_CLOCK_OK||c.state!=HD_CLOCK_DEATH_PENDING||
       c.generation!=p->generation||c.due!=p->due||hd_death_plan_read(dir,p->rule_id,p->generation,&canonical)!=HD_DEATH_OK)
        return HD_PLAYER_REGIONAL_BLOCKED;
    if(!same_plan(p,&canonical))return HD_PLAYER_REGIONAL_CONFLICT;
    if(fsync(dir))return HD_PLAYER_REGIONAL_BLOCKED;
    for(i=0;i<b->count&&b->entries[i].rule<p->rule_id;i++){}
    memset(&next,0,sizeof next);next.rule=p->rule_id;next.template_id=p->template_id;next.room_id=p->room_id;
    next.generation=p->generation;next.due=p->due;memcpy(next.plan_id,p->plan_id,32);next.reward=*r;
    if(i<b->count&&b->entries[i].rule==p->rule_id){
        e=&b->entries[i];
        if(entry_matches(e,p,r))return HD_PLAYER_REGIONAL_EXISTS;
        if(e->generation>=p->generation)return HD_PLAYER_REGIONAL_CONFLICT;
        /* A later PENDING generation is only reachable through the verified
         * prior guarded claim; verify predecessor manifest membership too.
         * No silent eviction, recycling player identities or earlier replay. */
        if(hd_death_plan_read(dir,e->rule,e->generation,&old)!=HD_DEATH_OK)return HD_PLAYER_REGIONAL_BLOCKED;
        if(!member(&old,&e->reward)||!entry_matches(e,&old,&e->reward))return HD_PLAYER_REGIONAL_CONFLICT;
        *e=next;return HD_PLAYER_REGIONAL_OK;
    }
    if(b->count==HD_PLAYER_REGIONAL_MAX)return HD_PLAYER_REGIONAL_FULL;
    memmove(&b->entries[i+1],&b->entries[i],(b->count-i)*sizeof b->entries[0]);b->entries[i]=next;b->count++;
    return HD_PLAYER_REGIONAL_OK;
}
static void p32(unsigned char *p,uint32_t v){unsigned i;for(i=0;i<4;i++)p[i]=(unsigned char)(v>>(8*i));}
static void p64(unsigned char *p,uint64_t v){unsigned i;for(i=0;i<8;i++)p[i]=(unsigned char)(v>>(8*i));}
static uint32_t g32(const unsigned char *p){unsigned i;uint32_t v=0;for(i=0;i<4;i++)v|=(uint32_t)p[i]<<(8*i);return v;}
static uint64_t g64(const unsigned char *p){unsigned i;uint64_t v=0;for(i=0;i<8;i++)v|=(uint64_t)p[i]<<(8*i);return v;}
static uint32_t crc(const unsigned char *p,size_t n){uint32_t c=~0u;size_t i;unsigned j;for(i=0;i<n;i++){c^=p[i];for(j=0;j<8;j++)c=(c>>1)^(0xedb88320u&(0u-(c&1u)));}return ~c;}
static void putrow(unsigned char *d,const hd_player_regional_entry *e){
    p32(d,e->rule);p32(d+4,e->template_id);p32(d+8,e->room_id);p64(d+12,e->generation);p64(d+20,e->due);
    memcpy(d+28,e->plan_id,32);memcpy(d+60,e->reward.actor,16);memcpy(d+76,e->reward.before,32);memcpy(d+108,e->reward.after,32);
    p64(d+140,e->reward.xp);p64(d+148,e->reward.gold);
}
static void getrow(const unsigned char *d,hd_player_regional_entry *e){
    e->rule=g32(d);e->template_id=g32(d+4);e->room_id=g32(d+8);e->generation=g64(d+12);e->due=g64(d+20);
    memcpy(e->plan_id,d+28,32);memcpy(e->reward.actor,d+60,16);memcpy(e->reward.before,d+76,32);memcpy(e->reward.after,d+108,32);
    e->reward.xp=g64(d+140);e->reward.gold=g64(d+148);
}
int hd_player_regional_encode(const unsigned char *legacy,size_t n,const hd_player_regional_book *b,unsigned char *out,size_t cap,size_t *used){
    size_t total,i,over;unsigned char *rows;
    if((n&&!legacy)||!out||!used||!hd_player_regional_valid(b)||n>UINT32_MAX)return -1;
    /* Nested envelope rejected. Prior legacy format is entirely opaque except
     * for the new envelope marker; native legacy decoder remains authority. */
    if(n>=5&&!memcmp(legacy,"HDRP1",5))return -1;
    if(!b->count){if(n>cap)return -1;if(n)memmove(out,legacy,n);*used=n;return 0;}
    over=PREFIX+b->count*HD_PLAYER_REGIONAL_ROW+TAIL;
    if(n>SIZE_MAX-over||n+over>cap)return -1;
    total=n+over;
    /* memmove first supports overlapping tail source/destination safely. */
    if(n)memmove(out+PREFIX,legacy,n);
    memset(out,0,PREFIX);memcpy(out,"HDRP1",5);p32(out+8,(uint32_t)n);p32(out+12,(uint32_t)b->count);
    rows=out+PREFIX+n;
    for(i=0;i<b->count;i++)putrow(rows+i*HD_PLAYER_REGIONAL_ROW,&b->entries[i]);
    p32(out+total-TAIL,crc(out,total-TAIL));*used=total;return 0;
}
int hd_player_regional_decode(const unsigned char *raw,size_t n,const unsigned char **legacy,size_t *legacy_n,hd_player_regional_book *b){
    hd_player_regional_book t;size_t old,count,i,over;
    if((n&&!raw)||!legacy||!legacy_n||!b)return -1;
    memset(&t,0,sizeof t);
    if(n<5||memcmp(raw,"HDRP1",5)){*legacy=raw;*legacy_n=n;*b=t;return 0;}
    if(n<PREFIX+TAIL||raw[5]||raw[6]||raw[7])return -1;
    old=g32(raw+8);count=g32(raw+12);
    if(!count||count>HD_PLAYER_REGIONAL_MAX)return -1;
    over=PREFIX+count*HD_PLAYER_REGIONAL_ROW+TAIL;
    if(old>SIZE_MAX-over||n!=old+over||g32(raw+n-TAIL)!=crc(raw,n-TAIL))return -1;
    if(old>=5&&!memcmp(raw+PREFIX,"HDRP1",5))return -1;
    t.count=count;for(i=0;i<count;i++)getrow(raw+PREFIX+old+i*HD_PLAYER_REGIONAL_ROW,&t.entries[i]);
    if(!hd_player_regional_valid(&t))return -1;
    *legacy=raw+PREFIX;*legacy_n=old;*b=t;return 0;
}
