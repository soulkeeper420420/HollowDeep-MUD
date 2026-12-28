#ifndef HD_PROVISION_CLOCK_H
#define HD_PROVISION_CLOCK_H
#include "provisions.h"
/* Ephemeral per-authenticated-session monotonic clock. The epoch is NEVER
 * persisted or reused across login, disconnect, takeover, or engine restart. */
typedef struct hd_provision_clock {
    uint64_t committed_at,pending_at;
    unsigned active,pending;
} hd_provision_clock;
void hd_provision_clock_start(hd_provision_clock *,uint64_t monotonic_seconds);
void hd_provision_clock_stop(hd_provision_clock *);
/* Returns 60..300 chargeable seconds, 0 for not due, -1 for inactive,
 * pending transaction or invalid/discontinuous clock. Pauses on jumps.
 * Prepare does not advance the committed clock. */
int hd_provision_clock_prepare(hd_provision_clock *,uint64_t monotonic_seconds);
/* 1 = verified snapshot, 0 = definitively pre-commit failure,
 * -1 = uncertain save (stop this session's provision clock). */
int hd_provision_clock_resolve(hd_provision_clock *,int outcome);
#endif
