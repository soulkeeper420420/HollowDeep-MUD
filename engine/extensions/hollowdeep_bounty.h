#ifndef HOLLOWDEEP_BOUNTY_H
#define HOLLOWDEEP_BOUNTY_H

#include <stdint.h>
#include "hd_bounty_regional.h"
#define HD_REGIONAL_ID "ffffffffffffffffffffffffffffff8f"
#include "hd_home_store.h"

#define HD_BOUNTY_CONTRACTS 9U
#define HD_BOUNTY_HISTORY 5U
#define HD_BOUNTY_RECEIPTS 4U
#define HD_BOUNTY_PROGRESS_MAX 255U
#define HD_BOUNTY_DAY_MAX (2147483647UL / 86400UL + 1UL)
#define HD_BOUNTY_WEEK_MAX ((2147483647UL / 86400UL + 3UL) / 7UL + 1UL)
#define HD_BOUNTY_RECEIPT_0 "ffffffffffffffffffffffffffffff8b"
#define HD_BOUNTY_RECEIPT_1 "ffffffffffffffffffffffffffffff8c"
#define HD_BOUNTY_RECEIPT_2 "ffffffffffffffffffffffffffffff8d"
#define HD_BOUNTY_RECEIPT_3 "ffffffffffffffffffffffffffffff8e"
#define HD_BOUNTY_REWARD_LIMIT 2147483647L

/* No fields are added to the serialized legacy creature. Four bounded,
 * reserved receipts contain this record inside its atomic player snapshot.
 * Contract IDs are stable, one-based catalogue IDs. Cycle zero means never;
 * runtime uses UTC day/week + 1, and history_day always uses UTC day + 1.
 */
struct hd_bounty_record {
    uint32_t revision;
    uint32_t active_id;
    uint32_t active_cycle;
    uint32_t progress;
    uint32_t last_claim[HD_BOUNTY_CONTRACTS];
    uint32_t completed;
    uint32_t reputation;
    uint32_t history_id[HD_BOUNTY_HISTORY];
    uint32_t history_day[HD_BOUNTY_HISTORY];
    uint32_t history_count;
    /* Companion receipt, never serialized into legacy v1 words. */
    struct hd_bounty_regional local;
    uint32_t redeemed;
};

struct hd_service_reward { const char *key, *name; unsigned room, points; };
/* Stable bit positions, paired by issuing board. */
static inline const struct hd_service_reward *hd_service_catalog(void)
{
    static const struct hd_service_reward items[6] = {
        {"lantern", "Brownhaven Lantern Cloak", 2, 10},
        {"havenring", "Brownhaven Watch Ring", 2, 20},
        {"saltwatch", "Oceancrest Saltwatch Mantle", 1000, 10},
        {"tidering", "Oceancrest Tide Ring", 1000, 20},
        {"trailguard", "Kista Trailguard Cloak", 2002, 10},
        {"ridgering", "Kista Ridge Ring", 2002, 20}
    };
    return items;
}

struct creature;
struct cmd;
struct room;

int hd_bounty(struct creature *player, struct cmd *command);
void hd_bounty_room_notice(struct creature *player);
void hd_bounty_kill(struct creature *player, struct creature *monster);
void hd_bounty_monster_origin(struct creature *monster, int template_id);
void hd_bounty_monster_forget(struct creature *monster);
void hd_bounty_restore_room(struct room *location);
void hd_bounty_fence(struct creature *player);
int hd_bounty_reload(struct creature *player);

/* 1 = valid, 0 = invalid. All-zero state is the valid uninitialized record.
 * This structural validator does not infer rotation or eligibility from time.
 */
int hd_bounty_record_valid(const struct hd_bounty_record *record);

/* Boolean read: 1 on a valid existing saved player, 0 on failure. A player
 * without any bounty receipts reads as all zeros. Partial/corrupt receipts
 * fail closed. Output is untouched on failure; no file is ever created.
 */
int hd_bounty_read(const char *name, struct hd_bounty_record *out);

/* Compare the entire expected state under the native player-directory lock.
 * next->revision must equal expected->revision; the store increments it once.
 * Exact positive gold/XP awards and the claim receipt publish together.
 * Unrelated receipts, life/remort data, homes and inventory are preserved.
 *
 * Returns HD_HOME_OK, FAILURE, UNCERTAIN or CONFLICT. Live gold/XP change only
 * on OK. UNCERTAIN/CONFLICT require the caller's no-save reconnect fence.
 * Neither record argument is mutated. The caller re-reads before another
 * mutation. A zero award is allowed for accept, progress or abandonment.
 */
int hd_bounty_update(struct creature *player,
                     const struct hd_bounty_record *expected,
                     const struct hd_bounty_record *next,
                     long gold, long xp);

#endif
