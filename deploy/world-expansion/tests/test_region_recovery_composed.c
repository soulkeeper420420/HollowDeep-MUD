#define _POSIX_C_SOURCE 200809L
/* Disposable composed-codec test. Not a native save, corpse, or reward adapter.
 * Each actor file is one atomic XP/gold/item + actual regional and treasure
 * receipt snapshot. Process exit models interrupted publication, not power loss. */
#include "region_player_receipt.h"
#include "region_loot.h"
#include "../../treasure-transactions/hdtr4_core.inc"
#include <assert.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

#define CAP (HD_PLAYER_REGIONAL_OVERHEAD+HDTR4_OVERHEAD+128u)
#define CLAIM "00000000000000000000000000000001"
#define DIGEST "0000000000000000000000000000000000000000000000000000000000000002"
typedef struct {uint32_t xp,gold,item;} stats;
typedef struct {int d;uint32_t rule,item;} host;
static unsigned char raw[CAP], legacy[CAP];
static hd_player_regional_book book;
static hdtr4_book treasure;
static const stats initial={1000,500,0};
static void file(char name[48],const host *h,unsigned actor){
    int n=snprintf(name,48,"fixture-%u-%u",h->rule,actor);assert(n>0&&n<48);
}
static void save(const host *h,unsigned actor,const stats *s,const hd_player_regional_book *b){
    char name[48],tmp[56];size_t ln,n;int fd;
    file(name,h,actor);assert(snprintf(tmp,sizeof tmp,".%s.tmp",name)>0);
    memset(&treasure,0,sizeof treasure);
    assert(!hdtr4_add(&treasure,CLAIM,DIGEST));
    assert(!hdtr4_encode(NULL,0,&treasure,legacy,sizeof legacy,&ln));
    memcpy(raw,s,sizeof *s);
    assert(!hd_player_regional_encode(legacy,ln,b,raw+sizeof *s,sizeof raw-sizeof *s,&n));
    fd=openat(h->d,tmp,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);assert(fd>=0);
    assert(write(fd,raw,n+sizeof *s)==(ssize_t)(n+sizeof *s));assert(!fsync(fd));assert(!close(fd));
    assert(!renameat(h->d,tmp,h->d,name));assert(!fsync(h->d));
}
static int load(const host *h,unsigned actor,stats *s,hd_player_regional_book *b){
    char name[48];const unsigned char *inner,*old;size_t ln,on;ssize_t n;int fd;unsigned char extra;
    file(name,h,actor);fd=openat(h->d,name,O_RDONLY|O_NOFOLLOW);if(fd<0)return 0;
    n=read(fd,raw,sizeof raw);if(n<(ssize_t)sizeof *s||read(fd,&extra,1)!=0){close(fd);return 0;}close(fd);
    if(hd_player_regional_decode(raw+sizeof *s,(size_t)n-sizeof *s,&inner,&ln,b)||
       hdtr4_decode(inner,ln,&old,&on,&treasure)||on||treasure.count!=1||
       hdtr4_lookup(&treasure,CLAIM,DIGEST)!=1)return 0;
    memcpy(s,raw,sizeof *s);return 1;
}
static stats expected(const host *h,const hd_death_recipient *r){
    stats s=initial;s.xp+=(uint32_t)r->xp;s.gold+=(uint32_t)r->gold;
    if(r->actor[0]==1)s.item=h->item;
    return s;
}
static int equal(stats a,stats b){return a.xp==b.xp&&a.gold==b.gold&&a.item==b.item;}
static int player(void *v,const hd_death_plan *p,const hd_death_recipient *r){
    host *h=v;stats s;int found;
    if(!load(h,r->actor[0],&s,&book))return HD_DEATH_PROOF_UNCERTAIN;
    found=hd_player_regional_lookup(&book,p,r);
    if(found==1&&equal(s,expected(h,r)))return HD_DEATH_PROOF_EXACT;
    if(found==0&&equal(s,initial))return HD_DEATH_PROOF_ABSENT;
    return HD_DEATH_PROOF_CONFLICT;
}
/* Test disposition already selected; actual native adapter must persist an
 * authoritative corpse/escrow payload and transfer ledger. Here custody is
 * committed in the first actor save; explicit no-drop also has a receipt. */
