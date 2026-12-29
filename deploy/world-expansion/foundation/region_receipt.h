#ifndef HD_REGION_RECEIPT_H
#define HD_REGION_RECEIPT_H
#include <stdint.h>
#include <stddef.h>
#include "region_clock_store.h"
/* Private coordinator, not a reward issuer or native save codec. The host must
 * stage canonical outcomes without making them visible, fence affected actors,
 * and supply read-only proof from the actual atomic save/corpse authority. */
#define HD_DEATH_RECIPIENTS_MAX 32u
#define HD_DEATH_DIGEST_BYTES 32u
#define HD_DEATH_ACTOR_BYTES 16u
#define HD_DEATH_PLAN_ID_BYTES 32u
/* Stable, non-reusable actor identity supplied by the native authority; never
 * accept a client-supplied identity, display name, or pointer as an identity. */
typedef struct {
    unsigned char actor[HD_DEATH_ACTOR_BYTES];
    unsigned char before[HD_DEATH_DIGEST_BYTES],after[HD_DEATH_DIGEST_BYTES];
    uint64_t xp,gold; /* Canonical per-recipient deltas, not a second payout. */
} hd_death_recipient;
typedef struct {
    uint32_t rule_id,template_id,room_id;
    uint64_t generation,due;
    unsigned char plan_id[HD_DEATH_PLAN_ID_BYTES]; /* unique immutable event identity */
    unsigned char corpse[HD_DEATH_DIGEST_BYTES]; /* complete canonical disposition, including no-drop */
    size_t count;
    hd_death_recipient recipients[HD_DEATH_RECIPIENTS_MAX]; /* strictly sorted actor IDs */
} hd_death_plan;
/* Positive proof is only valid when the exact actor digest and event identity
 * were committed INSIDE its authoritative player save, or corpse disposition
 * was committed INSIDE its authoritative escrow/transfer ledger. A flag, log,
 * in-memory object, completed command or digest of a separate receipt is not proof.
 * PROOF_ABSENT is not permission to pay; recovery must stay fenced. */
enum hd_death_proof { HD_DEATH_PROOF_EXACT=1, HD_DEATH_PROOF_ABSENT=0,
    HD_DEATH_PROOF_CONFLICT=-1, HD_DEATH_PROOF_UNCERTAIN=-2 };
typedef struct {
    void *ctx;
    int (*player)(void *,const hd_death_plan *,const hd_death_recipient *);
    int (*corpse)(void *,const hd_death_plan *);
    int (*absent)(void *,const hd_death_plan *); /* authoritative native absence */
} hd_death_authority;
enum hd_death_result { HD_DEATH_OK=0, HD_DEATH_BLOCKED=1, HD_DEATH_IO=2,
    HD_DEATH_CORRUPT=3, HD_DEATH_UNCERTAIN=4, HD_DEATH_EXISTS=5,
    HD_DEATH_NOT_READY=6, HD_DEATH_CONFLICT=7 };
int hd_death_plan_valid(const hd_death_plan *);
/* Must run under native single-world-owner serialization, after clock PENDING
 * and before ANY externally visible reward. OK authorizes creation of this
 * manifest only; it does not authorize delivery. EXISTS (even exact) NEVER
 * authorizes reroll/reward. Failed/uncertain results keep the native fence. */
int hd_death_plan_prepare(int dirfd,const hd_death_plan *);
int hd_death_plan_read(int dirfd,uint32_t rule_id,uint64_t generation,hd_death_plan *);
/* Exact pending generation, immutable plan, all authoritative receipts AND
 * authoritative absence required. No receipt is created or claimed here.
 * On success, only the original due is preserved; no second payout and no
 * automated recovery of uncertain events. Host must keep serialization held
 * throughout, and callbacks must be read-only and non-reentrant. */
int hd_death_plan_confirm(int dirfd,uint32_t rule_id,uint64_t generation,const hd_death_authority *);
/* Reward-bearing population MUST use this instead of a bare hd_clock_claim.
 * Generation zero is an explicitly commissioned initial claim. Every later
 * WAIT generation must have its exact manifest and all durable proof, even
 * if a previous confirm returned uncertain after replacing the clock file.
 * Missing/cancelled generations remain blocked in this legacy entry point.
 * Use the separate no-attachment-aware entry point below where commissioned.
 * Native snapshot/cap/absence preflight and
 * single-owner serialization must still surround this call. */
int hd_death_guarded_claim(int dirfd,uint32_t rule_id,uint64_t now,
    const hd_death_authority *,hd_clock_entry *);
/* A failed attachment is NOT a death or a signature miss. The native authority
 * must prove the exact generation never became visible/attached and never
 * executed XP, gold, loot, corpse or terminal callbacks. Snapshot absence
 * alone after a restart cannot prove this. No client-supplied evidence. */
typedef struct {
    uint32_t rule_id,template_id,room_id,retry_seconds;
    uint64_t generation,observed_at;
    unsigned char evidence[32]; /* immutable native attempt evidence digest */
} hd_noattach_certificate;
typedef struct {
    void *ctx;
    int (*never_attached)(void *,const hd_noattach_certificate *);
} hd_noattach_authority;
/* Create exact certificate before clearing ACTIVE, under native single-owner
 * serialization. Existing exact certificate can complete previously interrupted
 * cancellation only after fresh authoritative proof; preserve original due.
 * Partial/uncertain attachment stays fenced, never treated as a no-drop kill. */
int hd_noattach_cancel(int dirfd,const hd_noattach_certificate *,const hd_noattach_authority *);
int hd_noattach_read(int dirfd,uint32_t rule_id,uint64_t generation,hd_noattach_certificate *);
/* Recheck either real death receipts OR exact no-attachment certificate/proof,
 * never both. No death/loot callbacks are invoked for a certified failure.
 * Native host must use this for reward-bearing rules with cancellation support. */
int hd_death_guarded_claim_recoverable(int dirfd,uint32_t rule_id,uint64_t now,
    const hd_death_authority *,const hd_noattach_authority *,hd_clock_entry *);
#endif
