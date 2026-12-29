#ifndef HD_REGION_CLOCK_STORE_H
#define HD_REGION_CLOCK_STORE_H
#include <stddef.h>
#include <stdint.h>
/* A private, trusted region directory FD is supplied by the host. No direct
 * access to player saves, native room files, or runtime objects. */
enum hd_clock_status { HD_CLOCK_OK=0, HD_CLOCK_BLOCKED=1, HD_CLOCK_IO=2, HD_CLOCK_CORRUPT=3, HD_CLOCK_UNCERTAIN=4 };
enum hd_clock_state { HD_CLOCK_WAIT=1, HD_CLOCK_ACTIVE=2, HD_CLOCK_DEATH_PENDING=3 };
typedef struct {
    uint32_t rule_id;
    uint64_t generation, due;
    unsigned state;
} hd_clock_entry;
/* Commissioning only; never initializes over a missing/corrupt runtime ledger. */
int hd_clock_commission(int dirfd,const uint32_t *ids,size_t count,uint64_t now);
int hd_clock_read(int dirfd,uint32_t rule_id,hd_clock_entry *out);
/* Commit ACTIVE first. A crash leaves ACTIVE, which blocks duplicate spawns
 * until authoritative recovery verifies either a living creature or its absence. */
int hd_clock_claim(int dirfd,uint32_t rule_id,uint64_t now,hd_clock_entry *out);
/* Caller MUST have authoritative proof no creature exists for generation.
 * Release to WAIT after a bounded retry delay. A stale generation fails. */
int hd_clock_cancel_absent(int dirfd,uint32_t rule_id,uint64_t generation,uint64_t now,uint32_t retry_seconds);
/* Legacy timer-only death completion. Do not use for new reward-bearing
 * regional events: use the explicit prepare/confirm protocol below. On any
 * failure or uncertain success, do not publish a reward. Native host must
 * retain its death/reward recovery state and reconcile, not retry blindly. */
int hd_clock_death(int dirfd,uint32_t rule_id,uint64_t generation,uint64_t now,uint32_t interval_seconds);
/* Persist exact generation and death-to-respawn due time before any reward
 * delivery. Returns OK only once; PENDING blocks claims even after restart.
 * A failed/uncertain result MUST NOT authorize reward delivery. */
int hd_clock_death_prepare(int dirfd,uint32_t rule_id,uint64_t generation,
                           uint64_t now,uint32_t interval_seconds);
/* A trusted host must first verify its canonical exact-generation durable
 * receipt AND native creature absence. This clock API is not proof of either.
 * Confirmation preserves the original due time; no rerolls or clock reset. */
int hd_clock_death_confirm(int dirfd,uint32_t rule_id,uint64_t generation,uint64_t due);
#endif
