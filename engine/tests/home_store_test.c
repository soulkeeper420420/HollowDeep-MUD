#define _GNU_SOURCE
#include "mstruct.h"
#include "treasure_receipt.h"
#include "hd_home_store.h"
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>
#include <dirent.h>

#define HD_RAW_CAPACITY HD_HOME_PLAYER_RAW_CAPACITY
#define HD_PLAYER_COMPRESSED_LIMIT HD_HOME_PLAYER_COMPRESSED_LIMIT
#define HD_TREE_LIMIT 256U
#define HD_DEPTH_LIMIT 32U
#define HD_SNAPSHOT_ERROR (-1)
#define HD_SNAPSHOT_OK 0
#define HD_SNAPSHOT_UNCERTAIN 1
#define HD_REMORT_BLOCK_NONE 0

extern int write_crt_to_mem(char *, creature *, int);
extern int write_obj_to_mem(char *, object *, int);
extern int read_crt_from_mem(char *, creature *);

static unsigned checks, atomic_calls, allocations, fail_allocation;
static int fault, committed, companion_block, spawn_idle = 1, breath_bad, mount_bad;
static unsigned riding;
static creature owner;
static hd_home_record home, output;
static hd_receipt_set initial_receipts;
static unsigned char raw_buffer[HD_RAW_CAPACITY], before_disk[HD_RAW_CAPACITY];
static size_t before_length;

enum { CLEAN, READ_FAIL, SIZE_FAIL, SERIALIZE_FAIL, ENCODE_FAIL, COMPRESS_FAIL,
       COMPRESS_ZERO, COMPRESS_LARGE, ATOMIC_FAIL, ATOMIC_UNCERTAIN };
#define CHECK(condition) do { ++checks; if (!(condition)) { \
    fprintf(stderr, "Home store check failed at line %d: %s\n", __LINE__, #condition); \
    exit(1); } } while (0)

int count_obj(object *item, int permanent)
{
    otag *tag; int count = 0;
    (void)permanent;
    for (tag = item->first_obj; tag; tag = tag->next_tag) ++count;
    return count;
}

int count_inv(creature *player, int permanent)
{
    otag *tag; int count = 0;
    (void)permanent;
    for (tag = player->first_obj; tag; tag = tag->next_tag) ++count;
    return count > 80 ? 80 : count;
}

void merror(char *message, int severity)
{
    (void)severity;
    fprintf(stderr, "Unexpected native fixture allocation error: %s\n", message);
    exit(1);
}

static int valid_name(const char *name)
{
    size_t i;
    if (!name || name[0] < 'A' || name[0] > 'Z') return 0;
    for (i = 1; i < 20; ++i) {
        if (!name[i]) return i >= 2;
        if (!((name[i] >= 'A' && name[i] <= 'Z') || (name[i] >= 'a' && name[i] <= 'z'))) return 0;
    }
    return 0;
}

static int native_name(const char *name, const char *expected)
{
    size_t size = strlen(expected);
    return size < 80 && !memcmp(name, expected, size) && !name[size];
}

static int scan_items(const unsigned char *raw, size_t size, size_t *pos,
                      int count, unsigned depth, unsigned *nodes)
{
    int i, children;
    if (count < 0 || count > 256 || depth > 32) return 0;
    for (i = 0; i < count; ++i) {
        if (++*nodes > 256 || *pos > size || size - *pos < sizeof(object) + sizeof(int)) return 0;
        *pos += sizeof(object);
        memcpy(&children, raw + *pos, sizeof children); *pos += sizeof children;
        if (!scan_items(raw, size, pos, children, depth + 1, nodes)) return 0;
    }
    return 1;
}

static int raw_native(const unsigned char *raw, size_t size, size_t *native)
{
    int count;
    unsigned nodes = 0;
    size_t pos = sizeof(creature);
    if (size < pos + sizeof count) return 0;
    memcpy(&count, raw + pos, sizeof count); pos += sizeof count;
    if (!scan_items(raw, size, &pos, count, 1, &nodes)) return 0;
    *native = pos;
    return 1;
}

/* Fixture files contain the real native serialized payload and real receipt
 * framing. Compression and the atomic primitive are injected boundaries so
 * each failure can be checked independently from the full native replay. */
static int read_record(const char *name, unsigned char *raw, size_t *used,
                        size_t *native, hd_receipt_set *set)
{
    char path[80];
    struct stat st;
    int fd;
    ssize_t length;
    if (fault == READ_FAIL || !valid_name(name)) return -1;
    snprintf(path, sizeof path, "%s/%s", PLAYERPATH, name);
    fd = open(path, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0) return errno == ENOENT ? 1 : -1;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_nlink != 1 ||
            st.st_uid != geteuid() || st.st_size < 1 || st.st_size > (off_t)HD_RAW_CAPACITY) {
        close(fd); return -1;
    }
    length = read(fd, raw, HD_RAW_CAPACITY);
    close(fd);
    if (length != st.st_size || !raw_native(raw, (size_t)length, native) ||
            !native_name(((creature *)raw)->name, name) ||
            hd_receipt_decode(raw, (size_t)length, *native, set)) return -1;
    *used = (size_t)length;
    return 0;
}

