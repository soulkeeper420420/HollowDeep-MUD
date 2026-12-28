#include "native_catalog.h"
#include <string.h>
typedef struct {
    const char *name,*key0,*key1,*description;
    int type,wear,ndice,sdice,pdice,adj,armor,weight,charges;
    unsigned classes;
} spec;
#define CLASS(c) (1u<<(c))
#define MARTIAL (CLASS(FIGHTER)|CLASS(BARBARIAN)|CLASS(PALADIN)|CLASS(RANGER))
static const spec catalog[HD_CATALOG_COUNT]={
    {"Aetherwake Blade","blade","aetherwake","A luminous blade drawn from a fleeting rift.",
      SHARP,WIELD,6,6,8,5,0,4,180,MARTIAL},
    {"Wyrmglass Bulwark","bulwark","wyrmglass","A translucent shield that glows with ancient warding.",
      ARMOR,SHIELD,0,0,0,0,25,3,180,MARTIAL|CLASS(CLERIC)},
    {"Stormglass Oracle","oracle","stormglass","A stormglass staff humming with dormant power.",
      BLUNT,WIELD,4,8,6,4,0,3,180,CLASS(MAGE)|CLASS(CLERIC)|CLASS(BARD)},
    {"candy cane","candy","cane","A striped candy cane shimmering with restorative magic.",
      MISC,0,0,0,0,0,0,1,1,0},
    {"festival firework","firework","festival","An enchanted paper star that bursts into harmless lights.",
      MISC,0,0,0,0,0,0,1,1,0}
};
int hd_perm_catalog_object(enum hd_perm_catalog_kind kind,object *out)
{
    const spec *s;
    int c;
    if(!out)return 0;
    memset(out,0,sizeof *out);
    if((unsigned)kind>=HD_CATALOG_COUNT)return 0;
    s=&catalog[kind];
    strcpy(out->name,s->name);
    strcpy(out->key[0],s->key0);strcpy(out->key[1],s->key1);
    strcpy(out->description,s->description);
    out->type=(char)s->type;out->wearflag=(char)s->wear;
    out->ndice=(short)s->ndice;out->sdice=(short)s->sdice;out->pdice=(short)s->pdice;
    out->adjustment=(char)s->adj;out->armor=(char)s->armor;
    out->weight=(short)s->weight;out->shotscur=out->shotsmax=(short)s->charges;
    if(s->classes){
        F_SET(out,ONOFIX);F_SET(out,OCLSEL);
        for(c=ASSASSIN;c<=MONK;c++)if(s->classes&CLASS(c))F_SET(out,OCLSEL+c);
    }
    /* No IDs, special field, magicpower, random enchants, item value, or
     * persistent identity bits are guessed. Trusted issuance separately
     * attaches metadata and enforces all policy/lease gates. */
    return 1;
}
