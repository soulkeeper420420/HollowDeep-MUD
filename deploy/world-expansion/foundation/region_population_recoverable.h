#ifndef HD_REGION_POPULATION_RECOVERABLE_H
#define HD_REGION_POPULATION_RECOVERABLE_H
#include "region_population.h"
#include "region_receipt.h"
/* Reward-bearing fixed/apex scheduler only. Native host owns serialized
 * attachment and exact durable never-published attempt evidence. The capture
 * callback may read an existing native certificate, but may not invent it
 * from a missing creature, a power-loss assumption or client input. */
typedef struct {
    void *ctx;
    int (*capture)(void *,const hd_noattach_certificate *,unsigned char evidence[32]);
    hd_noattach_authority authority;
} hd_population_cancel_host;
enum hd_population_result hd_population_recoverable_tick(
    const hd_population_binding *,hd_population_state *,const hd_population_host *,
    const hd_death_authority *,const hd_population_cancel_host *,int dir,int enabled,uint64_t now);
#endif
