/* Included after hd_remort_store.inc in the reviewed native player store.
 * Homes, ACLs and vault contents share the owner's existing atomic snapshot.
 * No sidecar file is an ownership or item authority.
 */
#ifndef HD74_PRIVATE_NATIVE
#error "Homes require the native atomic character store"
#endif
#include "hd_home_store.h"
#include <dirent.h>
#include <limits.h>
#include <stdio.h>

extern int write_obj_to_mem(char *, object *, int);

static char home_owner_cache[HD_HOME_PLOT_COUNT][HD_HOME_NAME_BYTES];
static int home_owner_cache_ready;

struct home_vault_view {
    hd_home_item items[HD_HOME_STORAGE_NODES];
    size_t offset[HD_HOME_STORAGE_NODES], length[HD_HOME_STORAGE_NODES];
    unsigned nodes;
};

static uint32_t home_store_u32(const unsigned char *p)
{
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
           ((uint32_t)p[2] << 8) | (uint32_t)p[3];
}

static void home_store_put32(unsigned char *p, uint32_t value)
{
    p[0] = (unsigned char)(value >> 24);
    p[1] = (unsigned char)(value >> 16);
    p[2] = (unsigned char)(value >> 8);
    p[3] = (unsigned char)value;
}

static int home_store_name(const char *name)
{
    size_t i, length;
    if (!name || (length = strnlen(name, HD_HOME_NAME_BYTES)) < 3U ||
            length >= HD_HOME_NAME_BYTES || name[0] < 'A' || name[0] > 'Z') return 0;
    for (i = 1; i < length; ++i)
        if (name[i] < 'a' || name[i] > 'z') return 0;
    return 1;
}

static int home_item_strings(const object *item)
{
    unsigned i;
    if (!item->name[0] || !memchr(item->name, 0, sizeof item->name) ||
            !memchr(item->description, 0, sizeof item->description) ||
            !memchr(item->use_output, 0, sizeof item->use_output)) return 0;
    for (i = 0; i < 3; ++i)
        if (!memchr(item->key[i], 0, sizeof item->key[i])) return 0;
    return 1;
}

static int home_item_allowed(const object *item)
{
    return home_item_strings(item) && item->weight >= 0 &&
           (unsigned char)item->type <= MISC && item->type != MONEY &&
           !item->questnum && !F_ISSET(item, OPERMT) && !F_ISSET(item, OPERM2) &&
           !F_ISSET(item, OTEMPP) && !F_ISSET(item, ONOTAK) &&
           !F_ISSET(item, OSCENE) && !F_ISSET(item, OWEARS);
}

/* Inspect raw native objects without dereferencing serialized pointers or
 * invoking the native allocator. Every length/count is bounded first. */
static int home_scan_item(const unsigned char *data, size_t size, size_t *used,
                          unsigned depth, unsigned *nodes, long *weight, int *weightless)
{
    object item;
    size_t pos = 0, take;
    int count, child_weightless;
    unsigned i;
    long child_weight;
    if (depth > HD_HOME_STORAGE_DEPTH || *nodes >= HD_HOME_STORAGE_NODES ||
            size < sizeof item + sizeof count) return 0;
    memcpy(&item, data, sizeof item);
    memcpy(&count, data + sizeof item, sizeof count);
    if (!home_item_allowed(&item) || count < 0 ||
            (unsigned)count > HD_HOME_STORAGE_NODES - *nodes - 1U) return 0;
    ++*nodes;
    pos = sizeof item + sizeof count;
    *weight = item.weight;
    *weightless = F_ISSET(&item, OWTLES) != 0;
    for (i = 0; i < (unsigned)count; ++i) {
        if (!home_scan_item(data + pos, size - pos, &take, depth + 1U,
                            nodes, &child_weight, &child_weightless)) return 0;
        pos += take;
        if (!child_weightless) {
            if (*weight > LONG_MAX - child_weight) return 0;
            *weight += child_weight;
        }
    }
    *used = pos;
    return 1;
}

