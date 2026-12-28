#ifndef HD_PERM_NATIVE_COMMISSION_H
#define HD_PERM_NATIVE_COMMISSION_H
#include "native_origin.h"

/* Non-issuing native commissioning bridge. One realm runtime, engine thread
 * only. No item factory, random draw from gameplay RNG, file IO, command,
 * or persisted data. All hooks are opt-in at compile time. */
typedef void (*hd_perm_native_die_fn)(creature *,creature *);
typedef struct {
    hd_perm_origin_id origin;
    const creature *actor;
} hd_perm_commission_scope;
typedef struct {
    uint64_t registered, ambiguous, refused, terminal, eligible, duplicate, retired;
} hd_perm_commission_counts;
typedef struct {
    hd_perm_origin_registry origins;
    hd_perm_commission_scope scope;
    hd_perm_commission_counts counts;
} hd_perm_commission;
int hd_perm_commission_init(hd_perm_commission *,hd_perm_origin_record *,unsigned);
int hd_perm_commission_register(hd_perm_commission *,const room *,const creature *,int slot,int template_id);
void hd_perm_commission_combat(hd_perm_commission *,creature *,creature *,hd_perm_native_die_fn);
int hd_perm_commission_claim(hd_perm_commission *,const creature *,const creature *,int credited);
void hd_perm_commission_retire(hd_perm_commission *,const creature *);

/* Engine hook entry points. The first trusted spawn initializes a zeroed
 * registry in this process; no mid-realm reset and no exported activation
 * switch. Explicit source transforms invoke these only in a test build. */
void hd_perm_commission_native_spawn(const room *,const creature *,int,int);
void hd_perm_commission_native_combat(creature *,creature *,hd_perm_native_die_fn);
void hd_perm_commission_native_terminal(const creature *,const creature *,int credited);
void hd_perm_commission_native_free(const creature *);
#ifdef HD_PERM_COMMISSION_TRACE
/* Test-only aggregate counters. No player names, room identity or private
 * information emitted. The compile option must never be in a live build. */
hd_perm_commission_counts hd_perm_commission_native_counts(void);
#endif
#endif
