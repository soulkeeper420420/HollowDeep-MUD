#include "wilderness_crafts.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
    hd_provision_state s,t;char legacy[65],wire[65];size_t i;
    hd_provision_init(&s);assert(hd_provision_encode(&s,legacy)&&legacy[1]=='1');
    assert(hd_provision_decode(legacy,&t)&&!t.gather_wait);
    assert(hd_provision_gather(&s)&&s.gather_wait==180&&!hd_provision_gather(&s));
    assert(hd_provision_encode(&s,wire)&&wire[1]=='2'&&hd_provision_decode(wire,&t)&&t.gather_wait==180);
    wire[1]='1';assert(!hd_provision_decode(wire,&t));wire[1]='2';wire[63]='1';assert(!hd_provision_decode(wire,&t));
    assert(hd_provision_pack(&s)&&s.gather_wait==180);
    assert(hd_provision_advance(&s,60)&&s.gather_wait==120);
    assert(hd_provision_consume(&s,HD_PROVISION_FOOD,900)&&s.gather_wait==120);
    assert(hd_provision_advance(&s,120)&&!s.gather_wait);
    assert(hd_provision_encode(&s,wire)&&wire[1]=='1'&&hd_provision_decode(wire,&t)&&!t.gather_wait);
    assert(hd_craft_site(8920)==HD_FISH_SITE&&hd_craft_site(8924)==(HD_BERRY_SITE|HD_HERB_SITE));
    assert(!hd_craft_site(50)&&!hd_craft_site(9999)&&hd_craft_site(1005)==HD_COOK_SITE);
    assert(!hd_forage_kind("rawfish")&&!hd_craft_recipe_for("water")&&!hd_craft_recipe_for(NULL));
    for(i=0;i<sizeof hd_craft_recipes/sizeof hd_craft_recipes[0];++i) {
        const hd_craft_recipe *r=&hd_craft_recipes[i];
        const hd_provision_item *a=hd_provision_item_for_key(r->one),*b=hd_provision_item_for_key(r->two),*o=hd_provision_item_for_key(r->result);
        assert(a&&b&&o&&o!=a&&o!=b&&!o->gold&&o->seconds&&hd_craft_recipe_for(r->key)==r);
        assert(a->weight+b->weight>=o->weight);
    }
    puts("HOLLOWDEEP_WILDERNESS_CRAFTS_POLICY_OK");return 0;
}