static int home_vault_view(const hd_home_record *record, struct home_vault_view *out)
{
    struct home_vault_view view;
    size_t pos = 0, used, length;
    unsigned i, before;
    int weightless;
    object item;
    if (!record || !out || !hd_home_record_valid(record) ||
            record->plot_id > HD_HOME_PLOT_COUNT || record->vault_count > HD_HOME_STORAGE_NODES)
        return 0;
    memset(&view, 0, sizeof view);
    for (i = 0; i < record->vault_count; ++i) {
        if (pos > record->vault_size || record->vault_size - pos < 4U) return 0;
        view.offset[i] = pos;
        length = home_store_u32(record->vault + pos);
        pos += 4U;
        if (length > record->vault_size - pos) return 0;
        before = view.nodes;
        if (!home_scan_item(record->vault + pos, length, &used, 1U, &view.nodes,
                            &view.items[i].weight, &weightless) || used != length) return 0;
        memcpy(&item, record->vault + pos, sizeof item);
        memcpy(view.items[i].name, item.name, sizeof item.name);
        view.items[i].nodes = view.nodes - before;
        view.length[i] = length;
        pos += length;
    }
    if (pos != record->vault_size) return 0;
    *out = view;
    return 1;
}

int hd_home_vault_list(const hd_home_record *record,
                       hd_home_item out[HD_HOME_STORAGE_NODES], unsigned *total_nodes)
{
    struct home_vault_view view;
    if (!out || !total_nodes || !home_vault_view(record, &view)) return HD_HOME_FAILURE;
    memcpy(out, view.items, sizeof view.items);
    *total_nodes = view.nodes;
    return HD_HOME_OK;
}

static int home_from_receipts(const char *name, const hd_receipt_set *set, hd_home_record *out)
{
    hd_home_record record;
    struct home_vault_view view;
    unsigned i;
    if (!set->home_size) return HD_HOME_NONE;
    if (!home_store_name(name) ||
            hd_home_record_decode(set->home, set->home_size, &record) ||
            !home_vault_view(&record, &view)) return HD_HOME_FAILURE;
    for (i = 0; i < record.guest_count; ++i)
        if (!strcmp(record.guests[i], name)) return HD_HOME_FAILURE;
    if (out) *out = record;
    return HD_HOME_OK;
}

int hd_home_read(const char *name, hd_home_record *out)
{
    unsigned char *raw;
    hd_receipt_set set;
    size_t used = 0, native = 0;
    int result = HD_HOME_FAILURE;
    if (!out || !home_store_name(name) || !(raw = malloc(HD_RAW_CAPACITY))) return result;
    if (!read_record(name, raw, &used, &native, &set) && native >= sizeof(creature) &&
            ((creature *)raw)->type == PLAYER && native_name(((creature *)raw)->name, name))
        result = home_from_receipts(name, &set, out);
    free(raw);
    return result;
}

/* All authoritative scans run under the SAME directory flock used by every
 * native character writer. Unreadable candidates and exhaustion never mean
 * that a plot is free. The separate descriptor avoids sharing readdir offset
 * with the caller's directory lock descriptor. */
