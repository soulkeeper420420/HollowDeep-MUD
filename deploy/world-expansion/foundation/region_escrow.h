#ifndef HD_REGION_ESCROW_H
#define HD_REGION_ESCROW_H
#include "region_receipt.h"
/* Bounded, immutable canonical corpse DISPOSITION payload. Not custody,
 * materialization, a reward receipt, or delivery authority. Native host must
 * serialize all operations and use the trusted native SHA-256 implementation.
 * No client input, pointers, native paths, or display names are accepted. */
#define HD_ESCROW_PAYLOAD_MAX 65536u
typedef void (*hd_escrow_hash)(const unsigned char *,size_t,unsigned char [32]);
/* A deliberate no-drop is a NONEMPTY canonical disposition, not a missing file.
 * Exact stored plan & PENDING generation required. Success only stores bytes.
 * EXISTS and UNCERTAIN never authorize payout, creation, pickup or a reroll. */
int hd_escrow_prepare(int dir,uint32_t rule,uint64_t generation,
    const unsigned char *payload,size_t n,hd_escrow_hash hash);
/* Durable generation payload readback, including settled prior manifests.
 * Caller supplies the canonical plan already validated by the coordinating
 * authority (including from proof callbacks); never reenter the receipt lock.
 * Exact identity, bytes and SHA-256 bound to that immutable death plan.
 * Output and length unchanged on failure. Re-establish directory fsync before
 * trusting a visible record. Does not establish native object custody. */
int hd_escrow_read(int dir,const hd_death_plan *canonical,
    unsigned char *out,size_t cap,size_t *used,hd_escrow_hash hash);
#endif
