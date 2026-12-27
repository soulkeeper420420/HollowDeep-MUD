#include "policy.h"
#include "pantheon.h"
#include <assert.h>
#include <stdio.h>

static void timers(void)
{
    struct hd_decay_timer corpse = {0}, loot = {0}, picked = {0}, manual = {0};
    struct hd_decay_timer uncertain = {0}, wrapped = {0};
    assert(!hd_decay_start(&wrapped, 0, HD_MONSTER_CORPSE, 0));
    assert(!hd_decay_start(&wrapped, 1, HD_DECAY_NONE, 0));
    assert(!hd_decay_start(&wrapped, 1, HD_MONSTER_LOOT, UINT64_MAX - 299));
    assert(hd_decay_start(&corpse, 10, HD_MONSTER_CORPSE, 100));
    assert(!hd_decay_start(&corpse, 11, HD_MONSTER_CORPSE, 100));
    assert(hd_decay_poll(&corpse, 10, 159) == HD_DECAY_NOT_DUE);
    assert(hd_decay_poll(&corpse, 11, 160) == HD_DECAY_NOT_DUE);
    assert(!hd_decay_touch(&corpse, 10, 158)); /* backward clock */
    assert(hd_decay_poll(&corpse, 10, 160) == HD_RELEASE_CORPSE);
    assert(hd_decay_manual_loot(&corpse, 10, 160) == HD_DECAY_NOT_DUE);
    assert(!hd_decay_cancel(&corpse, 10));
    assert(hd_decay_finish(&corpse, 10, HD_DECAY_COMMITTED));
    assert(hd_decay_poll(&corpse, 10, 161) == HD_DECAY_NOT_DUE);
    assert(hd_decay_start(&loot, 20, HD_MONSTER_LOOT, 160)); /* actual release time */
    assert(!hd_decay_touch(&loot, 20, 200));
    assert(hd_decay_poll(&loot, 20, 459) == HD_DECAY_NOT_DUE);
    assert(hd_decay_poll(&loot, 20, 460) == HD_REMOVE_LOOT);
    assert(hd_decay_finish(&loot, 20, HD_DECAY_UNCHANGED));
    assert(hd_decay_poll(&loot, 20, 461) == HD_REMOVE_LOOT);
    assert(hd_decay_finish(&loot, 20, HD_DECAY_COMMITTED));
    assert(hd_decay_poll(&loot, 20, 462) == HD_DECAY_NOT_DUE);
    assert(hd_decay_start(&picked, 21, HD_MONSTER_LOOT, 160));
    assert(hd_decay_cancel(&picked, 21));
    assert(hd_decay_poll(&picked, 21, 460) == HD_DECAY_NOT_DUE);
    assert(hd_decay_start(&manual, 30, HD_MONSTER_CORPSE, 0));
    assert(hd_decay_touch(&manual, 30, 30));
    assert(hd_decay_poll(&manual, 30, 89) == HD_DECAY_NOT_DUE);
    assert(!hd_decay_touch(&manual, 30, 90));
    assert(hd_decay_manual_loot(&manual, 30, 90) == HD_RELEASE_CORPSE);
    assert(hd_decay_poll(&manual, 30, 90) == HD_DECAY_NOT_DUE);
    assert(hd_decay_finish(&manual, 30, HD_DECAY_COMMITTED));
    assert(hd_decay_start(&uncertain, 40, HD_MONSTER_CORPSE, 0));
    assert(hd_decay_manual_loot(&uncertain, 40, 20) == HD_RELEASE_CORPSE);
    assert(hd_decay_finish(&uncertain, 40, HD_DECAY_UNCERTAIN));
    assert(hd_decay_poll(&uncertain, 40, 90) == HD_DECAY_NOT_DUE);
    assert(!hd_decay_cancel(&uncertain, 40));
    assert(!hd_decay_finish(&uncertain, 40, HD_DECAY_COMMITTED));
}

/* Synthetic fixture only: real native transfer still needs host replay. */
static void mock_release_and_pickup(void)
{
    struct hd_decay_timer corpse = {0}, gold = {0}, rare = {0}, protected_item = {0};
    unsigned corpse_gold = 42, ground_gold = 0, corpse_item = 17, ground_item = 0;
    unsigned player_item = 0, original_protected_item = 99, release_count = 0;
    assert(hd_decay_start(&corpse, 100, HD_MONSTER_CORPSE, 10));
    if (hd_decay_poll(&corpse, 100, 70) == HD_RELEASE_CORPSE) {
        ground_gold = corpse_gold; corpse_gold = 0;
        ground_item = corpse_item; corpse_item = 0;
        assert(hd_decay_start(&gold, 101, HD_MONSTER_LOOT, 70));
        assert(hd_decay_start(&rare, 102, HD_MONSTER_LOOT, 70));
        release_count++;
        assert(hd_decay_finish(&corpse, 100, HD_DECAY_COMMITTED));
    }
    assert(release_count == 1 && ground_gold == 42 && ground_item == 17);
    assert(hd_decay_manual_loot(&corpse, 100, 70) == HD_DECAY_NOT_DUE);
    player_item = ground_item; ground_item = 0;
    assert(hd_decay_cancel(&rare, 102));
    assert(hd_decay_poll(&gold, 101, 369) == HD_DECAY_NOT_DUE && ground_gold == 42);
    if (hd_decay_poll(&gold, 101, 370) == HD_REMOVE_LOOT) {
        ground_gold = 0;
        assert(hd_decay_finish(&gold, 101, HD_DECAY_COMMITTED));
    }
    assert(!ground_gold && player_item == 17 && original_protected_item == 99);
    assert(hd_decay_poll(&rare, 102, 370) == HD_DECAY_NOT_DUE);
    assert(hd_decay_poll(&protected_item, 200, 370) == HD_DECAY_NOT_DUE);
}

