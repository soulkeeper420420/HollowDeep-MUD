#include "region_loot.h"
#include <assert.h>
#include <stdio.h>
int main(void){
    hd_regional_loot_rule r={1,11,25,HD_APEX,1};
    unsigned i,n=0;
    for(i=1;i<=10000;i++)n+=hd_regional_loot_select(&r,i)!=0;
    assert(n==25);r.chance_permyriad=35;n=0;
    for(i=1;i<=10000;i++)n+=hd_regional_loot_select(&r,i)!=0;
    assert(n==35&&hd_regional_loot_select(&r,0)==0&&hd_regional_loot_select(&r,10001)==0);
    r.chance_permyriad=51;assert(!hd_regional_loot_valid(&r));
    r.chance_permyriad=25;r.kind=HD_PERMANENT;assert(!hd_regional_loot_valid(&r));
    r.signature=0;r.chance_permyriad=2500;n=0;
    for(i=1;i<=10000;i++)n+=hd_regional_loot_select(&r,i)!=0;
    assert(n==2500);r.item_id=0;assert(!hd_regional_loot_valid(&r));
    r.item_id=11;r.signature=2;assert(!hd_regional_loot_valid(&r));
    puts("exact 25/35 permyriad signature and 2500 materials, malformed rules rejected");
}
