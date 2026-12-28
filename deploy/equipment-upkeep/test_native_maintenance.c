#include "mstruct.h"
#include "native_maintenance.h"
#include "maintenance_policy.h"
#include <assert.h>
#include <stdarg.h>
#include <string.h>
#include <stdio.h>
static char last[256];
static int save_calls,save_result,combat;
static creature p;
static object item, second;
static otag t,t2;
static room r;
void print(int fd,const char *fmt,...)
{
    (void)fd;snprintf(last,sizeof(last),"%s",fmt);
}
int is_enm_crt(char *name,creature *c){(void)name;(void)c;return combat;}
object *find_obj(creature *c,otag *first,char *key,int chosen)
{
    otag *tag; int i=0;(void)c;
    for(tag=first;tag;tag=tag->next_tag)
        if(EQUAL(tag->obj,key)&&++i==chosen)return tag->obj;
    return 0;
}
int hd_store_save_live_player(const char *name,creature *c)
{
    assert(c==&p&&strcmp(name,"Fixture")==0);
    assert(c->gold>=0);save_calls++;return save_result;
}
static cmd make(const char *sub,const char *word,int n)
{
    cmd c;memset(&c,0,sizeof(c));strcpy(c.str[0],"repair");strcpy(c.str[1],sub);
    c.val[0]=c.val[1]=1;c.num=word?3:2;
    if(word){strcpy(c.str[2],word);c.val[2]=n;}return c;
}
static void reset(void)
{
    memset(&p,0,sizeof p);memset(&r,0,sizeof r);memset(&item,0,sizeof item);
    memset(&second,0,sizeof second);memset(&t,0,sizeof t);memset(&t2,0,sizeof t2);
    strcpy(p.name,"Fixture");p.type=PLAYER;p.hpcur=10;p.gold=100;
    p.parent_rom=&r;F_SET(&r,RREPAI);p.first_obj=&t;t.obj=&item;
    strcpy(item.name,"sword");item.type=SHARP;item.parent_crt=&p;
    item.value=200;item.shotscur=20;item.shotsmax=100;item.adjustment=3;F_SET(&item,OENCHA);
    save_calls=save_result=combat=0;
}
int main(void)
{
    int res,i;cmd c;object before;
    assert(hd_maintenance_price(0,0,1)==1);
    assert(hd_maintenance_price(200,20,100)==80);
    assert(hd_maintenance_price(201,20,100)==81);
    assert(hd_maintenance_price(LONG_MAX,0,SHRT_MAX)==LONG_MAX/2+1);
    assert(hd_maintenance_price(-1,0,100)==-1);
    assert(hd_maintenance_price(5,-1,100)==-1);
    assert(hd_maintenance_price(5,101,100)==-1);
    for(i=0;i<=100;i++)assert(hd_maintenance_price(123,i,100)==(i==100?0:(123L*(100-i)+199)/200));
    reset();before=item;c=make("quote","sword",1);
    assert(hd_maintenance_command(&p,&c,&res)&&res==0&&save_calls==0&&p.gold==100&&!memcmp(&before,&item,sizeof item));
    c=make("maintain","sword",1);assert(hd_maintenance_command(&p,&c,&res)&&!res&&save_calls==1&&p.gold==20);
    before.shotscur=100;assert(!memcmp(&before,&item,sizeof item));
    assert(hd_maintenance_command(&p,&c,&res)&&save_calls==1&&p.gold==20);
    reset();save_result=-1;before=item;assert(hd_maintenance_command(&p,&c,&res)&&!res&&save_calls==1&&p.gold==100&&!memcmp(&before,&item,sizeof item));
    reset();save_result=-2;assert(hd_maintenance_command(&p,&c,&res)&&res==DISCONNECT&&save_calls==1);
    reset();F_CLR(&r,RREPAI);assert(hd_maintenance_command(&p,&c,&res)&&save_calls==0&&p.gold==100);
    reset();p.gold=79;assert(hd_maintenance_command(&p,&c,&res)&&save_calls==0&&p.gold==79);
    reset();F_SET(&item,ONOFIX);assert(hd_maintenance_command(&p,&c,&res)&&save_calls==0&&item.shotscur==20);
    reset();F_SET(&p,PBLIND);assert(hd_maintenance_command(&p,&c,&res)&&save_calls==0);
    reset();p.first_enm=(etag *)1;assert(hd_maintenance_command(&p,&c,&res)&&save_calls==0);
    reset();F_SET(&r,RPHARM);assert(hd_maintenance_command(&p,&c,&res)&&save_calls==0);
    reset();p.ready[0]=&item;assert(hd_maintenance_command(&p,&c,&res)&&save_calls==0);
    reset();item.parent_crt=0;assert(hd_maintenance_command(&p,&c,&res)&&save_calls==0);
    reset();t.next_tag=&t;assert(hd_maintenance_command(&p,&c,&res)&&save_calls==0);
    reset();second=item;second.shotscur=40;t.next_tag=&t2;t2.obj=&second;
    c=make("maintain","sword",2);assert(hd_maintenance_command(&p,&c,&res)&&save_calls==1&&p.gold==40&&item.shotscur==20&&second.shotscur==100);
    reset();c=make("sword",NULL,0);assert(!hd_maintenance_command(&p,&c,&res)&&save_calls==0);
    c=make("condition",NULL,0);p.ready[0]=&item;assert(hd_condition_command(&p,&c)&&save_calls==0&&item.shotscur==20);
    puts("NATIVE_MAINTENANCE_PORTABLE_POLICY_OK");return 0;
}
