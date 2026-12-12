/* Included after the native home and breath stores. HP, MP, Breath and the
 * character's cooldown are committed in one atomic player snapshot. */
static int sanctuary_cooldown(const hd_receipt_set *set, int slot, unsigned long *last)
{
    char wire[65], digits[9], *end;
    *last = 0;
    if (slot < 0) return 1;
    memcpy(digits, set->entries[slot].manifest_sha256 + 4, 8);
    digits[8] = '\0';
    *last = strtoul(digits, &end, 16);
    if (*end || !*last || *last > 2147483647UL) return 0;
    snprintf(wire, sizeof wire, "a818%08lx%052x", *last, 0U);
    return !strcmp(wire, set->entries[slot].manifest_sha256);
}

int hd_clan_sanctuary_restore(creature *player, unsigned long now, unsigned long *wait)
{
    unsigned char *raw = NULL, *packed = NULL;
    creature snapshot, *disk;
    hd_receipt_set set;
    hd_breath_record before, breath;
    otag tags[HD_HOME_NATIVE_INVENTORY_MAX];
    struct home_memory_walk walk;
    size_t used = 0, native = 0, total = 0, size;
    unsigned long last;
    int lock = -1, slot, entry, length, written, result = HD_HOME_FAILURE;
    char wire[65];
    if (!wait) return result;
    *wait = 0;
    if (!player || !valid_name(player->name) || player->type != PLAYER ||
        player->class >= CARETAKER || player->hpcur <= 0 || !now || now > 2147483647UL ||
        !home_live_walk(player, &walk) || !home_snapshot(player, NULL, NULL, &snapshot, tags) ||
        native_size(&snapshot, &size)) return result;
    raw = malloc(HD_RAW_CAPACITY);
    packed = malloc(HD_PLAYER_COMPRESSED_LIMIT);
    if (!raw || !packed) goto done;
    lock = open(PLAYERPATH, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (lock < 0 || flock(lock, LOCK_EX) < 0 ||
        read_record(player->name, raw, &used, &native, &set) || native < sizeof(creature)) goto done;
    disk = (creature *)raw;
    if (disk->type != PLAYER || !native_name(disk->name, player->name) ||
        disk->class != player->class || disk->level != player->level) {
        result = HD_HOME_CONFLICT;
        goto done;
    }
    if (!hd79_ad_spawn_idle_in(&set)) goto done;
    slot = hd79_mount_find(&set, HD_CLAN_SANCTUARY_ID);
    if (!sanctuary_cooldown(&set, slot, &last)) goto done;
    if (last && (now < last || now - last < 3600UL)) {
        *wait = last + 3600UL - now;
        goto done;
    }
    entry = hd_breath_entry(&set);
    if (entry < 0 || hd_breath_record_decode(set.entries[entry].manifest_sha256, &before) ||
        before.revision == UINT32_MAX || now < before.last_recover ||
        hd_breath_record_new(&breath, before.epoch, (uint32_t)now)) goto done;
    if (player->hpcur >= player->hpmax && player->mpcur >= player->mpmax &&
        before.current == breath.current) {
        result = HD_HOME_NONE;
        goto done;
    }
    breath.revision = before.revision + 1;
    if (hd_breath_record_encode(&breath, wire)) goto done;
    memcpy(set.entries[entry].manifest_sha256, wire, sizeof wire);
    if (snprintf(wire, sizeof wire, "a818%08lx%052x", now, 0U) != 64) goto done;
    if (slot >= 0) memcpy(set.entries[slot].manifest_sha256, wire, sizeof wire);
    else if (hd_receipt_add(&set, HD_CLAN_SANCTUARY_ID, wire)) goto done;
    snapshot.hpcur = snapshot.hpmax;
    snapshot.mpcur = snapshot.mpmax;
    length = write_crt_to_mem((char *)raw, &snapshot, 0);
    if (length < 0 || (size_t)length != size ||
        hd_receipt_encode(raw, HD_RAW_CAPACITY, size, &set, &total)) goto done;
    length = hd_compress_bounded((char *)raw, (char *)packed, (int)total, HD_PLAYER_COMPRESSED_LIMIT);
    if (length < 1 || length > (int)HD_PLAYER_COMPRESSED_LIMIT) goto done;
    written = hd_atomic_player_snapshot(PLAYERPATH, player->name, packed, (size_t)length);
    if (written == HD_SNAPSHOT_OK) {
        player->hpcur = snapshot.hpcur;
        player->mpcur = snapshot.mpcur;
        result = HD_HOME_OK;
    } else if (written == HD_SNAPSHOT_UNCERTAIN) result = HD_HOME_UNCERTAIN;
done:
    if (lock >= 0) { flock(lock, LOCK_UN); close(lock); }
    free(packed);
    free(raw);
    return result;
}
