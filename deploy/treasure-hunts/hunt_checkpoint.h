#ifndef HD_HUNT_CHECKPOINT_H
#define HD_HUNT_CHECKPOINT_H
#include <stddef.h>
#include <stdint.h>
#include "hdtr4_core.h"

/* One reserved, mutable CAS entry; old HDTR4 readers preserve it verbatim.
 * This is an encoded state, not a manifest SHA. Ordinary claim APIs must
 * reserve this identity. No other receipt can be modified by this API. */
#define HD_HUNT_CLAIM_ID "8bb06cf17f6476f871809c4d424cd291"
#define HD_HUNT_WINDOW_SECONDS UINT64_C(21600)
#define HD_HUNT_CATALOG_HEX 28U
#define HD_HUNT_ACTIVE 1U
#define HD_HUNT_PAID 2U
#define HD_HUNT_ABANDONED 3U
#define HD_HUNT_LEGACY 0U
#define HD_HUNT_SURVEY 1U
typedef struct hd_hunt {
    uint64_t window;
    unsigned site,tier,progress,gold,item,status;
    char catalog[HD_HUNT_CATALOG_HEX+1U];
    unsigned mode; /* zero = deployed v1; one = physical wilderness survey */
} hd_hunt;

int hd_hunt_encode(const hd_hunt *,char out[65]);
int hd_hunt_decode(const char *,hd_hunt *);
/* True only for a legal issue, one credited guardian, completed payout,
 * or voluntary abandonment. Survey issues never expire and cannot be rerolled. */
int hd_hunt_transition(const hd_hunt *,const hd_hunt *);
int hd_hunt_get(const hdtr4_book *,char out[65]);
/* 0 committed to in-memory book, 1 exact already, -1 conflict/invalid/full.
 * Caller holds the native save writer lock. Expected "" means absent. */
int hd_hunt_cas(hdtr4_book *,const char *expected,const char *next);
unsigned hd_hunt_tier_for_level(unsigned);
#endif