static int size_tree(const otag *tag, unsigned depth, const object **seen,
                      unsigned *nodes, size_t *size)
{
    unsigned i;
    if (depth > 32) return 0;
    for (; tag; tag = tag->next_tag) {
        if (!tag->obj || *nodes >= 256) return 0;
        for (i = 0; i < *nodes; ++i) if (seen[i] == tag->obj) return 0;
        seen[(*nodes)++] = tag->obj;
        *size += sizeof(object) + sizeof(int);
        if (*size > HD_RAW_CAPACITY || !size_tree(tag->obj->first_obj, depth + 1, seen, nodes, size)) return 0;
    }
    return 1;
}

static int native_size(creature *player, size_t *out)
{
    const object *seen[256];
    unsigned nodes = 0;
    size_t size = sizeof(creature) + sizeof(int);
    if (fault == SIZE_FAIL || !size_tree(player->first_obj, 1, seen, &nodes, &size)) return -1;
    *out = size;
    return 0;
}

static int serialize_fixture(char *raw, creature *player, int permanent)
{
    return fault == SERIALIZE_FAIL ? -1 : write_crt_to_mem(raw, player, permanent);
}

static int encode_fixture(unsigned char *raw, size_t capacity, size_t native,
                           const hd_receipt_set *set, size_t *total)
{
    return fault == ENCODE_FAIL ? -1 : hd_receipt_encode(raw, capacity, native, set, total);
}

static int hd_compress_bounded(char *raw, char *packed, int size, int capacity)
{
    if (fault == COMPRESS_FAIL) return -1;
    if (fault == COMPRESS_ZERO) return 0;
    if (fault == COMPRESS_LARGE) return capacity + 1;
    CHECK(size > 0 && size <= capacity);
    memcpy(packed, raw, (size_t)size);
    return size;
}

static int hd_atomic_player_snapshot(const char *directory, const char *name,
                                      const unsigned char *raw, size_t length)
{
    char path[100], temporary[100];
    int fd, lock;
    ++atomic_calls;
    lock = open(directory, O_RDONLY | O_DIRECTORY);
    CHECK(lock >= 0 && flock(lock, LOCK_EX | LOCK_NB) == -1 && errno == EWOULDBLOCK);
    close(lock);
    if (fault == ATOMIC_FAIL) return HD_SNAPSHOT_ERROR;
    snprintf(path, sizeof path, "%s/%s", directory, name);
    snprintf(temporary, sizeof temporary, "%s/.candidate", directory);
    fd = open(temporary, O_WRONLY | O_CREAT | O_EXCL, 0600);
    CHECK(fd >= 0 && write(fd, raw, length) == (ssize_t)length && close(fd) == 0);
    CHECK(rename(temporary, path) == 0);
    committed = 1;
    return fault == ATOMIC_UNCERTAIN ? HD_SNAPSHOT_UNCERTAIN : HD_SNAPSHOT_OK;
}

typedef struct { char epoch[25]; } hd_breath_record;
typedef struct { unsigned active_id; } hd79_mount_roster;
typedef struct { unsigned active_id; } hd79_mount_presence;
typedef struct { unsigned unused; } hd79_ad_death_receipt;
static const char hd79_mount_a_id[] = "ffffffffffffffffffffffffffffff80";
static const char hd79_mount_b_id[] = "ffffffffffffffffffffffffffffff81";
#define HD79_MOUNT_PRESENCE_ID "ffffffffffffffffffffffffffffff82"
#define HD79_AD_DEATH_RECEIPT_ID "ffffffffffffffffffffffffffffff83"
static int hd79_mount_find(const hd_receipt_set *set, const char *id)
{
    size_t i;
    for (i = 0; i < set->count; ++i) if (!strcmp(set->entries[i].claim_id, id)) return (int)i;
    return -1;
}
static int hd_breath_entry(const hd_receipt_set *set)
{
    return hd79_mount_find(set, "ffffffffffffffffffffffffffffff79");
}
static int hd_breath_record_decode(const char *text, hd_breath_record *out)
{
    (void)text; memset(out, 0, sizeof *out); strcpy(out->epoch, "fixture"); return breath_bad ? -1 : 0;
}
static int hd79_ad_four_snapshot(const hd_receipt_set *set, const char *epoch,
                                 hd79_mount_roster *mounts, hd79_mount_presence *presence,
                                 hd79_ad_death_receipt *death)
{
    (void)set; (void)epoch; (void)death;
    mounts->active_id = presence->active_id = riding; return mount_bad ? -1 : 0;
}
static int hd_remort_companion_status(const hd_receipt_set *set) { (void)set; return companion_block; }
static int hd79_ad_spawn_idle_in(const hd_receipt_set *set) { (void)set; return spawn_idle; }

