/* Private native adapter. Isolated-playtest switch required by staging. */
#include "native_host.h"
#include "hd_item_flags.h"
#include <errno.h>
#include <limits.h>
#include <stdlib.h>
#include <string.h>
#include <sys/random.h>
#include <stdio.h>
extern int weight_ply(creature *),max_weight(creature *);
extern void compute_ac(creature *),compute_thaco(creature *);
extern void free_obj(object *);
extern void print(int,const char *,...);
static hd_reward_runtime realm;
static struct { const creature *owner; char name[20]; } fences[PMAX];
static int entropy(void *p,size_t n)
{
    unsigned char *b=p;while(n){ssize_t z=getrandom(b,n,0);if(z<0&&errno==EINTR)continue;
        if(z<=0)return 0;
        b+=z;n-=(size_t)z;
    }return 1;
}
static unsigned host_roll(unsigned lo,unsigned hi,void *ctx)
{
    uint32_t x,range,limit;(void)ctx;
#ifdef HD_PERM_REWARD_FIXTURE
    /* Compile-only synthetic deterministic sequence, never a command,
     * runtime override, environment variable, or production build flag. */
    extern unsigned hd_perm_fixture_roll(unsigned,unsigned);
    return hd_perm_fixture_roll(lo,hi);
#endif
    if(lo>hi||hi-lo>10000u)return UINT_MAX;
    range=hi-lo+1u;limit=UINT32_MAX-(UINT32_MAX%range);
    do{if(!entropy(&x,sizeof x))return UINT_MAX;}while(x>=limit);
    return lo+x%range;
}
static int protected_marks(const object *o,const creature *p)
{
    unsigned m=hi_mask(o);
    return p&&m==(HI_BOUND|HI_DROP|HI_SELL|HI_TRADE|HI_UNIQUE|HI_KEEP)&&
        !strncmp((const char *)hi_record(o)+7,p->name,20);
}
static int bind(object *o,const creature *p,void *ctx)
{
    (void)ctx;
    if(!o||!p||!hi_write(o,HI_BOUND|HI_DROP|HI_SELL|HI_TRADE|HI_UNIQUE|HI_KEEP,0,p->name))return 0;
    if(hd_reward_marker_kind(o,NULL,NULL)<(int)HD_PERM_ARTIFACT_COUNT)F_SET(o,ONSHAT);
    return protected_marks(o,p);
}
static int inventory(const creature *p,const object *o,int *worn)
{
    unsigned n=0,hits=0,i;const otag *t;
    if(worn)*worn=-1;
    if(!p||!o||o->first_obj||o->parent_obj||o->parent_rom)return 0;
    for(t=p->first_obj;t;t=t->next_tag){
        if(++n>80||!t->obj)return 0;
        if(t->obj==o){if(o->parent_crt!=p)return 0;++hits;}
    }
    for(i=0;i<MAXWEAR;i++)if(p->ready[i]==o){
        if(o->parent_crt&&o->parent_crt!=p)return 0;
        if(worn)*worn=(int)i;
        ++hits;
    }
    return hits==1;
}
static int placement(const creature *p,const object *o,void *ctx)
{(void)ctx;return protected_marks(o,p)&&inventory(p,o,NULL);}
static int capacity(const creature *p,const object *o,void *ctx)
{
    const otag *t;unsigned n=0,i;int weight,maximum;(void)ctx;
    if(!p||!o||hd_perm_host_fenced(p)||o->weight<0)return 0;
    for(t=p->first_obj;t;t=t->next_tag)if(++n>=80||!t->obj)return 0;
    for(i=0;i<MAXWEAR;i++)if(p->ready[i]&&++n>=80)return 0;
    weight=weight_ply((creature *)p);maximum=max_weight((creature *)p);
    return weight>=0&&maximum>=weight&&o->weight<=maximum-weight;
}
static int eligible(const creature *p,enum hd_perm_consumable k,int actor,void *ctx)
{(void)k;(void)actor;(void)ctx;return !hd_perm_host_fenced(p);}
static enum hd_reward_transaction attach_temp(creature *p,object *o,void *ctx)
{
    otag *t,**link;(void)ctx;
    if(!capacity(p,o,NULL))return HD_REWARD_NO_COMMIT;
    t=calloc(1,sizeof *t);if(!t)return HD_REWARD_NO_COMMIT;
    link=&p->first_obj;while(*link&&strcmp((*link)->obj->name,o->name)<=0)link=&(*link)->next_tag;
    t->obj=o;t->next_tag=*link;*link=t;o->parent_crt=p;
    return HD_REWARD_COMMITTED;
}
static enum hd_reward_transaction remove_temp(creature *p,object *o,void *ctx)
{
    otag **link,*t;int worn;(void)ctx;
    if(!placement(p,o,NULL)||!inventory(p,o,&worn))return HD_REWARD_UNCERTAIN;
    if(worn>=0){p->ready[worn]=NULL;F_CLR(o,OWEARS);}
    else {
        link=&p->first_obj;while((t=*link)&&t->obj!=o)link=&t->next_tag;
        if(!t)return HD_REWARD_UNCERTAIN;
        *link=t->next_tag;free(t);
    }
    o->parent_crt=NULL;free_obj(o);
    if(p->class>0&&p->level>0){compute_ac(p);compute_thaco(p);}
    return HD_REWARD_COMMITTED;
}
static void notice(creature *p,enum hd_perm_catalog_kind kind,int expired,void *ctx)
{
    object sample;(void)ctx;
    if(!p||p->fd<0||p->fd>=PMAX||!hd_perm_catalog_object(kind,&sample))return;
    if(expired)return; /* native teardown may have already closed the socket */
    if(kind<HD_PERM_ARTIFACT_COUNT)
        print(p->fd,"Rare permanent-monster reward: %s! Bound to you for this session; death does not remove it.\n",sample.name);
    else print(p->fd,"Permanent-monster reward: %s! Use the carried item to activate it.\n",sample.name);
}
static const hd_reward_ops ops={host_roll,bind,capacity,placement,eligible,
    hd_perm_store_award,hd_perm_store_consume,attach_temp,remove_temp,notice};
