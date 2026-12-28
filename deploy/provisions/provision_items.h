#ifndef HD_PROVISION_ITEMS_H
#define HD_PROVISION_ITEMS_H
#include "provisions.h"
#include <stddef.h>
#include <string.h>
typedef struct hd_provision_item {
    const char *key,*name,*description;
    enum hd_provision_kind kind;
    unsigned seconds,gold,weight;
} hd_provision_item;
#define HD_PROVISION_ITEM(key,name,description,kind,seconds,gold,weight) {key,name,description,kind,seconds,gold,weight},
static const hd_provision_item hd_provision_items[]={
#include "provision_items.def"
#include "craft_items.def"
};
#undef HD_PROVISION_ITEM
#define HD_PROVISION_ITEM_COUNT (sizeof hd_provision_items/sizeof hd_provision_items[0])
static inline const hd_provision_item *hd_provision_item_for_key(const char *key) {
    size_t i;if(!key)return NULL;
    for(i=0;i<HD_PROVISION_ITEM_COUNT;++i)if(!strcmp(key,hd_provision_items[i].key))return &hd_provision_items[i];
    return NULL;
}
/* Only audited food/water sizes and non-currency item values. */
static inline int hd_provision_amount_allowed(unsigned n) {
    return n==900U||n==1800U||n==2700U||n==3600U;
}
#endif