static void *home_test_malloc(size_t size)
{
    CHECK(!committed);
    ++allocations;
    return fail_allocation && allocations == fail_allocation ? NULL : malloc(size);
}

#define malloc home_test_malloc
#define write_crt_to_mem serialize_fixture
#define hd_receipt_encode encode_fixture
#include "hd_home_store.inc"
#ifdef HD_CLAN_EXPEDITIONS
#include "hollowdeep_social.h"
#include "hd_clan_vault_store.inc"
#endif
#undef malloc
#undef write_crt_to_mem
#undef hd_receipt_encode

static void clear_inventory(creature *player)
{
    otag *tag = player->first_obj, *next;
    unsigned i;
    while (tag) { next = tag->next_tag; home_free_item(tag->obj); free(tag); tag = next; }
    player->first_obj = NULL;
    for (i = 0; i < MAXWEAR; ++i) { home_free_item(player->ready[i]); player->ready[i] = NULL; }
}

static object *item_new(const char *name, int weight)
{
    object *item = calloc(1, sizeof *item);
    CHECK(item != NULL);
    strcpy(item->name, name); strcpy(item->description, "A fixture item.");
    strcpy(item->key[0], name);
    item->type = MISC; item->weight = (short)weight;
    return item;
}

static void append_item(otag **head, object *item)
{
    otag *tag = calloc(1, sizeof *tag);
    CHECK(tag != NULL);
    tag->obj = item;
    while (*head) head = &(*head)->next_tag;
    *head = tag;
}

static void disk_write(creature *player, const hd_receipt_set *set)
{
    char path[100];
    size_t total;
    int length = write_crt_to_mem((char *)raw_buffer, player, 0), fd;
    CHECK(length > 0 && !hd_receipt_encode(raw_buffer, sizeof raw_buffer, (size_t)length, set, &total));
    snprintf(path, sizeof path, "%s/%s", PLAYERPATH, player->name);
    fd = open(path, O_CREAT | O_WRONLY | O_TRUNC, 0600);
    CHECK(fd >= 0 && write(fd, raw_buffer, total) == (ssize_t)total && !close(fd));
}

static void disk_read(creature *header, hd_receipt_set *set)
{
    size_t size, native;
    CHECK(!read_record(owner.name, raw_buffer, &size, &native, set));
    memcpy(header, raw_buffer, sizeof *header);
}

static void remember_disk(void)
{
    int fd = open("player/Aster", O_RDONLY);
    ssize_t size;
    CHECK(fd >= 0);
    size = read(fd, before_disk, sizeof before_disk); close(fd);
    CHECK(size > 0); before_length = (size_t)size;
}

static void unchanged_disk(void)
{
    int fd = open("player/Aster", O_RDONLY);
    ssize_t size;
    CHECK(fd >= 0);
    size = read(fd, raw_buffer, sizeof raw_buffer); close(fd);
    CHECK(size == (ssize_t)before_length && !memcmp(raw_buffer, before_disk, before_length));
}

static void reset(void)
{
    DIR *dir;
    struct dirent *entry;
    char path[300];
    clear_inventory(&owner);
    dir = opendir(PLAYERPATH);
    if (dir) {
        while ((entry = readdir(dir))) {
            if (!strcmp(entry->d_name, ".") || !strcmp(entry->d_name, "..")) continue;
            snprintf(path, sizeof path, "%s/%s", PLAYERPATH, entry->d_name);
            CHECK(!unlink(path));
        }
        closedir(dir);
    } else CHECK(!mkdir(PLAYERPATH, 0700));
    memset(&owner, 0, sizeof owner); strcpy(owner.name, "Aster");
    owner.type = PLAYER; owner.class = MAGE; owner.level = 5;
    owner.hpcur = owner.hpmax = 25; owner.strength = 13;
    owner.gold = 250000; owner.rom_num = HD_HOME_REGISTRY_ROOM;
    memset(&initial_receipts, 0, sizeof initial_receipts);
    CHECK(!hd_receipt_add(&initial_receipts, "ffffffffffffffffffffffffffffff74",
                         "a74b000000000000000000000000000000000000000000000000000000000000"));
    CHECK(!hd_receipt_add(&initial_receipts, "12345678123456781234567812345678",
                         "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"));
    initial_receipts.roster_size = 9;
    memcpy(initial_receipts.roster, "sentinel!", 9);
    fault = CLEAN; committed = 0; allocations = fail_allocation = atomic_calls = 0;
    companion_block = breath_bad = mount_bad = 0; spawn_idle = 1; riding = 0;
    home_owner_cache_ready = 0;
    disk_write(&owner, &initial_receipts);
}

