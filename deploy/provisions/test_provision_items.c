#include "provision_items.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
    size_t i,j;unsigned food=0,water=0;
    hd_provision_state s,n;
    for(i=0;i<HD_PROVISION_ITEM_COUNT;++i) {
        const hd_provision_item *p=&hd_provision_items[i];
        assert(strlen(p->key)<20&&strlen(p->name)<80&&strlen(p->description)<80);
        assert(p->gold>0&&p->gold<60&&p->weight>0&&p->weight<=2);
        assert(hd_provision_amount_allowed(p->seconds));
        assert(hd_provision_item_for_key(p->key)==p);
        for(j=i+1;j<HD_PROVISION_ITEM_COUNT;++j) {
            assert(strcmp(p->key,hd_provision_items[j].key));
            assert(strcmp(p->name,hd_provision_items[j].name));
        }
        hd_provision_init(&s); s.food=s.water=0; n=s;
        assert(hd_provision_consume(&n,p->kind,p->seconds));
        assert(n.revision==s.revision+1);
        if(p->kind==HD_PROVISION_FOOD){++food;assert(n.food==p->seconds&&!n.water);}
        else {++water;assert(n.water==p->seconds&&!n.food);}
        hd_provision_init(&n);assert(!hd_provision_consume(&n,p->kind,p->seconds));
    }
    assert(food==4&&water==4);
    assert(!hd_provision_item_for_key(NULL)&&!hd_provision_item_for_key("unknown"));
    assert(!hd_provision_amount_allowed(1)&&!hd_provision_amount_allowed(7200));
    puts("HOLLOWDEEP_MERCHANT_PROVISION_ITEMS_OK");return 0;
}
