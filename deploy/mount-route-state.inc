/* Include after the reviewed private atomic character-store and home helpers.
 * This is a read-only probe; no Endurance, room, pet or mount state is changed.
 * 0 = no active riding state, 1 = active, -1 = unavailable or pending recovery.
 */
int hd_mount_route_state(void *context)
{
    const creature *player = context;
    const creature *disk;
    unsigned char *raw = NULL;
    hd_receipt_set set;
    hd_breath_record breath;
    hd79_mount_roster mounts;
    hd79_mount_presence presence;
    hd79_ad_death_receipt death;
    size_t used = 0, native = 0;
    int lock = -1, entry, has_mounts, result = -1;
    if (!player || player->type != PLAYER ||
        strnlen(player->name, sizeof player->name) == sizeof player->name ||
        !home_store_name(player->name)) return -1;
    raw = malloc(HD_RAW_CAPACITY);
    if (!raw) goto done;
    lock = open(PLAYERPATH, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (lock < 0 || flock(lock, LOCK_EX) < 0 ||
        read_record(player->name, raw, &used, &native, &set) ||
        native < sizeof(creature) || used < native) goto done;
    disk = (const creature *)raw;
    if (disk->type != PLAYER ||
        strnlen(disk->name, sizeof disk->name) == sizeof disk->name ||
        strcmp(player->name, disk->name) ||
        !hd79_ad_spawn_idle_in(&set)) goto done;
    has_mounts = hd79_mount_find(&set, hd79_mount_a_id) >= 0 ||
                 hd79_mount_find(&set, hd79_mount_b_id) >= 0 ||
                 hd79_mount_find(&set, HD79_MOUNT_PRESENCE_ID) >= 0 ||
                 hd79_mount_find(&set, HD79_AD_DEATH_RECEIPT_ID) >= 0;
    if (!has_mounts) {
        result = 0;
        goto done;
    }
    entry = hd_breath_entry(&set);
    if (entry < 0 || hd_breath_record_decode(set.entries[entry].manifest_sha256, &breath) ||
        hd79_ad_four_snapshot(&set, breath.epoch, &mounts, &presence, &death)) goto done;
    /* Match the reviewed home-entry riding check, not ownership count.
     * A separately active pet or an unmounted living mount is not a rider. */
    result = !!(mounts.active_id || presence.active_id);
done:
    if (lock >= 0) { flock(lock, LOCK_UN); close(lock); }
    free(raw);
    return result;
}