static void mutation_start(void)
{
    committed = 0; allocations = 0; atomic_calls = 0;
}

static void buy(void)
{
    mutation_start();
    CHECK(hd_home_purchase(&owner, 1, &home) == HD_HOME_OK);
    CHECK(home.revision == 1 && home.plot_id == 1 && owner.gold == 150000 && atomic_calls == 1);
    committed = 0;
}

static void preserve_other_receipts(void)
{
    creature disk;
    hd_receipt_set set;
    disk_read(&disk, &set);
    CHECK(set.count == initial_receipts.count && set.roster_size == initial_receipts.roster_size);
    CHECK(!memcmp(set.entries, initial_receipts.entries, sizeof set.entries));
    CHECK(!memcmp(set.roster, initial_receipts.roster, set.roster_size));
}

static void purchase_tests(void)
{
    int f;
    char owners[HD_HOME_PLOT_COUNT][HD_HOME_NAME_BYTES], name[HD_HOME_NAME_BYTES];
    creature snapshot, disk;
    hd_receipt_set set;
    reset();
    memset(&output, 0x5a, sizeof output); home = output;
    CHECK(hd_home_read(owner.name, &output) == HD_HOME_NONE && !memcmp(&home, &output, sizeof home));
    CHECK(hd_home_directory(owners) == HD_HOME_OK && !owners[0][0]);
    CHECK(hd_home_owner(1, name) == HD_HOME_NONE);
    buy();
    CHECK(hd_home_read(owner.name, &output) == HD_HOME_OK && !memcmp(&home, &output, sizeof home));
    CHECK(hd_home_owner(1, name) == HD_HOME_OK && !strcmp(name, owner.name));
    CHECK(hd_home_directory(owners) == HD_HOME_OK && !strcmp(owners[0], owner.name));
    preserve_other_receipts();
    disk_read(&disk, &set); CHECK(disk.gold == 150000);
    mutation_start(); snapshot = owner; remember_disk();
    CHECK(hd_home_purchase(&owner, 2, &output) == HD_HOME_CONFLICT);
    CHECK(!memcmp(&owner, &snapshot, sizeof owner) && atomic_calls == 0); unchanged_disk();

    for (f = READ_FAIL; f <= ATOMIC_FAIL; ++f) {
        reset(); remember_disk(); snapshot = owner; memset(&output, 0x5a, sizeof output); home = output;
        fault = f; CHECK(hd_home_purchase(&owner, 1, &output) == HD_HOME_FAILURE); fault = CLEAN;
        CHECK(!memcmp(&owner, &snapshot, sizeof owner) && !memcmp(&home, &output, sizeof home));
        unchanged_disk();
    }
    reset(); snapshot = owner; fault = ATOMIC_UNCERTAIN;
    CHECK(hd_home_purchase(&owner, 1, &output) == HD_HOME_UNCERTAIN);
    CHECK(!memcmp(&owner, &snapshot, sizeof owner) && output.plot_id == 1);
    fault = CLEAN; committed = 0;
    disk_read(&disk, &set); CHECK(disk.gold == 150000 && set.home_size);

    reset(); owner.level = 4; CHECK(hd_home_purchase(&owner, 1, &output) == HD_HOME_FAILURE);
    owner.level = 5; owner.gold = 99999; CHECK(hd_home_purchase(&owner, 1, &output) == HD_HOME_FAILURE);
    owner.gold = 250000; owner.rom_num = 1; CHECK(hd_home_purchase(&owner, 1, &output) == HD_HOME_FAILURE);
    owner.rom_num = HD_HOME_REGISTRY_ROOM;
    CHECK(hd_home_purchase(&owner, 0, &output) == HD_HOME_FAILURE);
    CHECK(hd_home_purchase(&owner, 65, &output) == HD_HOME_FAILURE);
    owner.class = CARETAKER; CHECK(hd_home_purchase(&owner, 1, &output) == HD_HOME_FAILURE);
    owner.class = MAGE; owner.level = 6;
    CHECK(hd_home_purchase(&owner, 1, &output) == HD_HOME_CONFLICT);
}