static void deities(void)
{
    /* Synthetic names/IDs, not HollowDeep's private registry. */
    struct hd_deity_entry registry[] = {{1, "Fixture One", 1, 1},
                                       {3, "Fixture Three", 0, 1},
                                       {16, "Fixture Last", 1, 0}};
    unsigned ids[3] = {0};
    assert(hd_deity_catalog_valid(registry, 3, 16));
    assert(hd_deity_sacrifice_gaps(registry, 3, 16) == 1);
    assert(hd_deity_assignable_ids(registry, 3, 16, ids, 3) == 2);
    assert(ids[0] == 1 && ids[1] == 16 && ids[2] == 0);
    assert(hd_deity_assignable_ids(registry, 3, 16, NULL, 0) == 2);
    assert(!hd_deity_assignment_ok(registry, 3, 16, 1, 0, 1));
    assert(!hd_deity_assignment_ok(registry, 3, 16, 1, 1, 0));
    assert(hd_deity_assignment_ok(registry, 3, 16, 0, 1, 1));
    assert(hd_deity_assignment_ok(registry, 3, 16, 1, 1, 1));
    assert(!hd_deity_assignment_ok(registry, 3, 16, 3, 1, 1));
    assert(hd_deity_assignment_ok(registry, 3, 16, 16, 1, 1));
    assert(!hd_deity_assignment_ok(registry, 3, 16, 17, 1, 1));
    assert(!hd_deity_sacrifice_ok(registry, 3, 16, 0, 1, 1, 0));
    assert(!hd_deity_sacrifice_ok(registry, 3, 16, 1, 0, 1, 0));
    assert(!hd_deity_sacrifice_ok(registry, 3, 16, 1, 1, 0, 0));
    assert(!hd_deity_sacrifice_ok(registry, 3, 16, 1, 1, 1, 1));
    assert(hd_deity_sacrifice_ok(registry, 3, 16, 1, 1, 1, 0));
    assert(hd_deity_sacrifice_ok(registry, 3, 16, 3, 1, 1, 0));
    assert(!hd_deity_sacrifice_ok(registry, 3, 16, 16, 1, 1, 0));
    registry[2].sacrifice_enabled = 1;
    assert(hd_deity_sacrifice_gaps(registry, 3, 16) == 0);
    assert(hd_deity_sacrifice_ok(registry, 3, 16, 16, 1, 1, 0));
    registry[1].id = 1;
    assert(!hd_deity_catalog_valid(registry, 3, 16));
    assert(hd_deity_sacrifice_gaps(registry, 3, 16) == SIZE_MAX);
    assert(!hd_deity_sacrifice_ok(registry, 3, 16, 1, 1, 1, 0));
}
/* Public canonical lore mapping is checked alongside the native policy.
 * Every named slot preserves its original assignment ID and supports sacrifice. */
#define ENTRY(id,name,domain) {id,name,1,1},
static const struct hd_deity_entry named[HD_PANTHEON_COUNT]={HD_PANTHEON_ENTRIES(ENTRY)};
#undef ENTRY
static void named_pantheon(void)
{
    unsigned ids[HD_PANTHEON_COUNT], i;
    assert(hd_deity_catalog_valid(named,HD_PANTHEON_COUNT,HD_PANTHEON_COUNT));
    assert(hd_deity_sacrifice_gaps(named,HD_PANTHEON_COUNT,HD_PANTHEON_COUNT)==0);
    assert(hd_deity_assignable_ids(named,HD_PANTHEON_COUNT,HD_PANTHEON_COUNT,ids,HD_PANTHEON_COUNT)==HD_PANTHEON_COUNT);
    for(i=0;i<HD_PANTHEON_COUNT;i++){
        assert(ids[i]==i+1);
        assert(hd_deity_assignment_ok(named,HD_PANTHEON_COUNT,HD_PANTHEON_COUNT,i+1,1,1));
        assert(hd_deity_sacrifice_ok(named,HD_PANTHEON_COUNT,HD_PANTHEON_COUNT,i+1,1,1,0));
    }
}
int main(void) { timers(); mock_release_and_pickup(); deities(); named_pantheon(); puts("PASS: corpse/ground timers, single action claims, uncertain recovery, deity catalog and sacrifice eligibility"); return 0; }

