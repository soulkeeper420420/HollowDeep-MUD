/* Original HollowDeep gear upkeep. Existing repair is intentionally retained.
 * The paid service atomically persists gold and the exact carried item together;
 * it does not touch stats, flags, enchantments, max durability, loot or XP. */
#ifdef HD74_PRIVATE_NATIVE
#include "hd_player_store.h"
#else
#include "mstruct.h"
#endif
#include "native_maintenance.h"
#include "maintenance_policy.h"
#include <string.h>
#include <limits.h>
extern void print(int fd,const char *fmt,...);
extern int is_enm_crt(char *,creature *);
extern object *find_obj(creature *,otag *,char *,int);
#ifndef HD74_PRIVATE_NATIVE
extern int save_ply(char *,creature *);
#endif

static int gear(const object *o)
{
    return o&&o->type>=SHARP&&(o->type<=MISSILE||o->type==ARMOR);
}
static int visible(const creature *p,const object *o)
{
    return !F_ISSET(o,OHIDDN)&&!F_ISSET(o,OSCENE)&&
        (!F_ISSET(o,OINVIS)||F_ISSET(p,PDINVI));
}
static int one_word(const cmd *c,int i)
{
    return c->str[i][0]&&memchr(c->str[i],0,sizeof(c->str[i]))!=NULL;
}
static int inventory_ok(const creature *p)
{
    const otag *t;unsigned count=0;
    for(t=p->first_obj;t;t=t->next_tag)if(++count>4096||!t->obj)return 0;
    return 1;
}
static int carried_exact(const creature *p,const object *o)
{
    const otag *t;int i,count=0;
    if(!o||!visible(p,o)||o->parent_crt!=p||o->parent_obj||o->parent_rom||o->first_obj)return 0;
    for(t=p->first_obj;t;t=t->next_tag)if(t->obj==o)count++;
    for(i=0;i<MAXWEAR;i++)if(p->ready[i]==o)return 0;
    return count==1;
}
static int unsafe(const creature *p)
{
    ctag *t;unsigned count=0;room *r=p->parent_rom;
    if(!r||p->hpcur<=0||p->first_enm||F_ISSET(r,RPHARM)||F_ISSET(r,RFIRER)||
        F_ISSET(r,RWATER)||F_ISSET(r,RPPOIS))return 1;
    for(t=r->first_mon;t;t=t->next_tag)if(++count>4096||!t->crt||is_enm_crt((char *)p->name,t->crt))return 1;
    for(t=r->first_ply;t;t=t->next_tag)if(++count>4096||!t->crt||
        (t->crt!=p&&is_enm_crt((char *)p->name,t->crt)))return 1;
    return 0;
}
static int save_service(creature *p)
{
#ifdef HD74_PRIVATE_NATIVE
    int result=hd_store_save_live_player(p->name,p);
    if(result==HD_STORE_OK)return 0;
    if(result==HD_STORE_UNCERTAIN)return 2;
    return 1;
#else
    return save_ply(p->name,p)==0?0:1;
#endif
}
static void print_condition(creature *p,const object *o)
{
    int pct=hd_maintenance_percent(o->shotscur,o->shotsmax);
    if(pct<0){print(p->fd,"  %1i: condition unavailable\n",o);return;}
    print(p->fd,"  %1i: %d/%d (%d%%)%s%s\n",o,o->shotscur,o->shotsmax,pct,
        o->shotscur==0?" [BROKEN]":pct<=25?" [WORN]":"",
        F_ISSET(o,ONOFIX)?" [NOT REPAIRABLE]":"");
}
int hd_condition_command(creature *p,cmd *c)
{
    int i,count=0;
    if(!p||!c||c->num<2||!one_word(c,1)||strcmp(c->str[1],"condition"))return 0;
    if(c->num!=2||c->val[1]!=1){print(p->fd,"Usage: equipment condition\n");return 1;}
    if(p->type!=PLAYER||F_ISSET(p,PBLIND)){print(p->fd,"You cannot inspect equipment in these conditions.\n");return 1;}
    print(p->fd,"WORN EQUIPMENT CONDITION\n");
    for(i=0;i<MAXWEAR;i++)if(gear(p->ready[i])&&visible(p,p->ready[i])) {
        print_condition(p,p->ready[i]);count++;
    }
    if(!count)print(p->fd,"No visible worn weapons or armor.\n");
    print(p->fd,"Remove an item first; repair quote <item> previews the safe smithy service.\n");
    return 1;
}
int hd_maintenance_command(creature *p,cmd *c,int *result)
{
    object *o;long price,before_gold;short before_shots;int quote,status;
    if(!p||!c||!result||c->num<2||!one_word(c,1))return 0;
    quote=!strcmp(c->str[1],"quote");
    if(!quote&&strcmp(c->str[1],"maintain"))return 0;
    *result=0;
    if(c->num!=3||c->val[1]!=1||!one_word(c,2)||c->val[2]<1||c->val[2]>INT_MAX) {
        print(p->fd,"Usage: repair quote <carried item> [number] or repair maintain <carried item> [number]\n");return 1;
    }
    if(p->type!=PLAYER||F_ISSET(p,PBLIND)||!inventory_ok(p)) {
        print(p->fd,"You cannot inspect your carried gear in these conditions.\n");return 1;
    }
    o=find_obj(p,p->first_obj,c->str[2],(int)c->val[2]);
    if(!carried_exact(p,o)){print(p->fd,"Choose a visible carried item; remove worn gear first.\n");return 1;}
    if(!gear(o)||F_ISSET(o,ONOFIX)) {
        print(p->fd,"The smithy cannot maintain that item.\n");return 1;
    }
    price=hd_maintenance_price(o->value,o->shotscur,o->shotsmax);
    if(price<0){print(p->fd,"The item condition cannot be verified. No change made.\n");return 1;}
    if(!price){print(p->fd,"That item is already at full condition. No charge.\n");return 1;}
    if(quote) {
        print_condition(p,o);
        print(p->fd,"Safe maintenance quote: %ld gold for full condition. Visit a repair shop and use repair maintain <item>.\n",price);
        return 1;
    }
    if(!p->parent_rom||!F_ISSET(p->parent_rom,RREPAI)) {
        print(p->fd,"This is not a repair shop. No charge.\n");return 1;
    }
    if(unsafe(p)){print(p->fd,"The smithy only maintains equipment outside combat in safe conditions.\n");return 1;}
    if(p->gold<price){print(p->fd,"You need %ld gold for safe maintenance. No charge.\n",price);return 1;}
    before_gold=p->gold;before_shots=o->shotscur;
    p->gold-=price;o->shotscur=o->shotsmax;
    status=save_service(p);
    if(status==1) {
        p->gold=before_gold;o->shotscur=before_shots;
        print(p->fd,"Maintenance could not be saved. Your gold and item condition are unchanged.\n");return 1;
    }
    if(status==2) {
        print(p->fd,"Maintenance could not be confirmed. Reconnect to check your saved gold and item condition.\n");
        *result=DISCONNECT;return 1;
    }
    print(p->fd,"Safe maintenance complete: %ld gold; %1i is at full condition. Saved.\n",price,o);
    return 1;
}
