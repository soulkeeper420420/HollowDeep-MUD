/* Included after hd_home_store.inc by the native player store. The receipt
 * and carried gold are committed in a single fenced player snapshot. */
static int clan_vault_receipt(const hd_receipt_set *set, unsigned long *serial)
{
    int slot = hd79_mount_find(set, HD_CLAN_VAULT_ID);
    char canonical[65], number[9], *end;
    const char *wire;
    *serial = 0;
    if (slot < 0) return 1;
    wire = set->entries[slot].manifest_sha256;
    memcpy(number, wire + 4, 8);
    number[8] = 0;
    *serial = strtoul(number, &end, 16);
    if (*end || !*serial || *serial > HD_CLAN_VAULT_LIMIT) return 0;
    snprintf(canonical, sizeof canonical, "a817%08lx%052x", *serial, 0U);
    return !strcmp(wire, canonical);
}

int hd_clan_vault_receipt(const char *name, unsigned long *serial)
{
    unsigned char *raw;
    size_t used = 0, native = 0;
    hd_receipt_set set;
    int lock, valid = 0;
    if (!valid_name(name) || !serial) return 0;
    raw = malloc(HD_RAW_CAPACITY);
    if (!raw) return 0;
    lock = open(PLAYERPATH, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (lock >= 0 && !flock(lock, LOCK_SH) && !fsync(lock))
        valid = !read_record(name, raw, &used, &native, &set) && native >= sizeof(creature) &&
            ((creature *)raw)->type == PLAYER && native_name(((creature *)raw)->name, name) &&
            clan_vault_receipt(&set, serial);
    if (lock >= 0) close(lock);
    free(raw);
    return valid;
}

int hd_clan_vault_gold(creature *player, unsigned long expected, long delta)
{
    unsigned char *raw = NULL, *packed = NULL;
    creature snapshot, *disk;
    hd_receipt_set set;
    otag tags[HD_HOME_NATIVE_INVENTORY_MAX];
    struct home_memory_walk walk;
    size_t used = 0, native = 0, total = 0, size;
    long long balance;
    unsigned long current;
    int lock = -1, slot, length, written, outcome = HD_HOME_FAILURE;
    char receipt[65];
    if (!player || !valid_name(player->name) || player->type != PLAYER ||
        player->class >= CARETAKER || player->hpcur <= 0 || player->gold < 0 ||
        expected >= HD_CLAN_VAULT_LIMIT || !delta || !home_live_walk(player, &walk)) return outcome;
    balance = (long long)player->gold + delta;
    if (balance < 0 || balance > (long long)HD_CLAN_VAULT_LIMIT ||
        !home_snapshot(player, NULL, NULL, &snapshot, tags) || native_size(&snapshot, &size)) return outcome;
    snapshot.gold = (long)balance;
    raw = malloc(HD_RAW_CAPACITY);
    packed = malloc(HD_PLAYER_COMPRESSED_LIMIT);
    if (!raw || !packed) goto done;
    lock = open(PLAYERPATH, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (lock < 0 || flock(lock, LOCK_EX) < 0 ||
        read_record(player->name, raw, &used, &native, &set) || native < sizeof(creature)) goto done;
    disk = (creature *)raw;
    if (disk->type != PLAYER || !native_name(disk->name, player->name) ||
        disk->class != player->class || disk->level != player->level ||
        !clan_vault_receipt(&set, &current) || current != expected) {
        outcome = HD_HOME_CONFLICT;
        goto done;
    }
    if (!hd79_ad_spawn_idle_in(&set)) goto done;
    if (snprintf(receipt, sizeof receipt, "a817%08lx%052x", expected + 1, 0U) != 64) goto done;
    slot = hd79_mount_find(&set, HD_CLAN_VAULT_ID);
    if (slot >= 0) memcpy(set.entries[slot].manifest_sha256, receipt, sizeof receipt);
    else if (hd_receipt_add(&set, HD_CLAN_VAULT_ID, receipt)) goto done;
    length = write_crt_to_mem((char *)raw, &snapshot, 0);
    if (length < 0 || (size_t)length != size ||
        hd_receipt_encode(raw, HD_RAW_CAPACITY, size, &set, &total)) goto done;
    length = hd_compress_bounded((char *)raw, (char *)packed, (int)total, HD_PLAYER_COMPRESSED_LIMIT);
    if (length < 1 || length > (int)HD_PLAYER_COMPRESSED_LIMIT) goto done;
    written = hd_atomic_player_snapshot(PLAYERPATH, player->name, packed, (size_t)length);
    if (written == HD_SNAPSHOT_OK) {
        player->gold = snapshot.gold;
        outcome = HD_HOME_OK;
    } else if (written == HD_SNAPSHOT_UNCERTAIN) outcome = HD_HOME_UNCERTAIN;
done:
    if (lock >= 0) { flock(lock, LOCK_UN); close(lock); }
    free(packed);
    free(raw);
    return outcome;
}