static int corpse(void *v,const hd_death_plan *p){
    host *h=v;stats a,b;int result;
    if(p->corpse[0]!=(unsigned char)(h->item?2:1))return HD_DEATH_PROOF_CONFLICT;
    result=player(v,p,&p->recipients[0]);if(result!=HD_DEATH_PROOF_EXACT)return result;
    if(!load(h,1,&a,&book)||!load(h,2,&b,&book))return HD_DEATH_PROOF_UNCERTAIN;
    return a.item==h->item&&b.item==0?HD_DEATH_PROOF_EXACT:HD_DEATH_PROOF_CONFLICT;
}
static int absent(void *v,const hd_death_plan *p){(void)v;(void)p;return HD_DEATH_PROOF_EXACT;}
static void grant(host *h,const hd_death_plan *p,unsigned i){
    const hd_death_recipient *r=&p->recipients[i];stats s;
    int z=player(h,p,r);if(z==HD_DEATH_PROOF_EXACT)return;
    /* ABSENT is not general payout permission: this fixture additionally
     * establishes its exact baseline snapshot and immutable plan. */
    assert(z==HD_DEATH_PROOF_ABSENT);
    assert(load(h,r->actor[0],&s,&book)&&equal(s,initial));
    assert(hd_player_regional_stage(h->d,&book,p,r)==HD_PLAYER_REGIONAL_OK);
    s=expected(h,r);save(h,r->actor[0],&s,&book);
}
static hd_death_plan plan(host *h){
    hd_death_plan p;unsigned i;memset(&p,0,sizeof p);p.rule_id=h->rule;
    p.template_id=501;p.room_id=901;p.generation=1;p.due=280;p.count=2;
    p.plan_id[0]=7;p.plan_id[1]=(unsigned char)h->rule;p.corpse[0]=h->item?2:1;
    for(i=0;i<2;i++){hd_death_recipient *r=&p.recipients[i];r->actor[0]=(unsigned char)(i+1);
       r->before[0]=11;r->after[0]=12;r->after[1]=(unsigned char)i;r->xp=101+i;r->gold=17+i;}
    return p;
}
static void full_capacity(void){
    static hd_player_regional_book maximum,decoded;
    static hdtr4_book big,got;
    const unsigned char *inner,*old;size_t i,n,ln,legacy_n;
    for(i=0;i<HDTR4_TREASURE_MAX;i++){
        assert(snprintf(big.entries[i].claim,33,"%032x",(unsigned)i+1)==32);
        assert(snprintf(big.entries[i].digest,65,"%064x",(unsigned)i+2)==64);
    }
    big.count=HDTR4_TREASURE_MAX;
    assert(!hdtr4_encode(NULL,0,&big,legacy,sizeof legacy,&legacy_n));
    maximum.count=HD_PLAYER_REGIONAL_MAX;
    for(i=0;i<maximum.count;i++){
        hd_player_regional_entry *e=&maximum.entries[i];e->rule=(uint32_t)i+1;
        e->template_id=501;e->room_id=901;e->generation=1;e->due=280;
        e->plan_id[0]=1;e->reward.actor[0]=1;e->reward.before[0]=11;
        e->reward.after[0]=12;e->reward.xp=1;
    }
    n=99;raw[0]=0xaa;
    assert(hd_player_regional_encode(legacy,legacy_n,&maximum,raw,
           legacy_n+HD_PLAYER_REGIONAL_OVERHEAD-1,&n)==-1&&n==99&&raw[0]==0xaa);
    assert(!hd_player_regional_encode(legacy,legacy_n,&maximum,raw,sizeof raw,&n));
    assert(n==legacy_n+HD_PLAYER_REGIONAL_OVERHEAD);
    /* An HDTR4-only reader must not silently accept the new envelope. */
    assert(hdtr4_decode(raw,n,&old,&ln,&got)==-1);
    assert(!hd_player_regional_decode(raw,n,&inner,&ln,&decoded));
    assert(ln==legacy_n&&!memcmp(inner,legacy,ln)&&decoded.count==HD_PLAYER_REGIONAL_MAX);
    assert(!hdtr4_decode(inner,ln,&old,&ln,&got)&&ln==0&&got.count==HDTR4_TREASURE_MAX);
    assert(!memcmp(&got,&big,sizeof big));
    printf("Nested maximum receipts: %zu bytes; native prefix and legacy HDTR1/2/3 capacity additional\n",n);
}
static void reopen(const char *path,host *h){close(h->d);h->d=open(path,O_RDONLY|O_DIRECTORY|O_NOFOLLOW);assert(h->d>=0);}
int main(int argc,char **argv){
    int d,w;unsigned k,i;uint32_t rules[]={1,2,3,4,5,6};hd_clock_entry e;
    assert(argc==2);full_capacity();d=open(argv[1],O_RDONLY|O_DIRECTORY|O_NOFOLLOW);assert(d>=0);
    assert(hd_clock_commission(d,rules,6,100)==HD_CLOCK_OK);
    for(k=0;k<6;k++){
        host h={d,k+1,0};hd_death_authority a={&h,player,corpse,absent};hd_death_plan p,q;
        hd_regional_loot_rule loot={k+1,77,25,HD_APEX,1};
        /* Test-only synthetic chance; hit/miss each at three crash cuts. */
        h.item=hd_regional_loot_select(&loot,k<3?25:26);
        p=plan(&h);memset(&book,0,sizeof book);
        save(&h,1,&initial,&book);save(&h,2,&initial,&book);
        assert(hd_death_guarded_claim(h.d,h.rule,100,&a,&e)==HD_DEATH_OK);
        assert(hd_clock_death_prepare(h.d,h.rule,1,100,180)==HD_CLOCK_OK);
        assert(hd_death_plan_prepare(h.d,&p)==HD_DEATH_OK);
        pid_t child=fork();assert(child>=0);
        if(!child){for(i=0;i<k%3;i++)grant(&h,&p,i);_exit(70);}
        assert(waitpid(child,&w,0)==child&&WIFEXITED(w)&&WEXITSTATUS(w)==70);
        reopen(argv[1],&h);d=h.d;h.item=0;
        assert(hd_death_plan_read(d,h.rule,1,&q)==HD_DEATH_OK);
        assert(q.corpse[0]==p.corpse[0]&&q.due==280);
        /* Reconstruct the synthetic disposition from the immutable record,
         * not another RNG call or an in-memory selection. */
        h.item=q.corpse[0]==2?77:0;
        if(k%3<2)assert(hd_death_plan_confirm(d,h.rule,1,&a)==HD_DEATH_NOT_READY);
        assert(hd_death_guarded_claim(d,h.rule,999,&a,&e)==HD_DEATH_BLOCKED);
        for(i=0;i<2;i++)grant(&h,&q,i);
        reopen(argv[1],&h);d=h.d;
        /* Repeat recovery before confirmation; both original payouts remain. */
        for(i=0;i<2;i++)grant(&h,&q,i);
        assert(corpse(&h,&q)==HD_DEATH_PROOF_EXACT);
        assert(hd_death_plan_confirm(d,h.rule,1,&a)==HD_DEATH_OK);
        assert(hd_death_plan_confirm(d,h.rule,1,&a)==HD_DEATH_BLOCKED);
        assert(hd_death_guarded_claim(d,h.rule,279,&a,&e)==HD_DEATH_BLOCKED);
        assert(hd_death_guarded_claim(d,h.rule,280,&a,&e)==HD_DEATH_OK&&e.generation==2);
        assert(hd_death_guarded_claim(d,h.rule,999,&a,&e)==HD_DEATH_BLOCKED);
        for(i=0;i<2;i++)assert(player(&h,&q,&q.recipients[i])==HD_DEATH_PROOF_EXACT);
    }
    close(d);puts("COMPOSED_RECEIPT_RESTART_FIXTURE_PASS six hit/miss and process-exit cases, exact legacy receipts, no duplicate credits or items");return 0;
}
