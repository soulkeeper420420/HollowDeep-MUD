#include "policy.h"
#include <limits.h>
#include <string.h>

static unsigned duration(enum hd_decay_kind kind)
{
    if (kind == HD_MONSTER_CORPSE) return HD_CORPSE_IDLE_SECONDS;
    if (kind == HD_MONSTER_LOOT) return HD_MONSTER_LOOT_SECONDS;
    return 0;
}

static int active(const struct hd_decay_timer *t, uint64_t id)
{
    return t && id && t->generation == id && t->state == HD_DECAY_ACTIVE;
}

int hd_decay_start(struct hd_decay_timer *t, uint64_t id, enum hd_decay_kind kind, uint64_t now)
{
    unsigned seconds = duration(kind);
    if (!t || !id || !seconds || t->state != HD_DECAY_EMPTY ||
        now > UINT64_MAX - seconds) return 0;
    t->generation = id;
    t->kind = kind;
    t->observed = now;
    t->deadline = now + seconds;
    t->state = HD_DECAY_ACTIVE;
    return 1;
}

int hd_decay_touch(struct hd_decay_timer *t, uint64_t id, uint64_t now)
{
    if (!active(t, id) || t->kind != HD_MONSTER_CORPSE || now < t->observed ||
        now >= t->deadline || now > UINT64_MAX - HD_CORPSE_IDLE_SECONDS) return 0;
    t->observed = now;
    t->deadline = now + HD_CORPSE_IDLE_SECONDS;
    return 1;
}

static enum hd_decay_action claim(struct hd_decay_timer *t, uint64_t id,
                                 uint64_t now, int manual)
{
    if (!active(t, id) || now < t->observed) return HD_DECAY_NOT_DUE;
    t->observed = now;
    if (manual && t->kind != HD_MONSTER_CORPSE) return HD_DECAY_NOT_DUE;
    if (!manual && now < t->deadline) return HD_DECAY_NOT_DUE;
    t->state = HD_DECAY_CLAIMED;
    return t->kind == HD_MONSTER_CORPSE ? HD_RELEASE_CORPSE : HD_REMOVE_LOOT;
}

enum hd_decay_action hd_decay_poll(struct hd_decay_timer *t, uint64_t id, uint64_t now)
{
    return claim(t, id, now, 0);
}

enum hd_decay_action hd_decay_manual_loot(struct hd_decay_timer *t, uint64_t id, uint64_t now)
{
    return claim(t, id, now, 1);
}

int hd_decay_finish(struct hd_decay_timer *t, uint64_t id, enum hd_decay_outcome outcome)
{
    if (!t || !id || t->generation != id || t->state != HD_DECAY_CLAIMED) return 0;
    if (outcome == HD_DECAY_COMMITTED) t->state = HD_DECAY_RETIRED;
    else if (outcome == HD_DECAY_UNCHANGED) t->state = HD_DECAY_ACTIVE;
    else if (outcome == HD_DECAY_UNCERTAIN) t->state = HD_DECAY_BLOCKED;
    else return 0;
    return 1;
}

int hd_decay_cancel(struct hd_decay_timer *t, uint64_t id)
{
    if (!active(t, id)) return 0;
    t->state = HD_DECAY_RETIRED;
    return 1;
}

int hd_deity_catalog_valid(const struct hd_deity_entry *entries, size_t count, unsigned max_id)
{
    size_t i, j;
    if (!entries || !count || !max_id || count > max_id) return 0;
    for (i = 0; i < count; i++) {
        if (!entries[i].id || entries[i].id > max_id || !entries[i].name ||
            !entries[i].name[0] || entries[i].assignable > 1 ||
            entries[i].sacrifice_enabled > 1) return 0;
        for (j = 0; j < i; j++)
            if (entries[i].id == entries[j].id ||
                !strcmp(entries[i].name, entries[j].name)) return 0;
    }
    return 1;
}

size_t hd_deity_assignable_ids(const struct hd_deity_entry *entries, size_t count, unsigned max_id,
                              unsigned *ids, size_t capacity)
{
    size_t i, n = 0;
    if (!hd_deity_catalog_valid(entries, count, max_id) || (!ids && capacity)) return 0;
    for (i = 0; i < count; i++) if (entries[i].assignable) {
        if (n < capacity) ids[n] = entries[i].id;
        n++;
    }
    return n;
}

static const struct hd_deity_entry *find(const struct hd_deity_entry *entries, size_t count, unsigned id)
{
    size_t i;
    for (i = 0; i < count; i++) if (entries[i].id == id) return &entries[i];
    return NULL;
}

size_t hd_deity_sacrifice_gaps(const struct hd_deity_entry *entries, size_t count, unsigned max_id)
{
    size_t i, gaps = 0;
    if (!hd_deity_catalog_valid(entries, count, max_id)) return SIZE_MAX;
    for (i = 0; i < count; i++)
        if (entries[i].assignable && !entries[i].sacrifice_enabled) gaps++;
    return gaps;
}

int hd_deity_assignment_ok(const struct hd_deity_entry *entries, size_t count, unsigned max_id,
                           unsigned id, int staff_authorized, int target_verified)
{
    const struct hd_deity_entry *entry;
    if (!staff_authorized || !target_verified ||
        !hd_deity_catalog_valid(entries, count, max_id)) return 0;
    if (!id) return 1; /* proposed clear value; verify native ID-zero semantics before wiring */
    entry = find(entries, count, id);
    return entry && entry->assignable;
}

int hd_deity_sacrifice_ok(const struct hd_deity_entry *entries, size_t count, unsigned max_id,
                          unsigned assigned_id, int assignment_verified,
                          int same_room_eligible_corpse, int corpse_claimed)
{
    const struct hd_deity_entry *entry;
    if (!assigned_id || !assignment_verified || !same_room_eligible_corpse ||
        corpse_claimed || !hd_deity_catalog_valid(entries, count, max_id)) return 0;
    entry = find(entries, count, assigned_id);
    return entry && entry->sacrifice_enabled;
}
