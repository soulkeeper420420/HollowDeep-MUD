/* Included by the native player store after its bounded record helpers.
 * A new life replaces the existing life counter and native character in one
 * atomic save. All other receipts and the pet-roster trailer are retained.
 */
#ifndef HD74_PRIVATE_NATIVE
#error "Remort transactions require the native atomic character store"
#endif
#ifndef HD_PET_STORE_PLAYTEST
#error "Remort requires the reviewed companion receipt decoders"
#endif
#if !defined(HD79_BREATH_STORE_PLAYTEST) || !defined(HD79_AD_FOUR_STORE_PLAYTEST) || \
    !defined(HD79_AD_ACTION_CAS_PLAYTEST) || !defined(HD79_AD_PLAYER_ACTION_PLAYTEST)
#error "Remort requires the reviewed complete mount and placement receipt decoders"
#endif
#include "hd_remort_store.h"
#include "hd74_xp.h"
#include <limits.h>
#include <stdio.h>
#if HD_REMORT_LEVEL != HD74_LEVEL_CAP
#error "Remort eligibility must match the reviewed native level cap"
#endif

static int hd_remort_life_entry(const hd_receipt_set *set)
{
    size_t i;
    int found = -1;
    if (!set || set->count > HD_RECEIPT_MAX) return -2;
    for (i = 0; i < set->count; ++i) {
        const char *id = set->entries[i].claim_id;
        if (!strcmp(id, life_id)) {
            if (found != -1) return -2;
            found = (int)i;
        }
    }
    return found;
}

static int hd_remort_companion_status(const hd_receipt_set *set)
{
    size_t i;
    if (set->roster_size) {
        hd_pet_roster roster;
        if (hd_roster_decode(set->roster, set->roster_size, &roster) ||
                roster.count > HD_ROSTER_CAP) return -1;
        for (i = 0; i < roster.count; ++i)
            if (roster.pets[i].hpcur) return HD_REMORT_BLOCK_COMPANION;
    }
    for (i = 0; i < set->count; ++i) {
        const hd_receipt_entry *entry = &set->entries[i];
        if (!strcmp(entry->claim_id, pet_id)) {
            hd_pet_state pet;
            if (pet_decode(entry->manifest_sha256, &pet)) return -1;
            if (pet.hpcur) return HD_REMORT_BLOCK_COMPANION;
        } else if (!strcmp(entry->claim_id, conjure_id)) {
            hd_conjure_state pet;
            if (cj_decode(entry->manifest_sha256, &pet)) return -1;
            if (pet.active) return HD_REMORT_BLOCK_COMPANION;
        }
    }
    return HD_REMORT_BLOCK_NONE;
}

static int hd_remort_mount_status(const hd_receipt_set *set)
{
    hd_breath_record breath;
    hd79_mount_roster roster;
    hd79_mount_presence presence;
    hd79_ad_death_receipt death;
    char pending[65];
    unsigned id;
    int breath_entry = hd_breath_entry(set);
    int spawn_entry = hd79_mount_find(set, HD79_AD_SPAWN_JOURNAL_ID);
    int mounts = hd79_mount_find(set, hd79_mount_a_id) >= 0 ||
        hd79_mount_find(set, hd79_mount_b_id) >= 0 ||
        hd79_mount_find(set, HD79_MOUNT_PRESENCE_ID) >= 0 ||
        hd79_mount_find(set, HD79_AD_DEATH_RECEIPT_ID) >= 0;
    if (breath_entry >= 0 && hd_breath_record_decode(
            set->entries[breath_entry].manifest_sha256, &breath)) return -1;
    if (!mounts && spawn_entry < 0) return HD_REMORT_BLOCK_NONE;
    if (breath_entry < 0) return -1;
    if (!mounts)
        return hd79_ad_spawn_idle_in(set) ? HD_REMORT_BLOCK_NONE : -1;
    if (hd79_ad_four_snapshot(set, breath.epoch, &roster, &presence, &death) != 0 ||
            roster.count > HD79_MOUNT_MAX_OWNED)
        return -1;
    if (!hd79_ad_spawn_idle_in(set)) {
        if (spawn_entry < 0) return -1;
        for (id = 1; id <= roster.count; ++id)
            if (hd79_ad_spawn_wire(&roster, &presence, id, pending) == 0 &&
                    !strcmp(set->entries[spawn_entry].manifest_sha256, pending))
                return HD_REMORT_BLOCK_TRANSITION;
        return -1;
    }
    if (roster.active_id || presence.active_id) return HD_REMORT_BLOCK_MOUNT;
    for (id = 1; id <= roster.count; ++id) {
        int alive = hd79_ad_death_action_eligible(&roster, &death, id);
        if (alive < 0) return -1;
        /* The next life starts in town. Living mounts must be safely stabled;
         * their ownership, location and permanent death history are retained. */
        if (alive && !roster.entries[id - 1].stabled) return HD_REMORT_BLOCK_MOUNT;
    }
    return HD_REMORT_BLOCK_NONE;
}

