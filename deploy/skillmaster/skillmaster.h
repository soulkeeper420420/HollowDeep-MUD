#ifndef HD_SKILLMASTER_H
#define HD_SKILLMASTER_H

#include <stdint.h>
#include <stddef.h>

/* Proposed portable policy only. No native save or command is wired here. */
#define HDSM_LEVEL_CAP 60u
#define HDSM_MAX_LIVES 1000000u
#define HDSM_DARKVISION_LEVEL 5u
#define HDSM_DARKVISION_COST 3u
#define HDSM_DARKVISION_GOLD 30000u
#define HDSM_DARKVISION_FLAG 1u
#define HDSM_WIRE_SIZE 16u

enum hdsm_result {
    HDSM_OK = 0, HDSM_INVALID, HDSM_UNVERIFIED, HDSM_STALE,
    HDSM_NOT_PLAYER, HDSM_NOT_TRAINER, HDSM_IN_COMBAT, HDSM_INNATE,
    HDSM_ALREADY_LEARNED, HDSM_LEVEL_REQUIRED, HDSM_POINTS_REQUIRED,
    HDSM_GOLD_REQUIRED
};

typedef struct {
    uint32_t life;
    uint32_t highest_level;
    uint32_t learned;
} hdsm_ledger;

typedef struct {
    /* Adapter must obtain each field from current, independently verified
     * native player state, never from a request body or command argument. */
    uint32_t life, level;
    int64_t gold;
    int verified, ordinary_player, at_trainer, fighting, innate_darkvision;
} hdsm_context;

typedef struct {
    hdsm_ledger ledger;
    hdsm_context context;
} hdsm_quote;

typedef struct {
    hdsm_ledger ledger;
    int64_t gold;
} hdsm_purchase;

/* No output is populated on failure. No function writes native state. */
int hdsm_validate(const hdsm_ledger *ledger);
int hdsm_points(const hdsm_ledger *ledger, uint32_t *points);
int hdsm_initialize(int verified, uint32_t life, uint32_t current_level,
                    hdsm_ledger *out);
int hdsm_after_training(const hdsm_ledger *old, int verified,
                        uint32_t life, uint32_t before, uint32_t after,
                        hdsm_ledger *out);
int hdsm_after_remort(const hdsm_ledger *old, int verified,
                      uint32_t old_life, uint32_t old_level,
                      uint32_t new_life, uint32_t new_level, hdsm_ledger *out);
int hdsm_encode(const hdsm_ledger *ledger, uint8_t *wire, size_t n);
int hdsm_decode(const uint8_t *wire, size_t n, hdsm_ledger *out);
int hdsm_quote_darkvision(const hdsm_ledger *ledger, const hdsm_context *ctx,
                         hdsm_quote *out);
/* Quote must be server-owned and validated against one-use authorization by
 * the private adapter; the result must be saved atomically with the player
 * and ledger, under the same lock/CAS, BEFORE announcing success. */
int hdsm_stage_darkvision(const hdsm_ledger *ledger, const hdsm_context *ctx,
                         const hdsm_quote *quote, hdsm_purchase *out);
/* This is ONLY whether the learned skill can contribute sight in darkness.
 * The native adapter must retain every other visibility/access gate. */
int hdsm_learned_darkvision(const hdsm_ledger *ledger, int blind);

#endif