static void guest_tests(void)
{
    static const char *names[9] = {"Beryl", "Cedric", "Dorian", "Elora", "Flora", "Gareth", "Helena", "Indra", "Jonah"};
    creature guest;
    unsigned i;
    reset(); buy();
    guest = owner; guest.first_obj = NULL;
    for (i = 0; i < 9; ++i) {
        strcpy(guest.name, names[i]); disk_write(&guest, &initial_receipts);
    }
    for (i = 0; i < 8; ++i) {
        mutation_start();
        CHECK(hd_home_guest_change(&owner, home.revision, names[i], 1, &output) == HD_HOME_OK);
        CHECK(output.revision == home.revision + 1 && output.guest_count == i + 1 && owner.gold == 150000);
        home = output;
    }
    mutation_start(); remember_disk();
    CHECK(hd_home_guest_change(&owner, home.revision, names[8], 1, &output) == HD_HOME_FAILURE);
    CHECK(hd_home_guest_change(&owner, home.revision, names[0], 1, &output) == HD_HOME_FAILURE);
    CHECK(hd_home_guest_change(&owner, home.revision, "Aster", 1, &output) == HD_HOME_FAILURE);
    CHECK(hd_home_guest_change(&owner, home.revision, "Missing", 1, &output) == HD_HOME_FAILURE);
    CHECK(hd_home_guest_change(&owner, home.revision - 1, names[0], 0, &output) == HD_HOME_CONFLICT);
    CHECK(hd_home_guest_change(&owner, home.revision, "bad/name", 1, &output) == HD_HOME_FAILURE);
    CHECK(hd_home_guest_change(&owner, home.revision, names[0], 2, &output) == HD_HOME_FAILURE);
    unchanged_disk();
    CHECK(hd_home_guest_change(&owner, home.revision, names[3], 0, &output) == HD_HOME_OK);
    CHECK(output.guest_count == 7 && !strcmp(output.guests[3], names[4]) && !output.guests[7][0]);
    home = output; committed = 0;
    preserve_other_receipts();
}

static object *nested_inventory(void)
{
    object *bag = item_new("satchel", 2), *gem = item_new("gem", 3);
    bag->type = CONTAINER; F_SET(bag, OCONTN);
    gem->parent_obj = bag; append_item(&bag->first_obj, gem);
    bag->parent_crt = &owner; append_item(&owner.first_obj, bag);
    disk_write(&owner, &initial_receipts);
    return bag;
}

