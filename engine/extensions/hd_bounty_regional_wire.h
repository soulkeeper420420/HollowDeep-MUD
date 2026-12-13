#ifndef HD_BOUNTY_REGIONAL_WIRE_H
#define HD_BOUNTY_REGIONAL_WIRE_H
#include <stddef.h>
#include <stdint.h>
#include "hd_bounty_regional.h"

#define HD_REGIONAL_WIRE_LENGTH 64U
#define HD_REGIONAL_MAGIC UINT32_C(0x48445247)
#define HD_REGIONAL_VERSION UINT32_C(1)

/* Pure codec only. The caller must supply the separately audited receipt
 * identity and global reputation from the same locked player snapshot.
 * Format: magic, version, three counters, three reserved zero words.
 * NULL with length zero means an absent (legacy) receipt, not corruption.
 */
static inline int hd_regional_totals_valid(
    const struct hd_bounty_regional *state, uint32_t global)
{
    uint64_t sum;
    if (!state) return 0;
    sum = (uint64_t)state->earned[0] + state->earned[1] + state->earned[2];
    return sum <= global;
}

static inline int hd_regional_encode(
    const struct hd_bounty_regional *state, uint32_t global,
    char *out, size_t capacity)
{
    static const char hex[] = "0123456789abcdef";
    uint32_t words[8] = {HD_REGIONAL_MAGIC, HD_REGIONAL_VERSION,0,0,0,0,0,0};
    unsigned i, j;
    if (!out || capacity < HD_REGIONAL_WIRE_LENGTH + 1U ||
        !hd_regional_totals_valid(state, global)) return 0;
    for (i = 0; i < HD_REGION_COUNT; ++i) words[2U+i] = state->earned[i];
    for (i = 0; i < 8U; ++i)
        for (j = 0; j < 8U; ++j)
            out[i*8U+j] = hex[(words[i] >> ((7U-j)*4U)) & 15U];
    out[HD_REGIONAL_WIRE_LENGTH] = '\0';
    return 1;
}

static inline int hd_regional_decode(
    const char *wire, size_t length, uint32_t global,
    struct hd_bounty_regional *out)
{
    struct hd_bounty_regional state = {{0,0,0}};
    uint32_t words[8] = {0};
    unsigned i, digit;
    if (!out) return 0;
    if (!wire && !length) { *out = state; return 1; }
    if (!wire || length != HD_REGIONAL_WIRE_LENGTH) return 0;
    for (i = 0; i < length; ++i) {
        unsigned char c = (unsigned char)wire[i];
        if (c >= '0' && c <= '9') digit = (unsigned)(c-'0');
        else if (c >= 'a' && c <= 'f') digit = (unsigned)(c-'a'+10);
        else return 0;
        words[i/8U] = (words[i/8U] << 4U) | digit;
    }
    if (words[0] != HD_REGIONAL_MAGIC || words[1] != HD_REGIONAL_VERSION ||
        words[5] || words[6] || words[7]) return 0;
    for (i = 0; i < HD_REGION_COUNT; ++i) state.earned[i] = words[2U+i];
    if (!hd_regional_totals_valid(&state, global)) return 0;
    *out = state;
    return 1;
}
#endif
