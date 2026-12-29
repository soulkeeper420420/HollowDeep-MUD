#include "region_loot.h"
int hd_regional_loot_valid(const hd_regional_loot_rule *r){
    if(!r||!r->rule_id||!r->item_id||!r->chance_permyriad||r->chance_permyriad>10000u||
       (r->kind!=HD_PERMANENT&&r->kind!=HD_APEX)||r->signature>1)return 0;
    return !r->signature||(r->kind==HD_APEX&&r->chance_permyriad<=50u);
}
uint32_t hd_regional_loot_select(const hd_regional_loot_rule *r,uint32_t roll){
    return hd_regional_loot_valid(r)&&roll>=1&&roll<=r->chance_permyriad?r->item_id:0;
}