static void vault_tests(void)
{
    object *bag, *item;
    hd_home_item listed[HD_HOME_STORAGE_NODES];
    creature snapshot, disk;
    hd_receipt_set set;
    otag *tag;
    unsigned nodes, i;
    int f;
    reset(); bag = nested_inventory(); buy(); owner.rom_num = HD_HOME_FIRST_ROOM;
    mutation_start();
    CHECK(hd_home_deposit(&owner, home.revision, bag, &output) == HD_HOME_OK);
    home = output; CHECK(!owner.first_obj && home.vault_count == 1 && home.revision == 2);
    CHECK(hd_home_vault_list(&home, listed, &nodes) == HD_HOME_OK && nodes == 2 &&
          !strcmp(listed[0].name, "satchel") && listed[0].nodes == 2 && listed[0].weight == 5);
    committed = 0; preserve_other_receipts();
    mutation_start();
    CHECK(hd_home_withdraw(&owner, home.revision, 1, &output) == HD_HOME_OK);
    CHECK(owner.first_obj && owner.first_obj->obj->first_obj && !output.vault_count && !output.vault_size);
    CHECK(owner.first_obj->obj->parent_crt == &owner &&
          owner.first_obj->obj->first_obj->obj->parent_obj == owner.first_obj->obj);
    home = output; committed = 0; preserve_other_receipts();

    /* Full failure/uncertain matrix conserves the old live object graph. */
    for (f = READ_FAIL; f <= ATOMIC_UNCERTAIN; ++f) {
        reset(); bag = nested_inventory(); buy(); owner.rom_num = HD_HOME_FIRST_ROOM;
        mutation_start(); snapshot = owner; tag = owner.first_obj; remember_disk(); fault = f;
        CHECK(hd_home_deposit(&owner, home.revision, bag, &output) ==
              (f == ATOMIC_UNCERTAIN ? HD_HOME_UNCERTAIN : HD_HOME_FAILURE));
        CHECK(!memcmp(&owner, &snapshot, sizeof owner) && owner.first_obj == tag && tag->obj == bag);
        fault = CLEAN; committed = 0;
        if (f == ATOMIC_UNCERTAIN) {
            disk_read(&disk, &set);
            CHECK(hd_home_read(owner.name, &output) == HD_HOME_OK && output.vault_count == 1);
            CHECK(raw_native(raw_buffer, HD_RAW_CAPACITY, &before_length));
        } else unchanged_disk();
    }
    for (i = 1; i <= 6; ++i) {
        reset(); bag = nested_inventory(); buy(); owner.rom_num = HD_HOME_FIRST_ROOM;
        mutation_start(); CHECK(hd_home_deposit(&owner, home.revision, bag, &output) == HD_HOME_OK); home = output;
        mutation_start(); snapshot = owner; remember_disk(); fail_allocation = i;
        CHECK(hd_home_withdraw(&owner, home.revision, 1, &output) == HD_HOME_FAILURE);
        CHECK(!memcmp(&owner, &snapshot, sizeof owner) && atomic_calls == 0); unchanged_disk();
        fail_allocation = 0;
    }

    /* A withdrawal cannot remove the durable copy until the carried copy is
     * durably present. An uncertain commit leaves the caller's memory alone. */
    for (f = READ_FAIL; f <= ATOMIC_UNCERTAIN; ++f) {
        size_t native;
        int carried;
        reset(); bag = nested_inventory(); buy(); owner.rom_num = HD_HOME_FIRST_ROOM;
        mutation_start(); CHECK(hd_home_deposit(&owner, home.revision, bag, &output) == HD_HOME_OK); home = output;
        mutation_start(); snapshot = owner; remember_disk(); fault = f;
        CHECK(hd_home_withdraw(&owner, home.revision, 1, &output) ==
              (f == ATOMIC_UNCERTAIN ? HD_HOME_UNCERTAIN : HD_HOME_FAILURE));
        CHECK(!memcmp(&owner, &snapshot, sizeof owner) && !owner.first_obj);
        fault = CLEAN; committed = 0;
        if (f == ATOMIC_UNCERTAIN) {
            disk_read(&disk, &set);
            CHECK(hd_home_read(owner.name, &output) == HD_HOME_OK && !output.vault_count);
            CHECK(raw_native(raw_buffer, HD_RAW_CAPACITY, &native));
            memcpy(&carried, raw_buffer + sizeof(creature), sizeof carried);
            CHECK(carried == 1);
            CHECK(native == sizeof(creature) + sizeof(int) + 2U * (sizeof(object) + sizeof(int)));
        } else unchanged_disk();
    }

    reset(); bag = nested_inventory(); buy(); owner.rom_num = HD_HOME_FIRST_ROOM;
    mutation_start(); CHECK(hd_home_deposit(&owner, home.revision, bag, &output) == HD_HOME_OK); home = output;
    mutation_start(); owner.strength = 0; owner.class = MAGE;
    item = item_new("stone", 19); item->parent_crt = &owner; append_item(&owner.first_obj, item);
    remember_disk(); CHECK(hd_home_withdraw(&owner, home.revision, 1, &output) == HD_HOME_FAILURE); unchanged_disk();
    owner.strength = 13;
    CHECK(hd_home_withdraw(&owner, home.revision, 0, &output) == HD_HOME_FAILURE);
    CHECK(hd_home_withdraw(&owner, home.revision, 2, &output) == HD_HOME_FAILURE);
    owner.rom_num = HD_HOME_FIRST_ROOM + 1;
    CHECK(hd_home_withdraw(&owner, home.revision, 1, &output) == HD_HOME_FAILURE);

    /* Native count_inv would silently cut off entry 81; reject before commit,
     * counting worn gear as a save slot while leaving it equipped in memory. */
    reset(); bag = nested_inventory(); buy(); owner.rom_num = HD_HOME_FIRST_ROOM;
    mutation_start(); CHECK(hd_home_deposit(&owner, home.revision, bag, &output) == HD_HOME_OK); home = output;
    for (i = 0; i < 79; ++i) {
        item = item_new("feather", 0); item->parent_crt = &owner; append_item(&owner.first_obj, item);
    }
    owner.ready[0] = item_new("hat", 0); owner.ready[0]->parent_crt = &owner;
    F_SET(owner.ready[0], OWEARS);
    mutation_start(); remember_disk();
    CHECK(hd_home_withdraw(&owner, home.revision, 1, &output) == HD_HOME_FAILURE);
    CHECK(atomic_calls == 0 && owner.ready[0] && F_ISSET(owner.ready[0], OWEARS)); unchanged_disk();
    item = owner.ready[0]; owner.ready[0] = NULL; home_free_item(item);
    CHECK(hd_home_withdraw(&owner, home.revision, 1, &output) == HD_HOME_OK);
    committed = 0; disk_read(&disk, &set);
    {
        int carried;
        memcpy(&carried, raw_buffer + sizeof(creature), sizeof carried);
        CHECK(carried == 80);
    }
}