static int home_scan_owners(int lock, char owners[HD_HOME_PLOT_COUNT][HD_HOME_NAME_BYTES])
{
    DIR *directory = NULL;
    struct dirent *entry;
    struct stat attrs;
    unsigned char *raw = NULL;
    hd_receipt_set set;
    hd_home_record record;
    size_t used = 0, native = 0, bytes = 0;
    unsigned entries = 0, players = 0;
    int fd = -1, state, ok = 0;
    memset(owners, 0, HD_HOME_PLOT_COUNT * HD_HOME_NAME_BYTES);
    raw = malloc(HD_RAW_CAPACITY);
    fd = openat(lock, ".", O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (!raw || fd < 0 || !(directory = fdopendir(fd))) goto done;
    fd = -1;
    for (;;) {
        errno = 0;
        entry = readdir(directory);
        if (!entry) { if (!errno) ok = 1; break; }
        if (++entries > HD_HOME_SCAN_ENTRIES) break;
        if (!valid_name(entry->d_name)) continue;
        if (++players > HD_HOME_SCAN_PLAYERS ||
                fstatat(lock, entry->d_name, &attrs, AT_SYMLINK_NOFOLLOW) ||
                !S_ISREG(attrs.st_mode) || attrs.st_nlink != 1 || attrs.st_uid != geteuid() ||
                attrs.st_size < 1 || attrs.st_size > (off_t)HD_PLAYER_COMPRESSED_LIMIT ||
                (size_t)attrs.st_size > HD_HOME_SCAN_BYTES - bytes) break;
        bytes += (size_t)attrs.st_size;
        if (read_record(entry->d_name, raw, &used, &native, &set) || native < sizeof(creature) ||
                ((creature *)raw)->type != PLAYER ||
                !native_name(((creature *)raw)->name, entry->d_name)) break;
        state = home_from_receipts(entry->d_name, &set, &record);
        if (state == HD_HOME_FAILURE) break;
        if (state == HD_HOME_OK) {
            char *owner = owners[record.plot_id - 1U];
            if (owner[0]) break;
            memcpy(owner, entry->d_name, strlen(entry->d_name) + 1U);
        }
    }
done:
    if (directory) closedir(directory);
    if (fd >= 0) close(fd);
    free(raw);
    return ok;
}

int hd_home_directory(char out[HD_HOME_PLOT_COUNT][HD_HOME_NAME_BYTES])
{
    char owners[HD_HOME_PLOT_COUNT][HD_HOME_NAME_BYTES];
    int lock, ok;
    if (!out) return HD_HOME_FAILURE;
    lock = open(PLAYERPATH, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (lock < 0) return HD_HOME_FAILURE;
    if (flock(lock, LOCK_EX) < 0) { close(lock); return HD_HOME_FAILURE; }
    ok = home_scan_owners(lock, owners);
    flock(lock, LOCK_UN);
    close(lock);
    if (!ok) { home_owner_cache_ready = 0; return HD_HOME_FAILURE; }
    memcpy(home_owner_cache, owners, sizeof owners);
    home_owner_cache_ready = 1;
    memcpy(out, owners, sizeof owners);
    return HD_HOME_OK;
}

int hd_home_owner(unsigned plot, char out[HD_HOME_NAME_BYTES])
{
    char owners[HD_HOME_PLOT_COUNT][HD_HOME_NAME_BYTES];
    hd_home_record record;
    int state;
    if (!out || plot < 1U || plot > HD_HOME_PLOT_COUNT) return HD_HOME_FAILURE;
    if (home_owner_cache_ready && home_owner_cache[plot - 1U][0]) {
        state = hd_home_read(home_owner_cache[plot - 1U], &record);
        if (state == HD_HOME_OK && record.plot_id == plot) {
            memcpy(out, home_owner_cache[plot - 1U], HD_HOME_NAME_BYTES);
            return HD_HOME_OK;
        }
        home_owner_cache_ready = 0;
    }
    if (hd_home_directory(owners) != HD_HOME_OK) return HD_HOME_FAILURE;
    if (!owners[plot - 1U][0]) return HD_HOME_NONE;
    memcpy(out, owners[plot - 1U], HD_HOME_NAME_BYTES);
    return HD_HOME_OK;
}

int hd_home_travel_ready(const creature *player)
{
    unsigned char *raw = NULL;
    hd_receipt_set set;
    hd_breath_record breath;
    hd79_mount_roster mounts;
    hd79_mount_presence presence;
    hd79_ad_death_receipt death;
    size_t used = 0, native = 0;
    int lock = -1, entry, has_mounts, result = HD_HOME_FAILURE;
    if (!player || player->type != PLAYER || !home_store_name(player->name)) return result;
    raw = malloc(HD_RAW_CAPACITY);
    if (!raw) goto done;
    lock = open(PLAYERPATH, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (lock < 0 || flock(lock, LOCK_EX) < 0 ||
            read_record(player->name, raw, &used, &native, &set) || native < sizeof(creature) ||
            ((creature *)raw)->type != PLAYER ||
            hd_remort_companion_status(&set) != HD_REMORT_BLOCK_NONE) goto done;
    entry = hd_breath_entry(&set);
    if (entry >= 0 && hd_breath_record_decode(set.entries[entry].manifest_sha256, &breath)) goto done;
    has_mounts = hd79_mount_find(&set, hd79_mount_a_id) >= 0 ||
                 hd79_mount_find(&set, hd79_mount_b_id) >= 0 ||
                 hd79_mount_find(&set, HD79_MOUNT_PRESENCE_ID) >= 0 ||
                 hd79_mount_find(&set, HD79_AD_DEATH_RECEIPT_ID) >= 0;
    if (!hd79_ad_spawn_idle_in(&set)) goto done;
    if (has_mounts && (entry < 0 ||
            hd79_ad_four_snapshot(&set, breath.epoch, &mounts, &presence, &death) ||
            mounts.active_id || presence.active_id)) goto done;
    result = HD_HOME_OK;
done:
    if (lock >= 0) { flock(lock, LOCK_UN); close(lock); }
    free(raw);
    return result;
}

struct home_memory_walk {
    const object *seen[HD_TREE_LIMIT];
    unsigned nodes;
    size_t bytes;
    long weight;
};

static int home_memory_item(const object *item, unsigned depth, unsigned max_depth,
                            unsigned max_nodes, int stored, struct home_memory_walk *walk,
                            long *weight)
{
    const otag *tag;
    unsigned i, children = 0;
    long child_weight;
    if (!item || depth > max_depth || walk->nodes >= max_nodes ||
            item->weight < 0 || !home_item_strings(item) ||
            (stored && !home_item_allowed(item))) return 0;
    for (i = 0; i < walk->nodes; ++i) if (walk->seen[i] == item) return 0;
    walk->seen[walk->nodes++] = item;
    if (walk->bytes > HD_RAW_CAPACITY - sizeof(object) - sizeof(int)) return 0;
    walk->bytes += sizeof(object) + sizeof(int);
    *weight = item->weight;
    for (tag = item->first_obj; tag; tag = tag->next_tag) {
        if (++children > max_nodes ||
                !home_memory_item(tag->obj, depth + 1U, max_depth, max_nodes,
                                  stored, walk, &child_weight)) return 0;
        if (!F_ISSET(tag->obj, OWTLES)) {
            if (*weight > LONG_MAX - child_weight) return 0;
            *weight += child_weight;
        }
    }
    return 1;
}

static int home_live_walk(const creature *player, struct home_memory_walk *walk)
{
    const otag *tag;
    unsigned i, roots = 0;
    long weight;
    memset(walk, 0, sizeof *walk);
    for (tag = player->first_obj; tag; tag = tag->next_tag) {
        if (++roots > HD_TREE_LIMIT ||
                !home_memory_item(tag->obj, 1U, HD_DEPTH_LIMIT, HD_TREE_LIMIT, 0, walk, &weight)) return 0;
        if (!F_ISSET(tag->obj, OWTLES)) walk->weight += weight;
    }
    for (i = 0; i < MAXWEAR; ++i) if (player->ready[i]) {
        if (!home_memory_item(player->ready[i], 1U, HD_DEPTH_LIMIT, HD_TREE_LIMIT, 0, walk, &weight)) return 0;
        walk->weight += weight;
    }
    return 1;
}

static int home_before(const object *left, const object *right)
{
    int order = strcmp(left->name, right->name);
    return order < 0 || (!order && left->adjustment < right->adjustment);
}

/* Normalize worn equipment without changing any live object/tag. */
static int home_snapshot(const creature *player, const object *skip, object *addition,
                          creature *snapshot, otag tags[HD_HOME_NATIVE_INVENTORY_MAX])
{
    const otag *tag;
    otag **tail;
    unsigned used = 0, removed = 0, inserted = addition == NULL, i;
    *snapshot = *player;
    snapshot->first_obj = NULL;
    tail = &snapshot->first_obj;
    for (tag = player->first_obj; tag; tag = tag->next_tag) {
        if (tag->obj == skip) { ++removed; continue; }
        if (!inserted && home_before(addition, tag->obj)) {
            if (used == HD_HOME_NATIVE_INVENTORY_MAX) return 0;
            tags[used].obj = addition; tags[used].next_tag = NULL;
            *tail = &tags[used]; tail = &tags[used++].next_tag; inserted = 1;
        }
        if (used == HD_HOME_NATIVE_INVENTORY_MAX) return 0;
        tags[used].obj = tag->obj; tags[used].next_tag = NULL;
        *tail = &tags[used]; tail = &tags[used++].next_tag;
    }
    if (!inserted) {
        if (used == HD_HOME_NATIVE_INVENTORY_MAX) return 0;
        tags[used].obj = addition; tags[used].next_tag = NULL; *tail = &tags[used++];
    }
    if (skip && removed != 1U) return 0;
    for (i = 0; i < MAXWEAR; ++i) {
        if (snapshot->ready[i]) {
            if (snapshot->ready[i] == skip || used == HD_HOME_NATIVE_INVENTORY_MAX) return 0;
            tags[used].obj = snapshot->ready[i];
            tags[used].next_tag = snapshot->first_obj;
            snapshot->first_obj = &tags[used++];
            snapshot->ready[i] = NULL;
        }
    }
    return 1;
}

static void home_free_item(object *item)
{
    otag *tag, *next;
    if (!item) return;
    for (tag = item->first_obj; tag; tag = next) {
        next = tag->next_tag;
        home_free_item(tag->obj);
        free(tag);
    }
    free(item);
}

/* Caller has validated this exact subtree in full. Any allocation failure is
 * cleaned up before a player snapshot can be committed. */
static object *home_allocate_item(const unsigned char *data, size_t *used)
{
    object *item, *child;
    otag *tag, **tail;
    size_t pos = sizeof(object) + sizeof(int), take;
    int count, i;
    item = malloc(sizeof *item);
    if (!item) return NULL;
    memcpy(item, data, sizeof *item);
    memcpy(&count, data + sizeof *item, sizeof count);
    item->first_obj = NULL;
    item->parent_obj = NULL; item->parent_crt = NULL; item->parent_rom = NULL;
    tail = &item->first_obj;
    for (i = 0; i < count; ++i) {
        tag = malloc(sizeof *tag);
        if (!tag) { home_free_item(item); return NULL; }
        child = home_allocate_item(data + pos, &take);
        if (!child) { free(tag); home_free_item(item); return NULL; }
        child->parent_obj = item;
        tag->obj = child; tag->next_tag = NULL;
        *tail = tag; tail = &tag->next_tag; pos += take;
    }
    *used = pos;
    return item;
}

static int home_saved_guest(const char *name)
{
    unsigned char *raw;
    hd_receipt_set set;
    size_t used = 0, native = 0;
    int ok;
    raw = malloc(HD_RAW_CAPACITY);
    if (!raw) return 0;
    ok = !read_record(name, raw, &used, &native, &set) && native >= sizeof(creature) &&
         ((creature *)raw)->type == PLAYER && native_name(((creature *)raw)->name, name);
    free(raw);
    return ok;
}

enum home_operation { HOME_BUY, HOME_ALLOW, HOME_REVOKE, HOME_DEPOSIT, HOME_WITHDRAW };

static int home_transaction(creature *player, enum home_operation action, uint32_t expected_revision,
                             unsigned plot_or_slot, const char *guest, object *deposit,
                             hd_home_record *out)
{
    unsigned char *raw = NULL, *packed = NULL;
    creature snapshot, *disk;
    hd_receipt_set set;
    hd_home_record next;
    struct home_vault_view view;
    struct home_memory_walk live_walk, item_walk;
    char owners[HD_HOME_PLOT_COUNT][HD_HOME_NAME_BYTES];
    otag tags[HD_HOME_NATIVE_INVENTORY_MAX], *new_tag = NULL, *old_tag = NULL, **link;
    object *withdrawn = NULL;
    size_t used = 0, native = 0, total = 0, expected_size = 0, item_size = 0, take;
    unsigned i, index = 0, found = 0;
    long weight = 0, maximum_weight;
    int lock = -1, state, length, written, result = HD_HOME_FAILURE;
    if (!player || !out || player->type != PLAYER || !home_store_name(player->name) ||
            (unsigned char)player->class < ASSASSIN || (unsigned char)player->class > MONK ||
            (unsigned char)player->level < 1U || (unsigned char)player->level > 60U ||
            player->hpcur <= 0 || player->gold < 0 || !home_live_walk(player, &live_walk)) return result;
    if (action == HOME_BUY && (plot_or_slot < 1U || plot_or_slot > HD_HOME_PLOT_COUNT ||
            (unsigned char)player->level < HD_HOME_PURCHASE_LEVEL || player->gold < HD_HOME_PRICE ||
            player->rom_num != HD_HOME_REGISTRY_ROOM)) return result;
    if ((action == HOME_ALLOW || action == HOME_REVOKE) &&
            (!home_store_name(guest) || !strcmp(guest, player->name))) return result;
    if (action == HOME_DEPOSIT) {
        const otag *tag;
        if (!deposit) return result;
        for (tag = player->first_obj; tag; tag = tag->next_tag) if (tag->obj == deposit) ++found;
        if (found != 1U) return result;
        memset(&item_walk, 0, sizeof item_walk);
        if (!home_memory_item(deposit, 1U, HD_HOME_STORAGE_DEPTH, HD_HOME_STORAGE_NODES,
                              1, &item_walk, &weight)) return result;
        item_size = item_walk.bytes;
    }
    raw = malloc(HD_RAW_CAPACITY); packed = malloc(HD_PLAYER_COMPRESSED_LIMIT);
    if (!raw || !packed) goto done;
    lock = open(PLAYERPATH, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (lock < 0 || flock(lock, LOCK_EX) < 0 ||
            read_record(player->name, raw, &used, &native, &set) || native < sizeof(creature)) goto done;
    disk = (creature *)raw;
    if (disk->type != PLAYER || !native_name(disk->name, player->name) ||
            disk->class != player->class || disk->level != player->level) {
        result = HD_HOME_CONFLICT; goto done;
    }
    if (!hd79_ad_spawn_idle_in(&set)) goto done;
    state = home_from_receipts(player->name, &set, &next);
    if (state == HD_HOME_FAILURE) goto done;
    if (action == HOME_BUY) {
        if (state != HD_HOME_NONE) { result = HD_HOME_CONFLICT; goto done; }
        if (!home_scan_owners(lock, owners) || owners[plot_or_slot - 1U][0]) goto done;
        memset(&next, 0, sizeof next);
        next.revision = 1; next.plot_id = (uint16_t)plot_or_slot;
    } else {
        if (state != HD_HOME_OK || next.revision != expected_revision) {
            result = HD_HOME_CONFLICT; goto done;
        }
        if (next.revision == UINT32_MAX || !home_vault_view(&next, &view)) goto done;
        ++next.revision;
    }
    if (action == HOME_ALLOW || action == HOME_REVOKE) {
        for (index = 0; index < next.guest_count; ++index)
            if (!strcmp(next.guests[index], guest)) break;
        if (action == HOME_ALLOW) {
            if (index < next.guest_count || next.guest_count >= HD_HOME_GUEST_MAX ||
                    !home_saved_guest(guest)) goto done;
            memcpy(next.guests[next.guest_count++], guest, strlen(guest) + 1U);
        } else {
            if (index == next.guest_count) goto done;
            for (i = index + 1U; i < next.guest_count; ++i)
                memcpy(next.guests[i - 1U], next.guests[i], HD_HOME_NAME_BYTES);
            memset(next.guests[--next.guest_count], 0, HD_HOME_NAME_BYTES);
        }
    }
    if (action == HOME_DEPOSIT || action == HOME_WITHDRAW) {
        if ((unsigned)player->rom_num != HD_HOME_REGISTRY_ROOM + next.plot_id) goto done;
        if (action == HOME_DEPOSIT) {
            if (view.nodes + item_walk.nodes > HD_HOME_STORAGE_NODES ||
                    item_size > HD_HOME_VAULT_MAX - next.vault_size ||
                    4U > HD_HOME_VAULT_MAX - next.vault_size - item_size) goto done;
            home_store_put32(next.vault + next.vault_size, (uint32_t)item_size);
            length = write_obj_to_mem((char *)next.vault + next.vault_size + 4U, deposit, 0);
            if (length < 0 || (size_t)length != item_size) goto done;
            next.vault_size += (uint32_t)item_size + 4U;
            ++next.vault_count;
        } else {
            if (!plot_or_slot || plot_or_slot > next.vault_count) goto done;
            index = plot_or_slot - 1U;
            maximum_weight = 20L + (long)player->strength * 10L;
            if (player->class == BARBARIAN) maximum_weight += (long)player->level * 10L;
            if (live_walk.nodes + view.items[index].nodes > HD_TREE_LIMIT ||
                    view.items[index].weight > LONG_MAX - live_walk.weight ||
                    live_walk.weight + view.items[index].weight > maximum_weight) goto done;
            new_tag = malloc(sizeof *new_tag);
            if (!new_tag) goto done;
            withdrawn = home_allocate_item(next.vault + view.offset[index] + 4U, &take);
            if (!withdrawn || take != view.length[index]) goto done;
            new_tag->obj = withdrawn; new_tag->next_tag = NULL;
            item_size = 4U + view.length[index];
            memmove(next.vault + view.offset[index], next.vault + view.offset[index] + item_size,
                    next.vault_size - view.offset[index] - item_size);
            next.vault_size -= (uint32_t)item_size; --next.vault_count;
            memset(next.vault + next.vault_size, 0, item_size);
        }
    }
    if (!home_snapshot(player, action == HOME_DEPOSIT ? deposit : NULL, withdrawn, &snapshot, tags) ||
            native_size(&snapshot, &expected_size)) goto done;
    if (action == HOME_BUY) snapshot.gold -= HD_HOME_PRICE;
    set.home_size = hd_home_record_encode(&next, set.home, sizeof set.home);
    if (!set.home_size) goto done;
    length = write_crt_to_mem((char *)raw, &snapshot, 0);
    if (length < 0 || (size_t)length != expected_size ||
            hd_receipt_encode(raw, HD_RAW_CAPACITY, expected_size, &set, &total)) goto done;
    length = hd_compress_bounded((char *)raw, (char *)packed, (int)total, HD_PLAYER_COMPRESSED_LIMIT);
    if (length < 1 || length > (int)HD_PLAYER_COMPRESSED_LIMIT) goto done;
    written = hd_atomic_player_snapshot(PLAYERPATH, player->name, packed, (size_t)length);
    if (written != HD_SNAPSHOT_OK && written != HD_SNAPSHOT_UNCERTAIN) goto done;
    *out = next;
    if (action == HOME_BUY) home_owner_cache_ready = 0;
    if (written == HD_SNAPSHOT_UNCERTAIN) { result = HD_HOME_UNCERTAIN; goto done; }
    /* Everything below is pointer assignment, bounded comparison or free.
     * No new allocation, serialization or fallible save follows the commit. */
    if (action == HOME_BUY) player->gold = snapshot.gold;
    else if (action == HOME_DEPOSIT) {
        link = &player->first_obj;
        while ((*link)->obj != deposit) link = &(*link)->next_tag;
        old_tag = *link; *link = old_tag->next_tag;
        home_free_item(deposit); free(old_tag);
    } else if (action == HOME_WITHDRAW) {
        withdrawn->parent_crt = player;
        link = &player->first_obj;
        while (*link && !home_before(withdrawn, (*link)->obj)) link = &(*link)->next_tag;
        new_tag->next_tag = *link; *link = new_tag;
        new_tag = NULL; withdrawn = NULL;
    }
    result = HD_HOME_OK;
done:
    if (lock >= 0) { flock(lock, LOCK_UN); close(lock); }
    home_free_item(withdrawn);
    free(new_tag);
    free(packed); free(raw);
    return result;
}

int hd_home_purchase(creature *player, unsigned quoted_plot, hd_home_record *out)
{
    return home_transaction(player, HOME_BUY, 0, quoted_plot, NULL, NULL, out);
}

int hd_home_guest_change(creature *player, uint32_t expected_revision,
                          const char *guest, int allow, hd_home_record *out)
{
    if (allow != 0 && allow != 1) return HD_HOME_FAILURE;
    return home_transaction(player, allow ? HOME_ALLOW : HOME_REVOKE,
                            expected_revision, 0, guest, NULL, out);
}

int hd_home_deposit(creature *player, uint32_t expected_revision, object *item, hd_home_record *out)
{
    return home_transaction(player, HOME_DEPOSIT, expected_revision, 0, NULL, item, out);
}

int hd_home_withdraw(creature *player, uint32_t expected_revision, unsigned slot, hd_home_record *out)
{
    return home_transaction(player, HOME_WITHDRAW, expected_revision, slot, NULL, NULL, out);
}
