#include "treasure_tiers.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
    unsigned observed[HD_LOOT_COUNT],t,r,i;
    hd_tier_reward reward,before;
    for(t=0;t<HD_TIER_COUNT;++t) {
        const hd_tier_profile *p=&hd_tiers[t];
        assert(hd_tier_valid(p));
        if(t) {
            assert(p->min_level==hd_tiers[t-1].max_level+1);
            assert(p->gold_min>=hd_tiers[t-1].gold_max);
            assert(p->guardians>=hd_tiers[t-1].guardians);
            assert(p->weight[HD_LOOT_UNIQUE]>=hd_tiers[t-1].weight[HD_LOOT_UNIQUE]);
        }
        for(i=0;i<HD_LOOT_COUNT;++i)observed[i]=0;
        for(r=0;r<10000;++r) {
            assert(hd_tier_select((enum hd_tier)t,0,r,&reward)&&reward.gold==p->gold_min);
            ++observed[reward.kind];
        }
        for(i=0;i<HD_LOOT_COUNT;++i)assert(observed[i]==p->weight[i]);
        assert(hd_tier_select((enum hd_tier)t,p->gold_max-p->gold_min,9999,&reward)&&reward.gold==p->gold_max&&reward.kind==HD_LOOT_UNIQUE);
        before=reward;assert(!hd_tier_select((enum hd_tier)t,p->gold_max-p->gold_min+1,0,&reward)&&reward.gold==before.gold&&reward.kind==before.kind);
        assert(!hd_tier_select((enum hd_tier)t,0,10000,&reward)&&reward.gold==before.gold&&reward.kind==before.kind);
        printf("%s: gold %u-%u, guardians %u, unique %u/10000\n",p->name,p->gold_min,p->gold_max,p->guardians,observed[HD_LOOT_UNIQUE]);
    }
    assert(!hd_tier_select((enum hd_tier)-1,0,0,&reward));
    assert(!hd_tier_select(HD_TIER_COUNT,0,0,&reward));
    puts("TREASURE_TIER_WEIGHT_TESTS_OK");return 0;
}