static void policy_tests(void)
{
    const unsigned forbidden[] = {OPERMT, OPERM2, OTEMPP, ONOTAK, OSCENE, OWEARS};
    object *bag, *item;
    unsigned i, nodes;
    hd_home_item listed[HD_HOME_STORAGE_NODES];
    reset(); bag = nested_inventory(); buy(); owner.rom_num = HD_HOME_FIRST_ROOM;
    mutation_start(); remember_disk();
    for (i = 0; i < sizeof forbidden / sizeof forbidden[0]; ++i) {
        F_SET(bag->first_obj->obj, forbidden[i]);
        CHECK(hd_home_deposit(&owner, home.revision, bag, &output) == HD_HOME_FAILURE);
        F_CLR(bag->first_obj->obj, forbidden[i]);
    }
    bag->first_obj->obj->questnum = 3;
    CHECK(hd_home_deposit(&owner, home.revision, bag, &output) == HD_HOME_FAILURE);
    bag->first_obj->obj->questnum = 0; bag->first_obj->obj->type = MONEY;
    CHECK(hd_home_deposit(&owner, home.revision, bag, &output) == HD_HOME_FAILURE);
    bag->first_obj->obj->type = MISC;
    CHECK(hd_home_deposit(&owner, home.revision, bag->first_obj->obj, &output) == HD_HOME_FAILURE);
    unchanged_disk();
    /* Twenty total objects includes the nested gem and its container. */
    for (i = 2; i < 20; ++i) {
        item = item_new("bead", 1); item->parent_obj = bag; append_item(&bag->first_obj, item);
    }
    CHECK(hd_home_deposit(&owner, home.revision, bag, &output) == HD_HOME_OK); home = output;
    CHECK(hd_home_vault_list(&home, listed, &nodes) == HD_HOME_OK && nodes == 20 && home.vault_count == 1);
    mutation_start(); item = item_new("extra", 1); item->parent_crt = &owner; append_item(&owner.first_obj, item);
    CHECK(hd_home_deposit(&owner, home.revision, item, &output) == HD_HOME_FAILURE);
    CHECK(owner.first_obj->obj == item);

    reset(); buy(); owner.rom_num = HD_HOME_FIRST_ROOM; mutation_start();
    bag = item_new("chain", 1); bag->parent_crt = &owner; append_item(&owner.first_obj, bag);
    item = bag;
    for (i = 1; i < 9; ++i) {
        object *child = item_new("nested", 1); child->parent_obj = item;
        append_item(&item->first_obj, child); item = child;
    }
    CHECK(hd_home_deposit(&owner, home.revision, bag, &output) == HD_HOME_FAILURE);
}

static void directory_tests(void)
{
    char names[HD_HOME_PLOT_COUNT][HD_HOME_NAME_BYTES], untouched_names[sizeof names];
    creature other;
    hd_receipt_set set;
    int fd;
    reset(); buy(); committed = 0;
    other = owner; other.first_obj = NULL; strcpy(other.name, "Beryl");
    set = initial_receipts; set.home_size = hd_home_record_encode(&home, set.home, sizeof set.home);
    disk_write(&other, &set);
    memset(names, 0x42, sizeof names); memcpy(untouched_names, names, sizeof names);
    CHECK(hd_home_directory(names) == HD_HOME_FAILURE && !memcmp(names, untouched_names, sizeof names));
    CHECK(!unlink("player/Beryl"));
    CHECK(!symlink("Aster", "player/Beryl"));
    CHECK(hd_home_directory(names) == HD_HOME_FAILURE); CHECK(!unlink("player/Beryl"));
    CHECK(!link("player/Aster", "player/Beryl"));
    CHECK(hd_home_directory(names) == HD_HOME_FAILURE); CHECK(!unlink("player/Beryl"));
    fd = open("player/Beryl", O_CREAT | O_WRONLY, 0600); CHECK(fd >= 0 && write(fd, "bad", 3) == 3); close(fd);
    CHECK(hd_home_directory(names) == HD_HOME_FAILURE); CHECK(!unlink("player/Beryl"));
    CHECK(hd_home_directory(names) == HD_HOME_OK && !strcmp(names[0], "Aster"));
}

static void numbered_name(char name[HD_HOME_NAME_BYTES], unsigned number)
{
    unsigned i;
    memcpy(name, "Playeraaaa", 11);
    for (i = 0; i < 4; ++i) { name[9 - i] = (char)('a' + number % 26U); number /= 26U; }
    CHECK(!number);
}

static void directory_capacity_tests(void)
{
    char names[HD_HOME_PLOT_COUNT][HD_HOME_NAME_BYTES], path[100];
    creature other;
    object *container, *item;
    struct stat st;
    size_t bytes, record_bytes;
    unsigned i;
    int fd;
    reset();
    other = owner;
    /* Exactly 4,096 valid player records pass; the next one fails closed. */
    for (i = 0; i < HD_HOME_SCAN_PLAYERS - 1U; ++i) {
        numbered_name(other.name, i); disk_write(&other, &initial_receipts);
    }
    CHECK(hd_home_directory(names) == HD_HOME_OK);
    numbered_name(other.name, i); disk_write(&other, &initial_receipts);
    CHECK(hd_home_directory(names) == HD_HOME_FAILURE);
    mutation_start(); remember_disk();
    CHECK(hd_home_purchase(&owner, 1, &output) == HD_HOME_FAILURE && !atomic_calls); unchanged_disk();

    /* The directory-entry budget includes . and .. and harmless temp names. */
    reset();
    for (i = 0; i < HD_HOME_SCAN_ENTRIES - 3U; ++i) {
        snprintf(path, sizeof path, "player/.ignored-%u", i);
        fd = open(path, O_CREAT | O_EXCL | O_WRONLY, 0600); CHECK(fd >= 0 && !close(fd));
    }
    CHECK(hd_home_directory(names) == HD_HOME_OK);
    fd = open("player/.one-too-many", O_CREAT | O_EXCL | O_WRONLY, 0600); CHECK(fd >= 0 && !close(fd));
    CHECK(hd_home_directory(names) == HD_HOME_FAILURE);

    /* Real valid native payloads cross the aggregate compressed-byte budget
     * before either name or entry limit. This harness uses identity compression. */
    reset();
    CHECK(!stat("player/Aster", &st)); bytes = (size_t)st.st_size;
    other = owner; container = item_new("container", 0);
    append_item(&other.first_obj, container);
    for (i = 1; i < HD_TREE_LIMIT; ++i) {
        item = item_new("content", 0); item->parent_obj = container; append_item(&container->first_obj, item);
    }
    numbered_name(other.name, 0); disk_write(&other, &initial_receipts);
    CHECK(!stat("player/Playeraaaa", &st)); record_bytes = (size_t)st.st_size; bytes += record_bytes;
    for (i = 1; record_bytes <= HD_HOME_SCAN_BYTES - bytes; ++i) {
        CHECK(i + 1U < HD_HOME_SCAN_PLAYERS);
        numbered_name(other.name, i); disk_write(&other, &initial_receipts); bytes += record_bytes;
    }
    CHECK(hd_home_directory(names) == HD_HOME_OK);
    numbered_name(other.name, i); disk_write(&other, &initial_receipts);
    CHECK(hd_home_directory(names) == HD_HOME_FAILURE);
    clear_inventory(&other);
    reset();
}

