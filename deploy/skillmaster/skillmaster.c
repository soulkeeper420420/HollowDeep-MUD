#include "skillmaster.h"
#include <limits.h>
#include <string.h>

static uint32_t earned(const hdsm_ledger *s)
{
    return s->life * (HDSM_LEVEL_CAP - 1u) + s->highest_level - 1u;
}

static uint32_t spent(const hdsm_ledger *s)
{
    return s->learned & HDSM_DARKVISION_FLAG ? HDSM_DARKVISION_COST : 0u;
}

int hdsm_validate(const hdsm_ledger *s)
{
    if (!s || s->life > HDSM_MAX_LIVES || s->highest_level < 1u ||
        s->highest_level > HDSM_LEVEL_CAP ||
        (s->learned & ~HDSM_DARKVISION_FLAG) ||
        ((s->learned & HDSM_DARKVISION_FLAG) && s->life == 0u &&
         s->highest_level < HDSM_DARKVISION_LEVEL)) return HDSM_INVALID;
    return earned(s) < spent(s) ? HDSM_INVALID : HDSM_OK;
}

int hdsm_points(const hdsm_ledger *s, uint32_t *points)
{
    if (!points || hdsm_validate(s) != HDSM_OK) return HDSM_INVALID;
    *points = earned(s) - spent(s);
    return HDSM_OK;
}

int hdsm_initialize(int verified, uint32_t life, uint32_t level, hdsm_ledger *out)
{
    hdsm_ledger candidate = {life, level, 0u};
    if (!out || hdsm_validate(&candidate) != HDSM_OK) return HDSM_INVALID;
    if (verified != 1) return HDSM_UNVERIFIED;
    *out = candidate;
    return HDSM_OK;
}

int hdsm_after_training(const hdsm_ledger *old, int verified,
                        uint32_t life, uint32_t before, uint32_t after,
                        hdsm_ledger *out)
{
    hdsm_ledger next;
    if (!out || hdsm_validate(old) != HDSM_OK || before < 1u ||
        before >= HDSM_LEVEL_CAP || after != before + 1u) return HDSM_INVALID;
    if (verified != 1) return HDSM_UNVERIFIED;
    if (life != old->life || before > old->highest_level) return HDSM_STALE;
    next = *old;
    if (after > next.highest_level) next.highest_level = after;
    *out = next;
    return HDSM_OK;
}

int hdsm_after_remort(const hdsm_ledger *old, int verified,
                      uint32_t old_life, uint32_t old_level,
                      uint32_t new_life, uint32_t new_level, hdsm_ledger *out)
{
    hdsm_ledger next;
    if (!out || hdsm_validate(old) != HDSM_OK || old_life >= HDSM_MAX_LIVES ||
        old_level != HDSM_LEVEL_CAP || new_life != old_life + 1u ||
        new_level != 1u) return HDSM_INVALID;
    if (verified != 1) return HDSM_UNVERIFIED;
    if (old_life != old->life || old->highest_level != HDSM_LEVEL_CAP)
        return HDSM_STALE;
    next = *old;
    next.life = new_life;
    next.highest_level = new_level;
    *out = next;
    return HDSM_OK;
}

static void put32(uint8_t *s, uint32_t x)
{
    unsigned i;
    for (i = 0u; i < 4u; ++i) s[i] = (uint8_t)(x >> (8u * i));
}
static uint32_t get32(const uint8_t *s)
{
    unsigned i;
    uint32_t x = 0u;
    for (i = 0u; i < 4u; ++i) x |= (uint32_t)s[i] << (8u * i);
    return x;
}

int hdsm_encode(const hdsm_ledger *s, uint8_t *wire, size_t n)
{
    uint8_t candidate[HDSM_WIRE_SIZE] = {'H','D','S','M',1,0,0,0};
    if (!wire || n != HDSM_WIRE_SIZE || hdsm_validate(s) != HDSM_OK)
        return HDSM_INVALID;
    put32(candidate + 8, s->life);
    candidate[12] = (uint8_t)s->highest_level;
    candidate[13] = (uint8_t)s->learned;
    memcpy(wire, candidate, sizeof candidate);
    return HDSM_OK;
}

