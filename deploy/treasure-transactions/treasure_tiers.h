#ifndef HD_TREASURE_TIERS_H
#define HD_TREASURE_TIERS_H
#include <stddef.h>
/* Proposed test tuning ONLY. No item templates, production maps or real
 * currency grants are enabled by this policy. Draw values must be derived
 * from a trusted, immutable issued-hunt manifest and not the command input. */
enum hd_tier {HD_TIER_COMMON,HD_TIER_UNCOMMON,HD_TIER_RARE,HD_TIER_EPIC,HD_TIER_LEGENDARY,HD_TIER_COUNT};
enum hd_loot_kind {HD_LOOT_GOLD_ONLY,HD_LOOT_MATERIAL,HD_LOOT_EQUIPMENT,HD_LOOT_UNIQUE,HD_LOOT_COUNT};
typedef struct hd_tier_profile {
    const char *name;
    unsigned min_level,max_level,guardians,gold_min,gold_max;
    unsigned weight[HD_LOOT_COUNT]; /* one optional loot selection, 10,000 basis points */
} hd_tier_profile;
typedef struct hd_tier_reward {
    unsigned gold;
    enum hd_loot_kind kind;
} hd_tier_reward;
static const hd_tier_profile hd_tiers[HD_TIER_COUNT]={
    {"Common",1,5,1,25,75,{5500,4000,495,5}},
    {"Uncommon",6,10,2,75,175,{4900,4200,890,10}},
    {"Rare",11,15,3,175,350,{3900,4500,1580,20}},
    {"Epic",16,20,4,350,650,{3000,4500,2465,35}},
    {"Legendary",21,25,5,650,1000,{2000,4000,3950,50}}
};
static int hd_tier_valid(const hd_tier_profile *p) {
    unsigned i,total=0;
    if(!p||!p->name||p->min_level<1||p->min_level>p->max_level||p->max_level>25||
        p->guardians<1||p->guardians>5||p->gold_min<1||p->gold_min>p->gold_max||p->gold_max>1000||
        p->weight[HD_LOOT_UNIQUE]>50)return 0;
    for(i=0;i<HD_LOOT_COUNT;++i){if(p->weight[i]>10000U)return 0;total+=p->weight[i];}
    return total==10000U;
}
static int hd_tier_select(enum hd_tier tier,unsigned gold_index,unsigned loot_basis_points,hd_tier_reward *out) {
    const hd_tier_profile *p;
    hd_tier_reward result;
    unsigned i,remaining;
    if((unsigned)tier>=HD_TIER_COUNT||!out||loot_basis_points>=10000U)return 0;
    p=&hd_tiers[tier];
    if(!hd_tier_valid(p)||gold_index>p->gold_max-p->gold_min)return 0;
    result.gold=p->gold_min+gold_index;
    remaining=loot_basis_points;
    for(i=0;i<HD_LOOT_COUNT;++i) {
        if(remaining<p->weight[i]) {result.kind=(enum hd_loot_kind)i;*out=result;return 1;}
        remaining-=p->weight[i];
    }
    return 0;
}
#endif