static void travel_tests(void)
{
    reset();
    CHECK(hd_home_travel_ready(&owner) == HD_HOME_OK);
    companion_block = 1; CHECK(hd_home_travel_ready(&owner) == HD_HOME_FAILURE); companion_block = 0;
    spawn_idle = 0; CHECK(hd_home_travel_ready(&owner) == HD_HOME_FAILURE); spawn_idle = 1;
    CHECK(!hd_receipt_add(&initial_receipts, "ffffffffffffffffffffffffffffff79",
                         "0000000000000000000000000000000000000000000000000000000000000000"));
    CHECK(!hd_receipt_add(&initial_receipts, hd79_mount_a_id,
                         "0000000000000000000000000000000000000000000000000000000000000000"));
    disk_write(&owner, &initial_receipts);
    CHECK(hd_home_travel_ready(&owner) == HD_HOME_OK);
    riding = 1; CHECK(hd_home_travel_ready(&owner) == HD_HOME_FAILURE); riding = 0;
    mount_bad = 1; CHECK(hd_home_travel_ready(&owner) == HD_HOME_FAILURE); mount_bad = 0;
    breath_bad = 1; CHECK(hd_home_travel_ready(&owner) == HD_HOME_FAILURE);
}

#ifdef HD_CLAN_EXPEDITIONS
static void clan_vault_receipt_tests(void)
{
    creature disk;
    hd_receipt_set set;
    unsigned long serial;
    reset();
    CHECK(hd_clan_vault_receipt(owner.name, &serial) && serial == 0);
    remember_disk();
    fault = ATOMIC_FAIL;
    CHECK(hd_clan_vault_gold(&owner, 0, -1200) == HD_HOME_FAILURE);
    CHECK(owner.gold == 250000); unchanged_disk();
    fault = CLEAN; mutation_start();
    CHECK(hd_clan_vault_gold(&owner, 0, -1200) == HD_HOME_OK && owner.gold == 248800);
    committed = 0;
    disk_read(&disk, &set);
    CHECK(disk.gold == 248800 && hd_clan_vault_receipt(owner.name, &serial) && serial == 1);
    CHECK(set.count == initial_receipts.count + 1);
    CHECK(hd79_mount_find(&set, initial_receipts.entries[0].claim_id) >= 0);
    CHECK(set.roster_size == initial_receipts.roster_size &&
          !memcmp(set.roster, initial_receipts.roster, set.roster_size));
    mutation_start(); remember_disk();
    CHECK(hd_clan_vault_gold(&owner, 0, -1200) == HD_HOME_CONFLICT && owner.gold == 248800);
    unchanged_disk();
    fault = ATOMIC_UNCERTAIN;
    CHECK(hd_clan_vault_gold(&owner, 1, 1200) == HD_HOME_UNCERTAIN && owner.gold == 248800);
    committed = 0; fault = CLEAN;
    disk_read(&disk, &set);
    CHECK(disk.gold == 250000 && hd_clan_vault_receipt(owner.name, &serial) && serial == 2);
}
#endif

int main(int argc, char **argv)
{
    CHECK(argc == 2 && !chdir(argv[1]));
    purchase_tests(); guest_tests(); vault_tests(); policy_tests(); directory_tests();
    directory_capacity_tests(); travel_tests();
#ifdef HD_CLAN_EXPEDITIONS
    clan_vault_receipt_tests();
#endif
    clear_inventory(&owner);
    printf("Home store: %u checks passed.\n", checks);
    return 0;
}