static int hd_remort_receipt_status(const hd_receipt_set *set,
                                    hd_remort_record *status, int *life_entry)
{
    size_t i;
    int entry = hd_remort_life_entry(set), count, blocked;
    if (entry < -1) return -1;
    *life_entry = entry;
    if (entry == -1) {
        status->remorts = -1;
        status->blocked = HD_REMORT_BLOCK_UNVERIFIED;
        return 0;
    }
    count = life_remorts(set);
    if (count < 0) return -1;
    status->remorts = count;
    status->blocked = HD_REMORT_BLOCK_NONE;
    for (i = 0; i < set->count; ++i) {
        const char *id = set->entries[i].claim_id;
        /* These archetypes use the Mage core class. Retaining their identity
         * while changing core class needs a separate reviewed migration. */
        if (!strcmp(id, "ffffffffffffffffffffffffffffff75") ||
                !strcmp(id, "ffffffffffffffffffffffffffffff78")) {
            status->blocked = HD_REMORT_BLOCK_ARCHETYPE;
            return 0;
        }
    }
    blocked = hd_remort_companion_status(set);
    if (blocked < 0) return -1;
    if (blocked == HD_REMORT_BLOCK_NONE) blocked = hd_remort_mount_status(set);
    if (blocked < 0) return -1;
    status->blocked = blocked;
    return 0;
}

int hd_store_remort_read(const char *name, hd_remort_record *out)
{
    unsigned char *raw;
    hd_receipt_set receipts;
    hd_remort_record status;
    size_t size = 0, native = 0;
    int entry, result = HD_STORE_FAILURE;
    if (!out || !valid_name(name)) return result;
    raw = malloc(HD_RAW_CAPACITY);
    if (!raw) return result;
    if (read_record(name, raw, &size, &native, &receipts) == 0 &&
            native >= sizeof(creature) &&
            hd_remort_receipt_status(&receipts, &status, &entry) == 0) {
        *out = status;
        result = HD_STORE_OK;
    }
    free(raw);
    return result;
}

int hd_store_remort(const char *name, const creature *live,
                    const hd_remort_choice *choice, int expected_remorts,
                    creature *staged_out)
{
    creature staged;
    const creature *saved;
    unsigned char *raw = NULL, *packed = NULL;
    hd_receipt_set receipts;
    hd_remort_record status;
    size_t old_size = 0, old_native = 0, next_native = 0, total = 0;
    int lock_fd = -1, entry, count, slot, length, result = HD_STORE_FAILURE;

    if (!live || !choice || !staged_out || live == staged_out ||
            !valid_name(name) || !native_name(live->name, name) ||
            live->type != PLAYER || (unsigned char)live->level != HD74_LEVEL_CAP ||
            (unsigned char)live->class < ASSASSIN ||
            (unsigned char)live->class > MONK || expected_remorts < 0 ||
            expected_remorts == INT_MAX)
        return result;
    for (slot = 0; slot < MAXWEAR; ++slot)
        if (live->ready[slot]) return result;
    if (hd_remort_build_reset(live, choice, &staged) != 0 ||
            staged.type != PLAYER || staged.level != 1 || staged.experience != 0 ||
            (unsigned char)staged.class < ASSASSIN ||
            (unsigned char)staged.class > MONK ||
            (unsigned char)staged.class != choice->class_id ||
            !native_name(staged.name, name) ||
            native_size(&staged, &next_native))
        return result;

    raw = malloc(HD_RAW_CAPACITY);
    packed = malloc(HD_PLAYER_COMPRESSED_LIMIT);
    if (!raw || !packed) goto done;
    lock_fd = open(PLAYERPATH, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (lock_fd < 0 || flock(lock_fd, LOCK_EX) < 0 ||
            read_record(name, raw, &old_size, &old_native, &receipts) != 0 ||
            old_native < sizeof(creature))
        goto done;

    if (hd_remort_receipt_status(&receipts, &status, &entry) != 0)
        goto done;
    saved = (const creature *)raw;
    if (!native_name(saved->name, name) || saved->type != PLAYER ||
            saved->class != live->class || saved->level != live->level ||
            (status.remorts >= 0 && status.remorts != expected_remorts)) {
        result = HD_REMORT_STORE_CONFLICT;
        goto done;
    }
    if (status.blocked != HD_REMORT_BLOCK_NONE || entry < 0) goto done;

    /* The life entry is already present. Reuse it without consuming receipt
     * capacity, and preserve every byte outside its count suffix. */
    if (snprintf(receipts.entries[entry].manifest_sha256 + 56, 9, "%08x",
                 (unsigned)(expected_remorts + 1)) != 8)
        goto done;
    length = write_crt_to_mem((char *)raw, &staged, 0);
    if (length < 0 || (size_t)length != next_native ||
            hd_receipt_encode(raw, HD_RAW_CAPACITY, next_native, &receipts, &total))
        goto done;
    length = hd_compress_bounded((char *)raw, (char *)packed, (int)total,
                                 HD_PLAYER_COMPRESSED_LIMIT);
    if (length < 1 || length > (int)HD_PLAYER_COMPRESSED_LIMIT) goto done;
    count = hd_atomic_player_snapshot(PLAYERPATH, name, packed, (size_t)length);
    if (count == HD_SNAPSHOT_OK || count == HD_SNAPSHOT_UNCERTAIN) {
        *staged_out = staged;
        result = count == HD_SNAPSHOT_OK ? HD_STORE_OK : HD_STORE_UNCERTAIN;
    }
done:
    if (lock_fd >= 0) {
        flock(lock_fd, LOCK_UN);
        close(lock_fd);
    }
    free(packed);
    free(raw);
    return result;
}
