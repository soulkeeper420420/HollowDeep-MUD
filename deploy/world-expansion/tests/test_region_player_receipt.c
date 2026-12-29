#define _POSIX_C_SOURCE 200809L
#include "region_player_receipt.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#define CAP (HD_PLAYER_REGIONAL_OVERHEAD+128u)
static hd_player_regional_book book,decoded,full;
static unsigned char raw[CAP],copy[CAP];
static hd_death_plan plan(uint32_t rule,uint64_t gen,uint64_t due){
    hd_death_plan p;memset(&p,0,sizeof p);p.rule_id=rule;p.template_id=501;p.room_id=901;p.generation=gen;p.due=due;
    p.plan_id[0]=8;p.plan_id[1]=(unsigned char)rule;p.plan_id[2]=(unsigned char)gen;p.corpse[0]=7;p.count=1;
    p.recipients[0].actor[0]=1;p.recipients[0].before[0]=11;p.recipients[0].after[0]=12;p.recipients[0].xp=100;
    return p;
}
/* Test authority only: the real native store must prove the book was included
 * in its atomically committed save and the corpus is authoritatively durable. */
static int player(void *x,const hd_death_plan *p,const hd_death_recipient *r){return hd_player_regional_lookup(x,p,r);}
static int exact(void *x,const hd_death_plan *p){(void)x;(void)p;return HD_DEATH_PROOF_EXACT;}
static void prepare(int dir,uint32_t rule,uint64_t now,uint64_t generation,const hd_death_authority *a,hd_death_plan *p){
    hd_clock_entry e;
    assert(hd_death_guarded_claim(dir,rule,now,a,&e)==HD_DEATH_OK&&e.generation==generation);
    assert(hd_clock_death_prepare(dir,rule,generation,now,180)==HD_CLOCK_OK);
    *p=plan(rule,generation,now+180);
    assert(hd_death_plan_prepare(dir,p)==HD_DEATH_OK);
}
static uint32_t crc32(const unsigned char *p,size_t n){uint32_t c=~0u;size_t i;unsigned j;for(i=0;i<n;i++){c^=p[i];for(j=0;j<8;j++)c=(c>>1)^(0xedb88320u&(0u-(c&1u)));}return ~c;}
static void refresh(unsigned char *p,size_t n){uint32_t c=crc32(p,n-4);unsigned i;for(i=0;i<4;i++)p[n-4+i]=(unsigned char)(c>>(i*8));}
int main(int argc,char **argv){
    int d;size_t n,len,i;const unsigned char *legacy_out;
    const unsigned char legacy[]={ 'H','D','T','R','4',0,1,2,3,0xff,0x55}; /* opaque sample; NOT a valid native trailer */
    hd_death_plan p,q;const uint32_t ids[]={1,2,3};hd_death_authority a={&book,player,exact,exact};
    assert(argc==2);d=open(argv[1],O_DIRECTORY|O_RDONLY|O_NOFOLLOW);assert(d>=0);
    assert(hd_clock_commission(d,ids,3,100)==HD_CLOCK_OK);
    assert(hd_player_regional_encode(legacy,sizeof legacy,&book,raw,sizeof raw,&n)==0&&n==sizeof legacy&&!memcmp(raw,legacy,n));
    assert(hd_player_regional_decode(raw,n,&legacy_out,&len,&decoded)==0&&!decoded.count&&len==n&&!memcmp(legacy_out,legacy,n));
    prepare(d,1,100,1,&a,&p);
    q=p;q.recipients[0].xp++;
    assert(hd_player_regional_stage(d,&book,&q,&q.recipients[0])==HD_PLAYER_REGIONAL_CONFLICT&&!book.count);
    assert(hd_player_regional_stage(d,&book,&p,&p.recipients[0])==HD_PLAYER_REGIONAL_OK&&book.count==1);
    assert(hd_player_regional_stage(d,&book,&p,&p.recipients[0])==HD_PLAYER_REGIONAL_EXISTS&&book.count==1);
    assert(hd_player_regional_lookup(&book,&p,&p.recipients[0])==1);
    assert(hd_player_regional_encode(legacy,sizeof legacy,&book,raw,sizeof raw,&n)==0&&n>sizeof legacy);
    assert(hd_player_regional_decode(raw,n,&legacy_out,&len,&decoded)==0&&len==sizeof legacy&&!memcmp(legacy,legacy_out,len));
    assert(hd_player_regional_lookup(&decoded,&p,&p.recipients[0])==1);
    copy[0]=0x5a;len=77;assert(hd_player_regional_encode(legacy,sizeof legacy,&book,copy,1,&len)==-1&&copy[0]==0x5a&&len==77);
    memcpy(copy,raw,n);copy[n-1]^=1;decoded.count=99;len=88;
    assert(hd_player_regional_decode(copy,n,&legacy_out,&len,&decoded)==-1&&decoded.count==99&&len==88);
    assert(hd_player_regional_decode(raw,n-1,&legacy_out,&len,&decoded)==-1);
    memcpy(copy,raw,n);copy[n]=0;assert(hd_player_regional_decode(copy,n+1,&legacy_out,&len,&decoded)==-1);
    memcpy(copy,raw,n);copy[6]=1;refresh(copy,n);assert(hd_player_regional_decode(copy,n,&legacy_out,&len,&decoded)==-1);
    /* Advance prior generation only via guarded claim, then replace exact old
       per-rule receipt. The old receipt must stay available until that point. */
    assert(hd_death_plan_confirm(d,1,1,&a)==HD_DEATH_OK);
    assert(hd_player_regional_stage(d,&book,&p,&p.recipients[0])==HD_PLAYER_REGIONAL_BLOCKED);
    prepare(d,1,280,2,&a,&q);
    assert(hd_player_regional_stage(d,&book,&q,&q.recipients[0])==HD_PLAYER_REGIONAL_OK&&book.count==1);
    assert(hd_player_regional_lookup(&book,&q,&q.recipients[0])==1&&hd_player_regional_lookup(&book,&p,&p.recipients[0])==-1);
    assert(hd_player_regional_stage(d,&book,&p,&p.recipients[0])==HD_PLAYER_REGIONAL_BLOCKED);
    prepare(d,2,100,1,&a,&p);
    assert(hd_player_regional_stage(d,&book,&p,&p.recipients[0])==HD_PLAYER_REGIONAL_OK&&book.count==2);
    assert(hd_player_regional_valid(&book));
    assert(hd_player_regional_encode(legacy,sizeof legacy,&book,raw,sizeof raw,&n)==0);
    /* Semantic duplicate with valid CRC is rejected. Actor substitution too. */
    memcpy(copy,raw,n);memcpy(copy+16+sizeof legacy+HD_PLAYER_REGIONAL_ROW,copy+16+sizeof legacy,4);refresh(copy,n);
    assert(hd_player_regional_decode(copy,n,&legacy_out,&len,&decoded)==-1);
    memcpy(copy,raw,n);copy[16+sizeof legacy+HD_PLAYER_REGIONAL_ROW+60]=2;refresh(copy,n);
    assert(hd_player_regional_decode(copy,n,&legacy_out,&len,&decoded)==-1);
    /* Bounded per-rule capacity, full envelope roundtrip. No automatic eviction. */
    full.count=HD_PLAYER_REGIONAL_MAX;
    for(i=0;i<full.count;i++){full.entries[i]=book.entries[0];full.entries[i].rule=(uint32_t)(1000+i);}
    assert(hd_player_regional_valid(&full));
    assert(hd_player_regional_encode(legacy,sizeof legacy,&full,raw,sizeof raw,&n)==0);
    assert(hd_player_regional_decode(raw,n,&legacy_out,&len,&decoded)==0&&decoded.count==HD_PLAYER_REGIONAL_MAX&&len==sizeof legacy&&!memcmp(legacy,legacy_out,len));
    prepare(d,3,100,1,&a,&p);
    assert(hd_player_regional_stage(d,&full,&p,&p.recipients[0])==HD_PLAYER_REGIONAL_FULL&&full.count==HD_PLAYER_REGIONAL_MAX);
    assert(hd_player_regional_encode(raw,n,&book,copy,sizeof copy,&len)==-1); /* refuse nested envelope */
    /* In-place legacy tail is supported (no extra buffer needed for native adapter). */
    memcpy(copy,legacy,sizeof legacy);assert(hd_player_regional_encode(copy,sizeof legacy,&book,copy,sizeof copy,&n)==0);
    assert(hd_player_regional_decode(copy,n,&legacy_out,&len,&decoded)==0&&len==sizeof legacy&&!memcmp(legacy,legacy_out,len));
    close(d);puts("REGIONAL_PLAYER_RECEIPT_CODEC_SYNTHETIC_PASS legacy opaque, exact generations, capacity, corruption and no silent eviction");return 0;
}
