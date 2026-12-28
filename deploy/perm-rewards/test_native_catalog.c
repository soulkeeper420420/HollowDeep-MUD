#include "native_catalog.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern void compute_ac(creature *);
extern void compute_thaco(creature *);
static unsigned checks;
#define CHECK(x) do { ++checks; if (!(x)) { fprintf(stderr,"check %u line %d: %s\n",checks,__LINE__,#x); exit(1); } } while(0)
static int lo(object *o){return o->ndice+o->pdice;}
static int hi(object *o){return o->ndice*o->sdice+o->pdice;}
int main(void)
{
    object items[HD_CATALOG_COUNT], ordinary={0},bad;
    creature p={0};
    int i,c,base_ac,base_thaco;
    for(i=0;i<HD_CATALOG_COUNT;i++){
        object *o=&items[i];
        CHECK(hd_perm_catalog_object((enum hd_perm_catalog_kind)i,o));
        CHECK(o->name[0]&&o->key[0][0]&&o->key[1][0]&&!o->key[2][0]);
        CHECK(o->value==0 && o->magicpower==0 && o->special==0 && !o->questnum);
        CHECK(!o->first_obj&&!o->parent_obj&&!o->parent_crt&&!o->parent_rom);
        CHECK(!F_ISSET(o,OPERMT)&&!F_ISSET(o,OPERM2)&&!F_ISSET(o,OUSEFL)&&!F_ISSET(o,ORENCH)&&!F_ISSET(o,OALCRT));
        CHECK(o->shotsmax==o->shotscur&&o->shotscur==(i<3?180:1));
        CHECK(!!F_ISSET(o,ONOFIX)==(i<3));CHECK(!!F_ISSET(o,OCLSEL)==(i<3));
        if(i<3){
            for(c=ASSASSIN;c<=MONK;c++){
                int martial=c==FIGHTER||c==BARBARIAN||c==PALADIN||c==RANGER;
                int allowed=i==0?martial:i==1?(martial||c==CLERIC):(c==MAGE||c==CLERIC||c==BARD);
                CHECK(!!F_ISSET(o,OCLSEL+c)==allowed);
            }
        }else CHECK(o->type==MISC&&!o->wearflag&&!o->armor&&!o->ndice&&!o->sdice&&!o->pdice);
    }
    CHECK(items[0].type==SHARP&&items[0].wearflag==WIELD&&lo(&items[0])==14&&hi(&items[0])==44&&items[0].adjustment==5);
    CHECK(items[1].type==ARMOR&&items[1].wearflag==SHIELD&&items[1].armor==25);
    CHECK(items[2].type==BLUNT&&items[2].wearflag==WIELD&&lo(&items[2])==10&&hi(&items[2])==38&&items[2].adjustment==4);
    memset(&bad,255,sizeof bad);CHECK(!hd_perm_catalog_object((enum hd_perm_catalog_kind)99,&bad));CHECK(!bad.name[0]&&!bad.parent_crt);
    CHECK(!hd_perm_catalog_object(HD_CATALOG_BLADE,NULL));
    /* Actual public native derived-stat functions: compare standard
     * shield/weapon vs temporary gear and verify removal restores baseline. */
    p.type=PLAYER;p.class=FIGHTER;p.level=10;p.dexterity=p.strength=10;
    compute_ac(&p);base_ac=p.armor;
    compute_thaco(&p);base_thaco=p.thaco;
    p.ready[SHIELD-1]=&items[1];compute_ac(&p);CHECK(p.armor==base_ac-25);
    p.ready[SHIELD-1]=NULL;compute_ac(&p);CHECK(p.armor==base_ac);
    ordinary.type=SHARP;
    p.ready[WIELD-1]=&ordinary;compute_thaco(&p);base_thaco=p.thaco;
    p.ready[WIELD-1]=&items[0];compute_thaco(&p);CHECK(p.thaco==base_thaco-5);
    p.ready[WIELD-1]=&ordinary;compute_thaco(&p);CHECK(p.thaco==base_thaco);
    p.class=MAGE;ordinary.type=BLUNT;
    p.ready[WIELD-1]=&ordinary;compute_thaco(&p);base_thaco=p.thaco;
    p.ready[WIELD-1]=&items[2];compute_thaco(&p);CHECK(p.thaco==base_thaco-4);
    p.ready[WIELD-1]=&ordinary;compute_thaco(&p);CHECK(p.thaco==base_thaco);
    printf("%u native reward template checks passed\n",checks);
    return 0;
}
