#include "native_host.h"
#include "hd_item_flags.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>
static unsigned checks,roll=1,choice=0;
#define CHECK(x) do{++checks;if(!(x)){fprintf(stderr,"check %u line %d: %s\n",checks,__LINE__,#x);exit(1);}}while(0)
static creature p;
static room r;
static ctag one;
void print(int fd,const char *s,...){(void)fd;(void)s;}
int weight_ply(creature *a){(void)a;return 0;}
int max_weight(creature *a){(void)a;return 100;}
void compute_ac(creature *a){a->armor=100;}
void compute_thaco(creature *a){a->thaco=20;}
void free_obj(object *o){hd_perm_host_free(o);free(o);}
unsigned hd_perm_fixture_roll(unsigned lo,unsigned hi){return lo==1&&hi==10000?roll:lo==0&&hi==2?choice:UINT_MAX;}
enum hd_reward_transaction hd_perm_store_award(creature *a,object *o,void *ctx)
{
    otag *t=calloc(1,sizeof *t);(void)ctx;CHECK(t);t->obj=o;t->next_tag=a->first_obj;a->first_obj=t;o->parent_crt=a;
    return HD_REWARD_COMMITTED;
}
enum hd_reward_transaction hd_perm_store_consume(creature *a,object *o,void *ctx)
{
    otag **t=&a->first_obj,*old;(void)ctx;
    while(*t&&(*t)->obj!=o)t=&(*t)->next_tag;
    if(!*t)return HD_REWARD_NO_COMMIT;
    old=*t;*t=old->next_tag;free(old);free_obj(o);return HD_REWARD_COMMITTED;
}
int main(void)
{
    object *o,*c;otag *tag;hd_perm_native_snapshot *view=NULL;
    memset(&p,0,sizeof p);p.type=PLAYER;p.class=FIGHTER;p.level=10;p.fd=1;
    p.hpmax=100;p.hpcur=50;strcpy(p.name,"Smokehero");p.rom_num=r.rom_num=300;p.parent_rom=&r;
    one.crt=&p;r.first_ply=&one;
    hd_perm_host_death(&p);CHECK(p.first_obj);
    o=p.first_obj->obj;
    CHECK(hd_reward_marker_kind(o,NULL,NULL)==HD_CATALOG_BLADE);
    CHECK(hi_mask(o)==(HI_BOUND|HI_DROP|HI_SELL|HI_TRADE|HI_UNIQUE|HI_KEEP));
    CHECK(hd_perm_host_equip(&p,o)&&!hd_perm_host_object_save(o));
    CHECK(hd_perm_host_project(&p,&view)==1&&view&&view->retained==0&&view->omitted==1);
    CHECK(view->player.armor==100&&view->player.thaco==20);free(view);view=NULL;
    roll=326;hd_perm_host_death(&p);CHECK(p.first_obj&&p.first_obj->obj!=o);
    c=p.first_obj->obj;CHECK(hd_reward_marker_kind(c,NULL,NULL)==HD_CATALOG_CANDY&&hd_perm_host_object_save(c));
    CHECK(hd_perm_host_project(&p,&view)==1&&view&&view->retained==1&&view->omitted==1);
    CHECK(hd_reward_marker_kind(view->player.first_obj->obj,NULL,NULL)==HD_CATALOG_CANDY);free(view);view=NULL;
    CHECK(hd_perm_host_use(&p,c,1)&&p.hpcur==90);
    CHECK(p.first_obj->obj==o&&!p.first_obj->next_tag);
    /* Native wear/wield detaches the inventory parent pointer. */
    tag=p.first_obj;p.first_obj=tag->next_tag;free(tag);o->parent_crt=NULL;p.ready[WIELD-1]=o;
    F_SET(o,OWEARS);
    CHECK(hd_perm_host_project(&p,&view)==-1&&!view);
    p.hpcur=0;CHECK(p.ready[WIELD-1]==o);p.hpcur=100;
    CHECK(hd_perm_host_equip(&p,o));
    hd_perm_host_logout(&p);CHECK(!p.ready[WIELD-1]&&!p.first_obj);
    roll=1;hd_perm_host_death(&p);CHECK(p.first_obj);hd_perm_host_logout(&p);CHECK(!p.first_obj);
    hd_perm_host_fence(&p);CHECK(hd_perm_host_fenced(&p)&&hd_perm_host_blocks_save("Smokehero"));
    hd_perm_host_death(&p);CHECK(!p.first_obj);
    hd_perm_host_forget(1);CHECK(!hd_perm_host_fenced(&p)&&!hd_perm_host_blocks_save("Smokehero"));
    printf("Native reward host binding/projection/retention: %u checks passed.\n",checks);
    return 0;
}