static int boot(void)
{
    uint64_t epoch;
    if(realm.initialized)return 1;
    if(!entropy(&epoch,sizeof epoch)||!epoch)return 0;
    /* The isolated native playtest has synthetic empty player / vault
     * roots; production boot requires separately verified absence of
     * persisted temporary reward copies. Never reuse a boot epoch. */
#ifdef HD_PERM_REWARDS_EXPERIMENTAL
    return hd_reward_runtime_init(&realm,&ops,NULL,epoch,1);
#else
    (void)ops;return 0;
#endif
}
void hd_perm_host_death(creature *p)
{
    if(!p||hd_perm_host_fenced(p)||!boot())return;
    (void)hd_reward_deliver(&realm,p);
}
int hd_perm_host_equip(const creature *p,const object *o)
{
    int k=hd_reward_marker_kind(o,NULL,NULL);
    if(k==HD_REWARD_NOT_MARKED)return 1;
    return p&&!hd_perm_host_fenced(p)&&protected_marks(o,p)&&hd_reward_artifact_access(&realm,p,o);
}
int hd_perm_host_use(creature *p,object *o,int no_target)
{
    int k=hd_reward_marker_kind(o,NULL,NULL);enum hd_perm_use_result result;
    if(k==HD_REWARD_NOT_MARKED)return 0;
    if(k>=0&&protected_marks(o,p)&&!hd_perm_host_fenced(p)&&boot()){
        result=hd_reward_native_use(&realm,p,o,no_target);
        if(result==HD_REWARD_NOT_HANDLED)return 0;
        if(result==HD_REWARD_USED)return 1;
    }
    if(p&&p->fd>=0&&p->fd<PMAX)print(p->fd,"That reward cannot be used here, or has no effect.\n");
    return 1;
}
void hd_perm_host_logout(creature *p){hd_reward_owner_end(&realm,p);}
void hd_perm_host_free(const object *o){hd_reward_destroyed(&realm,o);}
void hd_perm_host_fence(creature *p)
{
    if(!p||p->fd<0||p->fd>=PMAX||!memchr(p->name,0,20))return;
    fences[p->fd].owner=p;memcpy(fences[p->fd].name,p->name,20);
    print(p->fd,"Reward save could not be confirmed. Reconnect to reconcile your saved inventory.\n");
}
int hd_perm_host_fenced(const creature *p)
{return p&&p->fd>=0&&p->fd<PMAX&&fences[p->fd].owner==p;}
int hd_perm_host_blocks_save(const char *name)
{
    unsigned i;if(!name)return 0;
    for(i=0;i<PMAX;i++)if(fences[i].owner&&!strncmp(fences[i].name,name,20))return 1;
    return 0;
}
void hd_perm_host_forget(int fd){if(fd>=0&&fd<PMAX)memset(&fences[fd],0,sizeof fences[fd]);}

/* No modification to ordinary serialized nodes. Bounded marker detection
 * precedes any filtered player snapshot; unknown or nested temporary marks
 * stop the write. The checked serializer and size computation both call
 * this exact function. */
static int scan(const otag *t,unsigned depth,const object **seen,unsigned *n,int *temp)
{
    for(;t;t=t->next_tag){
        unsigned i;const object *o=t->obj;int k;
        if(!o||depth>16||*n>=256)return 0;
        for(i=0;i<*n;i++)if(seen[i]==o)return 0;
        seen[(*n)++]=o;k=hd_reward_marker_kind(o,NULL,NULL);
        if(k==HD_REWARD_BAD_MARK||(k>=0&&depth>1))return 0;
        if(k>=0&&k<(int)HD_PERM_ARTIFACT_COUNT)*temp=1;
        if(o->first_obj&&!scan(o->first_obj,depth+1,seen,n,temp))return 0;
    }
    return 1;
}
int hd_perm_host_project(const creature *p,hd_perm_native_snapshot **out)
{
    const object *seen[256];unsigned n=0,i;int temp=0;hd_perm_native_snapshot *s;
    if(!out)return -1;
    *out=NULL;
    if(!p||p->type!=PLAYER)return 0;
    /* A caller skipping native equipment normalization must not leak a
     * marked worn item or its derived stats into a save. */
    for(i=0;i<MAXWEAR;i++)if(p->ready[i]&&hd_reward_marker_kind(p->ready[i],NULL,NULL)!=HD_REWARD_NOT_MARKED)return -1;
    if(!scan(p->first_obj,1,seen,&n,&temp))return -1;
    if(!temp)return 0;
    s=calloc(1,sizeof *s);if(!s)return -1;
    if(!hd_perm_native_snapshot_build(p,s,hd_reward_save_classify,NULL)){
        free(s);return -1;
    }
    /* The native reader recomputes stats after auto-equip. No temporary
     * derived AC/THAC0 is retained in the detached save image. */
    if(s->player.class>0&&s->player.level>0){compute_ac(&s->player);compute_thaco(&s->player);}
    *out=s;return 1;
}
int hd_perm_host_object_save(const object *o)
{return hd_reward_save_classify(o,NULL)==HD_NATIVE_ORDINARY;}
