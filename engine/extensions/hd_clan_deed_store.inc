/* Included by the native player store after the atomic mount routines.
 * Gold and the character-bound deed serial share a locked player snapshot.
 * The separate clan ledger redeems the serial atomically with clan creation. */
#include "hollowdeep_social.h"

static int deed_receipt(const hd_receipt_set *set, unsigned long *serial)
{
    int slot = hd79_mount_find(set, HD_CLAN_DEED_ID);
    char expected[65], *end;
    const char *wire;
    *serial = 0;
    if (slot < 0) return 1;
    wire = set->entries[slot].manifest_sha256;
    if (strncmp(wire, "d501", 4)) return 0;
    /* Only the first eight hex digits are the serial. Parse those separately
     * from the reserved zero tail and require a canonical complete record. */
    {
        char number[9];
        memcpy(number, wire + 4, 8);
        number[8] = 0;
        *serial = strtoul(number, &end, 16);
        if (*end || !*serial || *serial > HD_CLAN_DEED_LIMIT) return 0;
    }
    snprintf(expected, sizeof expected, "d501%08lx%052x", *serial, 0U);
    return !strcmp(wire, expected);
}

int hd_clan_deed_read(const char *name, unsigned long *serial)
{
    unsigned char *raw;
    hd_receipt_set set;
    size_t used = 0, native = 0;
    int ok;
    creature *disk;
    if (!valid_name(name) || !serial) return 0;
    raw = malloc(HD_RAW_CAPACITY);
    if (!raw) return 0;
    disk = (creature *)raw;
    ok = !read_record(name, raw, &used, &native, &set) && disk->type == PLAYER &&
         native_name(disk->name, name) && deed_receipt(&set, serial);
    free(raw);
    return ok;
}

int hd_clan_deed_purchase(creature *player, unsigned long expected, unsigned long next)
{
    unsigned char *raw = NULL, *packed = NULL;
    creature snapshot, *disk;
    hd_receipt_set set;
    otag worn[MAXWEAR];
    size_t used = 0, native = 0, total = 0, snapshot_size;
    unsigned long current;
    int lock = -1, index, i, length, wr, result = 0;
    char wire[65];
    if (!player || player->type != PLAYER || player->class >= CARETAKER ||
        player->level < 5 || player->hpcur <= 0 || !valid_name(player->name) ||
        player->gold < HD_CLAN_DEED_PRICE || !next || next > HD_CLAN_DEED_LIMIT || next <= expected)
        return 0;
    snapshot = *player;
    snapshot.gold -= HD_CLAN_DEED_PRICE;
    for (i = 0; i < MAXWEAR; i++) {
        if (!snapshot.ready[i]) continue;
        worn[i].obj = snapshot.ready[i];
        worn[i].next_tag = snapshot.first_obj;
        snapshot.first_obj = &worn[i];
        snapshot.ready[i] = NULL;
    }
    if (native_size(&snapshot, &snapshot_size)) return 0;
    raw = malloc(HD_RAW_CAPACITY);
    packed = malloc(HD_PLAYER_COMPRESSED_LIMIT);
    if (!raw || !packed) goto done;
    lock = open(PLAYERPATH, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (lock < 0 || flock(lock, LOCK_EX) < 0 ||
        read_record(player->name, raw, &used, &native, &set)) goto done;
    disk = (creature *)raw;
    if (disk->type != PLAYER || !native_name(disk->name, player->name) ||
        !hd79_ad_spawn_idle_in(&set) || !deed_receipt(&set, &current) || current != expected) goto done;
    if (snprintf(wire, sizeof wire, "d501%08lx%052x", next, 0U) != 64) goto done;
    index = hd79_mount_find(&set, HD_CLAN_DEED_ID);
    if (index >= 0) memcpy(set.entries[index].manifest_sha256, wire, sizeof wire);
    else if (hd_receipt_add(&set, HD_CLAN_DEED_ID, wire)) goto done;
    length = write_crt_to_mem((char *)raw, &snapshot, 0);
    if (length < 0 || (size_t)length != snapshot_size ||
        hd_receipt_encode(raw, HD_RAW_CAPACITY, snapshot_size, &set, &total)) goto done;
    length = hd_compress_bounded((char *)raw, (char *)packed, (int)total, HD_PLAYER_COMPRESSED_LIMIT);
    if (length < 1 || length > (int)HD_PLAYER_COMPRESSED_LIMIT) goto done;
    wr = hd_atomic_player_snapshot(PLAYERPATH, player->name, packed, (size_t)length);
    if (wr == HD_SNAPSHOT_OK || wr == HD_SNAPSHOT_UNCERTAIN) {
        player->gold = snapshot.gold;
        if (wr == HD_SNAPSHOT_OK ||
            (!read_record(player->name, raw, &used, &native, &set) && disk->gold == snapshot.gold &&
             disk->type == PLAYER && native_name(disk->name, player->name) &&
             deed_receipt(&set, &current) && current == next)) result = 1;
    }
done:
    if (lock >= 0) { flock(lock, LOCK_UN); close(lock); }
    free(raw);
    free(packed);
    return result;
}