int hdsm_decode(const uint8_t *wire, size_t n, hdsm_ledger *out)
{
    hdsm_ledger next;
    if (!wire || !out || n != HDSM_WIRE_SIZE ||
        memcmp(wire, "HDSM", 4) || wire[4] != 1u ||
        wire[5] || wire[6] || wire[7] || wire[14] || wire[15])
        return HDSM_INVALID;
    next.life = get32(wire + 8);
    next.highest_level = wire[12];
    next.learned = wire[13];
    if (hdsm_validate(&next) != HDSM_OK) return HDSM_INVALID;
    *out = next;
    return HDSM_OK;
}

static int bit(int x) { return x == 0 || x == 1; }
static int context_valid(const hdsm_context *c)
{
    return c && c->life <= HDSM_MAX_LIVES && c->level >= 1u &&
        c->level <= HDSM_LEVEL_CAP && c->gold >= 0 && c->gold <= INT32_MAX &&
        bit(c->verified) && bit(c->ordinary_player) && bit(c->at_trainer) &&
        bit(c->fighting) && bit(c->innate_darkvision);
}
static int same_ledger(const hdsm_ledger *a, const hdsm_ledger *b)
{
    return a->life == b->life && a->highest_level == b->highest_level &&
        a->learned == b->learned;
}
static int same_context(const hdsm_context *a, const hdsm_context *b)
{
    return a->life == b->life && a->level == b->level && a->gold == b->gold &&
        a->verified == b->verified && a->ordinary_player == b->ordinary_player &&
        a->at_trainer == b->at_trainer && a->fighting == b->fighting &&
        a->innate_darkvision == b->innate_darkvision;
}

static int eligibility(const hdsm_ledger *s, const hdsm_context *c)
{
    uint32_t points;
    if (hdsm_points(s, &points) != HDSM_OK || !context_valid(c))
        return HDSM_INVALID;
    if (!c->verified) return HDSM_UNVERIFIED;
    if (c->life != s->life || c->level > s->highest_level) return HDSM_STALE;
    if (!c->ordinary_player) return HDSM_NOT_PLAYER;
    if (!c->at_trainer) return HDSM_NOT_TRAINER;
    if (c->fighting) return HDSM_IN_COMBAT;
    if (s->learned & HDSM_DARKVISION_FLAG) return HDSM_ALREADY_LEARNED;
    if (c->innate_darkvision) return HDSM_INNATE;
    if (c->level < HDSM_DARKVISION_LEVEL) return HDSM_LEVEL_REQUIRED;
    if (points < HDSM_DARKVISION_COST) return HDSM_POINTS_REQUIRED;
    if (c->gold < HDSM_DARKVISION_GOLD) return HDSM_GOLD_REQUIRED;
    return HDSM_OK;
}

int hdsm_quote_darkvision(const hdsm_ledger *s, const hdsm_context *c,
                         hdsm_quote *out)
{
    int status = eligibility(s, c);
    hdsm_quote q;
    if (!out) return HDSM_INVALID;
    if (status != HDSM_OK) return status;
    q.ledger = *s;
    q.context = *c;
    *out = q;
    return HDSM_OK;
}

int hdsm_stage_darkvision(const hdsm_ledger *s, const hdsm_context *c,
                         const hdsm_quote *quote, hdsm_purchase *out)
{
    int status = eligibility(s, c);
    hdsm_purchase next;
    if (!out || !quote) return HDSM_INVALID;
    if (status != HDSM_OK) return status;
    if (!same_ledger(s, &quote->ledger) || !same_context(c, &quote->context))
        return HDSM_STALE;
    next.ledger = *s;
    next.ledger.learned |= HDSM_DARKVISION_FLAG;
    next.gold = c->gold - HDSM_DARKVISION_GOLD;
    if (hdsm_validate(&next.ledger) != HDSM_OK) return HDSM_INVALID;
    *out = next;
    return HDSM_OK;
}

int hdsm_learned_darkvision(const hdsm_ledger *s, int blind)
{
    return blind == 0 && hdsm_validate(s) == HDSM_OK &&
        (s->learned & HDSM_DARKVISION_FLAG) != 0u;
}
