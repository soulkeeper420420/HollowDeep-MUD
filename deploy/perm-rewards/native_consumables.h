#ifndef HD_PERM_NATIVE_CONSUMABLES_H
#define HD_PERM_NATIVE_CONSUMABLES_H
#include "native_types.h"

/* Public native preview. No item template, command, hook, or flag assigned.
 * These callbacks are trusted engine adapters; never supplied by a client.
 * The engine must hold its normal world lock for the whole call. */
enum hd_perm_consumable { HD_CONSUMABLE_OTHER, HD_CONSUMABLE_CANDY, HD_CONSUMABLE_FIREWORK, HD_CONSUMABLE_INVALID };
enum hd_perm_use_result { HD_REWARD_NOT_HANDLED, HD_REWARD_REFUSED, HD_REWARD_USED };
#define HD_CANDY_HP 40
typedef enum hd_perm_consumable (*hd_reward_classify)(const object *, void *);
typedef int (*hd_reward_eligible)(const creature *, enum hd_perm_consumable, int actor, void *);
/* Consume the exact ordinary single-use item, atomically and once.
 * Return 1 only if it was removed; on failure leave it intact.
 * Do not modify room/member state, invoke commands, or release the lock.
 * The item pointer may be freed on success. */
typedef int (*hd_reward_consume)(creature *, object *, void *);
enum hd_perm_use_result hd_perm_use_consumable(creature *, object *, int exact_no_target,
    hd_reward_classify, hd_reward_eligible, hd_reward_consume, void *);
#endif
