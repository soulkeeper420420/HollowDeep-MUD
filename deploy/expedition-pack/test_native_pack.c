#include "mstruct.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
static creature p;
static room location;
static object items[30],nested,worn,other;
static otag tags[30],inner;
static char output[16384];
static unsigned checks;
#define CHECK(x) do{checks++;if(!(x)){fprintf(stderr,"Line %d: %s\n%s",__LINE__,#x,output);exit(1);}}while(0)
#define HAS(x) CHECK(strstr(output,x)!=NULL)
#define NO(x) CHECK(strstr(output,x)==NULL)
void print(int fd,const char *fmt,...){va_list ap;size_t len=strlen(output);int n;if(fd!=p.fd)abort();va_start(ap,fmt);n=vsnprintf(output+len,sizeof output-len,fmt,ap);va_end(ap);if(n<0||(size_t)n>=sizeof output-len)abort();}
int max_weight(creature *target){if(target!=&p)abort();return 100;}
static const char *wear_slot(int i){return i==WIELD?"wield":"other";}
int hd_pack_provision_info(creature *target,object *o,unsigned *sec){if(target!=&p)abort();*sec=0;if(o==&items[0]){*sec=360;return 1;}if(o==&items[1]){*sec=540;return 2;}return 0;}
#include "native_pack.inc"
static void run(const char *line){
    cmd c,orig;creature old=p;
    object snapshot[30],n=nested,w=worn,other_before=other;
    otag t[30],in=inner;
    memcpy(snapshot,items,sizeof items);memcpy(t,tags,sizeof tags);
    memset(&c,0,sizeof c);strcpy(c.fullstr,line);orig=c;output[0]=0;
    hd_pack(&p,&c);
    CHECK(!memcmp(&p,&old,sizeof p));CHECK(!memcmp(&c,&orig,sizeof c));
    CHECK(!memcmp(items,snapshot,sizeof items));CHECK(!memcmp(tags,t,sizeof tags));
    CHECK(!memcmp(&nested,&n,sizeof n)&&!memcmp(&worn,&w,sizeof w)&&!memcmp(&inner,&in,sizeof in)&&!memcmp(&other,&other_before,sizeof other_before));
}
int main(void){
    int i;p.type=PLAYER;p.fd=3;p.parent_rom=&location;
    for(i=0;i<30;i++){snprintf(items[i].name,sizeof items[i].name,"gear %02d",i);items[i].weight=1;items[i].type=SHARP;tags[i].obj=&items[i];if(i<29)tags[i].next_tag=&tags[i+1];}
    p.first_obj=&tags[0];strcpy(items[0].name,"oat bread");strcpy(items[1].name,"springwater");strcpy(items[2].name,"pretend bread");strcpy(items[3].key[2],"private-key");items[4].type=CONTAINER;items[4].first_obj=&inner;inner.obj=&nested;nested.weight=4;strcpy(nested.name,"nested treasure");
    F_SET(&items[5],OINVIS);F_SET(&items[6],OHIDDN);F_SET(&items[7],OSCENE);F_SET(&items[8],OWTLES);
    worn.weight=3;worn.type=SHARP;strcpy(worn.name,"wielded sword");F_SET(&worn,OWTLES);p.ready[WIELD-1]=&worn;strcpy(other.name,"peer item");
    run("pack");HAS("Carrying load: 36 / 100 lb");HAS("Visible carried: 27");HAS("Food: 1 item(s), 6 min 00 sec");HAS("Drink: 1 item(s), 9 min 00 sec");
    run("pack supplies");HAS("oat bread");HAS("springwater");NO("pretend bread");NO("nested treasure");NO("peer item");
    run("pack all");HAS("Page 1/3");NO("gear 05");NO("gear 06");NO("gear 07");
    run("pack all 2");HAS("Page 2/3");NO("oat bread");
    run("pack all 3");HAS("Page 3/3");HAS("gear 29");
    run("pack all 4");HAS("No items on this page");
    run("pack find BREAD");HAS("oat bread");HAS("pretend bread");
    run("pack find private-key");HAS("No visible matching items");
    run("pack worn");HAS("[wield] wielded sword");
    run("pack load");HAS("Free capacity: 64 lb");
    run("pack all 0");HAS("Use pack");run("pack find");HAS("Use pack");run("pack load 1");HAS("Use pack");run("pack cheese");HAS("Use pack");
    F_SET(&p,PBLIND);run("pack");HAS("blind");F_CLR(&p,PBLIND);
    F_SET(&p,PALIAS);run("pack");CHECK(!output[0]);F_CLR(&p,PALIAS);
    tags[29].next_tag=&tags[0];run("pack all");HAS("inventory unavailable");run("pack load");HAS("load unavailable");tags[29].next_tag=NULL;
    inner.obj=&items[4];run("pack load");HAS("load unavailable");inner.obj=&nested;
    p.ready[BODY-1]=&items[0];run("pack");HAS("inventory unavailable");
    printf("EXPEDITION_PACK_NATIVE_FIXTURE_OK checks=%u\n",checks);return 0;
}
