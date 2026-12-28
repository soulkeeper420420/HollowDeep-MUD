#include "targets.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned checks;
#define CHECK(x) do{++checks;if(!(x)){fprintf(stderr,"Corpse target failure %d: %s\n",__LINE__,#x);exit(1);}}while(0)
static hd_corpse_target corp(uint64_t id,const char*n,const char*k,unsigned visible,unsigned monster,unsigned eligible)
{
    hd_corpse_target c;
    memset(&c,0,sizeof c);
    c.id=id;c.visible=visible;c.monster_corpse=monster;c.eligible=eligible;
    snprintf(c.origin_name,sizeof c.origin_name,"%s",n);
    snprintf(c.keys[0],sizeof c.keys[0],"%s",k);
    return c;
}
static void check(const hd_corpse_target *c,size_t count,const char*token,int expected,uint64_t id)
{
    uint64_t chosen=9999999u;
    CHECK(hd_corpse_resolve_shortcut(c,count,token,&chosen)==expected);
    CHECK(chosen==(expected==HD_CORPSE_SELECTED?id:9999999u));
}
int main(void)
{
    hd_corpse_target e[HD_CORPSE_TARGET_MAX],saved[HD_CORPSE_TARGET_MAX];
    char result[512],old[512],tiny[12],small[20],longtoken[65];
    size_t i,j;
    e[0]=corp(23,"Barnacle Bill","bill",1,1,1);
    e[1]=corp(24,"Grain sparrow","sparrow",1,1,1);
    e[2]=corp(25,"Briar lurker","lurker",1,1,1);
    e[3]=corp(26,"Barnacle Ghost","ghost",0,1,1);
    check(e,4,"corpse",HD_CORPSE_LEGACY,0);
    check(e,4,"CORPSE",HD_CORPSE_LEGACY,0);
    check(e,4,"123456789",HD_CORPSE_LEGACY,0);
    check(e,4,"corpse 123",HD_CORPSE_BAD_INPUT,0);
    check(e,4,"b",HD_CORPSE_AMBIGUOUS,0);
    check(e,4,"ba",HD_CORPSE_SELECTED,23);
    check(e,4,"BA",HD_CORPSE_SELECTED,23);
    check(e,4,"barna",HD_CORPSE_SELECTED,23);
    check(e,4,"barnacle",HD_CORPSE_SELECTED,23);
    check(e,4,"bi",HD_CORPSE_SELECTED,23);
    check(e,4,"bill",HD_CORPSE_SELECTED,23);
    check(e,4,"g",HD_CORPSE_SELECTED,24);
    check(e,4,"sp",HD_CORPSE_SELECTED,24);
    check(e,4,"lur",HD_CORPSE_SELECTED,25);
    check(e,4,"go",HD_CORPSE_NO_MATCH,0);
    check(e,4,"arn",HD_CORPSE_NO_MATCH,0);
    check(e,4,"c",HD_CORPSE_AMBIGUOUS,0);
    check(e,4,"co",HD_CORPSE_AMBIGUOUS,0);
    check(e,1,"c",HD_CORPSE_SELECTED,23);
    check(e,1,"CO",HD_CORPSE_SELECTED,23);
    check(NULL,0,"r",HD_CORPSE_NO_MATCH,0);
    check(e,4,"",HD_CORPSE_BAD_INPUT,0);
    check(e,4,"-2",HD_CORPSE_BAD_INPUT,0);
    check(e,4,"a*",HD_CORPSE_BAD_INPUT,0);
    check(e,4,"a\nb",HD_CORPSE_BAD_INPUT,0);
    memset(longtoken,'a',sizeof longtoken-1);longtoken[sizeof longtoken-1]=0;
    check(e,4,longtoken,HD_CORPSE_BAD_INPUT,0);
    /* A visible player corpse must not be sacrificed or silently ignored
     * when its name could be the intended target. */
    e[3]=corp(26,"Barnacle Player","barnacle",1,0,0);
    check(e,4,"ba",HD_CORPSE_AMBIGUOUS,0);
    check(e,4,"player",HD_CORPSE_PROTECTED,0);
    e[3]=corp(26,"Barnacle Bill","bill",1,1,1);
    check(e,4,"bill",HD_CORPSE_AMBIGUOUS,0);
    e[3].eligible=0;
    check(e,4,"bill",HD_CORPSE_AMBIGUOUS,0);
    e[3]=corp(26,"Bat","bat",1,1,0);
    check(e,4,"bat",HD_CORPSE_PROTECTED,0);
    check(e,4,"ba",HD_CORPSE_AMBIGUOUS,0);
    e[3]=corp(26,"Bar","bar",1,1,1);
    check(e,4,"bar",HD_CORPSE_SELECTED,26); /* exact before prefix */
    e[3].visible=0;
    check(e,4,"bar",HD_CORPSE_SELECTED,23);
    e[3].id=23;
    check(e,4,"bill",HD_CORPSE_BAD_INPUT,0);
    e[3].id=26;e[3].visible=1;e[3].monster_corpse=0;e[3].eligible=1;
    check(e,4,"bill",HD_CORPSE_BAD_INPUT,0);
    e[3]=corp(26,"Bar","bar",1,1,1);
    memset(e[3].origin_name,'a',sizeof e[3].origin_name);
    check(e,4,"bill",HD_CORPSE_BAD_INPUT,0);
    e[3]=corp(26,"Bar","bar",1,1,1);
    memset(e[3].keys[0],'b',sizeof e[3].keys[0]);
    check(e,4,"bill",HD_CORPSE_BAD_INPUT,0);
    e[3]=corp(26,"Bar\nInjected","bar",1,1,1);
    check(e,4,"bill",HD_CORPSE_BAD_INPUT,0);
    check(e,HD_CORPSE_TARGET_MAX+1u,"ba",HD_CORPSE_BAD_INPUT,0);

    /* Group counts and do not emit repeated help prompts in room output. */
    e[0]=corp(1,"goblin","goblin",1,1,1);
    e[1]=corp(2,"goblin","goblin",1,1,1);
    e[2]=corp(3,"skeleton","skeleton",1,1,1);
    e[3]=corp(4,"ghost","ghost",0,1,1);
    e[4]=corp(5,"Player","player",1,0,0);
    CHECK(hd_corpse_compact_summary(e,5,result,sizeof result));
    CHECK(!strcmp(result,"Corpses (3): goblin x2, skeleton."));
    CHECK(!strstr(result,"loot corpses")&&!strstr(result,"Type ")&&!strstr(result,"Player")&&!strstr(result,"ghost"));
    memset(tiny,0x78,sizeof tiny);
    CHECK(!hd_corpse_compact_summary(e,5,tiny,sizeof tiny));
    for(i=0;i<sizeof tiny;i++)CHECK(tiny[i]==0x78);
    CHECK(hd_corpse_compact_summary(e,5,small,sizeof small));
    CHECK(!strcmp(small,"Corpses (3)."));
    memset(old,0x6a,sizeof old);memcpy(result,old,sizeof result);
    CHECK(!hd_corpse_compact_summary(e,1,result,sizeof result));
    CHECK(!memcmp(result,old,sizeof result));
    CHECK(!hd_corpse_compact_summary(e,0,result,sizeof result));
    CHECK(!memcmp(result,old,sizeof result));
    /* Complete-room cap and order-invariance tests. */
    for(i=0;i<HD_CORPSE_TARGET_MAX;i++)e[i]=corp(i+1,i%2?"raven":"rat",i%2?"raven":"rat",1,1,1);
    memcpy(saved,e,sizeof e);
    check(e,HD_CORPSE_TARGET_MAX,"r",HD_CORPSE_AMBIGUOUS,0);
    CHECK(hd_corpse_compact_summary(e,HD_CORPSE_TARGET_MAX,result,sizeof result));
    CHECK(!strcmp(result,"Corpses (256): rat x128, raven x128."));
    CHECK(!memcmp(e,saved,sizeof e));
    for(i=0;i<HD_CORPSE_TARGET_MAX;i++){
        for(j=0;j<HD_CORPSE_TARGET_MAX;j++)e[j].visible=(i==j);
        check(e,HD_CORPSE_TARGET_MAX,"r",HD_CORPSE_SELECTED,i+1);
        check(e,HD_CORPSE_TARGET_MAX,"c",HD_CORPSE_SELECTED,i+1);
    }
    printf("Corpse keyword and compact display checks: %u passed\n",checks);
    return 0;
}
