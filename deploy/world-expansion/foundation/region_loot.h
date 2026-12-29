#ifndef HD_REGION_LOOT_H
#define HD_REGION_LOOT_H
#include <stdint.h>
#include "region_spawn.h"
/* A pure selection policy. Caller must have the exact durable PENDING
 * generation and call only once from the canonical native lethal path.
 * No RNG, allocation, save, or receipt authority is supplied here. */
typedef struct {
    uint32_t rule_id, item_id;
    uint16_t chance_permyriad;
    uint8_t kind, signature;
} hd_regional_loot_rule;
int hd_regional_loot_valid(const hd_regional_loot_rule *rule);
uint32_t hd_regional_loot_select(const hd_regional_loot_rule *rule,uint32_t roll);
#endif
