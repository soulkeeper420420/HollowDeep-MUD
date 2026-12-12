/* Included after the native home store. The award receipt and carried item
 * are committed together, with the same lock as ordinary player saves. */
static const char *const artifact_receipt_ids[] = {
    "ffffffffffffffffffffffffffffff88",
    "ffffffffffffffffffffffffffffff89",
    "ffffffffffffffffffffffffffffff8a"
};
static const char artifact_receipt_digest[] =
    "a471fac700000000000000000000000000000000000000000000000000000000";

int hd_artifact_award(creature *player, int kind)
{
    creature snapshot, *disk;
    otag tags[HD_HOME_NATIVE_INVENTORY_MAX], *live_tag = NULL, **link;
    struct home_memory_walk walk;
    object *item = NULL;
    hd_receipt_set set;
    unsigned char *raw = NULL, *packed = NULL;
    size_t used = 0, native = 0, expected_size, total = 0;
    int lock = -1, slot, length, written, result = HD_STORE_FAILURE;
    if (!player || !valid_name(player->name) || player->type != PLAYER ||
        player->class >= CARETAKER || player->hpcur <= 0 ||
        kind < 0 || kind >= HD_ARTIFACT_COUNT) return result;
    raw = malloc(HD_RAW_CAPACITY);
    if (!raw) goto done;
    lock = open(PLAYERPATH, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (lock < 0 || flock(lock, LOCK_EX) < 0 ||
        read_record(player->name, raw, &used, &native, &set) || native < sizeof(creature)) goto done;
    disk = (creature *)raw;
    if (disk->type != PLAYER || !native_name(disk->name, player->name) ||
        disk->class != player->class || disk->level != player->level || !hd79_ad_spawn_idle_in(&set)) goto done;
    slot = hd79_mount_find(&set, artifact_receipt_ids[kind]);
    if (slot >= 0) {
        if (!strcmp(artifact_receipt_digest, set.entries[slot].manifest_sha256) && fsync(lock) == 0)
            result = HD_STORE_ALREADY_CLAIMED;
        goto done;
    }
    if (weight_ply(player) >= max_weight(player) || !home_live_walk(player, &walk)) goto done;
    item = malloc(sizeof(*item));
    live_tag = malloc(sizeof(*live_tag));
    packed = malloc(HD_PLAYER_COMPRESSED_LIMIT);
    if (!item || !live_tag || !packed) goto done;
    hd_artifact_item(kind, item);
    if (!home_snapshot(player, NULL, item, &snapshot, tags) ||
        native_size(&snapshot, &expected_size) ||
        hd_receipt_add(&set, artifact_receipt_ids[kind], artifact_receipt_digest)) goto done;
    length = write_crt_to_mem((char *)raw, &snapshot, 0);
    if (length < 0 || (size_t)length != expected_size ||
        hd_receipt_encode(raw, HD_RAW_CAPACITY, expected_size, &set, &total)) goto done;
    length = hd_compress_bounded((char *)raw, (char *)packed, (int)total, HD_PLAYER_COMPRESSED_LIMIT);
    if (length < 1 || length > (int)HD_PLAYER_COMPRESSED_LIMIT) goto done;
    written = hd_atomic_player_snapshot(PLAYERPATH, player->name, packed, (size_t)length);
    if (written == HD_SNAPSHOT_UNCERTAIN) result = HD_STORE_UNCERTAIN;
    if (written != HD_SNAPSHOT_OK) goto done;
    item->parent_crt = player;
    link = &player->first_obj;
    while (*link && !home_before(item, (*link)->obj)) link = &(*link)->next_tag;
    live_tag->obj = item;
    live_tag->next_tag = *link;
    *link = live_tag;
    item = NULL; live_tag = NULL;
    result = HD_STORE_OK;
done:
    if (lock >= 0) { flock(lock, LOCK_UN); close(lock); }
    free(item); free(live_tag); free(raw); free(packed);
    return result;
}
