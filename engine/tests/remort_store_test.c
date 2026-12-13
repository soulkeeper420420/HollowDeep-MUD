/* Exercise the real remort transaction with native creature types and
 * controlled existing-store boundaries. Never open a native character save.
 */
#define _GNU_SOURCE
#include "mstruct.h"
#include "hollowdeep_remort.h"
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

#define HD_STORE_FAILURE (-1)
#define HD_STORE_UNCERTAIN (-2)
#define HD_STORE_OK 0
#define HD_SNAPSHOT_ERROR (-1)
#define HD_SNAPSHOT_OK 0
#define HD_SNAPSHOT_UNCERTAIN 1
#define HD_RAW_CAPACITY 100000U
#define HD_PLAYER_COMPRESSED_LIMIT 49999U
#define HD_RECEIPT_MAX 64U
/* The store include only changes an existing entry. The extra roster bytes
 * deliberately contain nonzero data to detect accidental trailer loss. */
typedef struct hd_receipt_entry {
    char claim_id[33], manifest_sha256[65];
} hd_receipt_entry;
typedef struct hd_receipt_set {
    size_t count, roster_size;
    unsigned char roster[256];
    hd_receipt_entry entries[HD_RECEIPT_MAX];
} hd_receipt_set;

static const char life_id[] = "ffffffffffffffffffffffffffffff74";
static const char first_life[] =
    "a74b000000000000000000000000000000000000000000000000000000000000";
static const char pet_id[] = "ffffffffffffffffffffffffffffff76";
static const char conjure_id[] = "ffffffffffffffffffffffffffffff77";
static const char breath_id[] = "ffffffffffffffffffffffffffffff79";
static const char hd79_mount_a_id[] = "ffffffffffffffffffffffffffffff80";
static const char hd79_mount_b_id[] = "ffffffffffffffffffffffffffffff81";
#define HD79_MOUNT_PRESENCE_ID "ffffffffffffffffffffffffffffff82"
#define HD79_AD_DEATH_RECEIPT_ID "ffffffffffffffffffffffffffffff83"
#define HD79_AD_SPAWN_JOURNAL_ID "ffffffffffffffffffffffffffffff84"
#define HD79_MOUNT_MAX_OWNED 6U
#define HD_ROSTER_CAP 12U
typedef struct {
    size_t count;
    struct { unsigned hpcur; } pets[HD_ROSTER_CAP];
} hd_pet_roster;
typedef struct { unsigned hpcur; } hd_pet_state;
typedef struct { unsigned active; } hd_conjure_state;
typedef struct { char epoch[25]; } hd_breath_record;
typedef struct {
    unsigned count, active_id;
    struct { unsigned stabled; } entries[HD79_MOUNT_MAX_OWNED];
} hd79_mount_roster;
typedef struct { unsigned active_id; } hd79_mount_presence;
typedef struct { unsigned dead_mask; } hd79_ad_death_receipt;
enum fault {
    CLEAN, ALLOC_FIRST, ALLOC_SECOND, RESET_REJECTED, SIZE_REJECTED,
    READ_REJECTED, READ_ABSENT, SHORT_RECORD, SERIALIZE_REJECTED,
    SERIALIZE_SHORT, SERIALIZE_LONG, ENCODE_REJECTED, COMPRESS_REJECTED,
    COMPRESS_ZERO, COMPRESS_OVERSIZE, SNAPSHOT_REJECTED, SNAPSHOT_UNCERTAIN,
    ROSTER_INVALID, PET_INVALID, CONJURE_INVALID, BREATH_INVALID,
    MOUNT_INVALID, DEATH_INVALID, RESET_STAFF, RESET_LEVEL, RESET_IDENTITY,
    RESET_EXPERIENCE, RESET_CLASS
};
static enum fault fault;
static unsigned checks, allocations, reads, builds, serializations, encodings,
    compressions, snapshots;
static int fixture_remorts, require_lock, path_available = 1;
static unsigned roster_count, roster_alive, pet_hp, conjure_active;
static unsigned mount_count, mount_active, mount_stabled, mount_dead;
static creature owner, disk_character, serialized_character, reset_character;
static object carried;
static otag inventory;
static hd_receipt_set disk_receipts;
static hd_remort_choice choice;

#define CHECK(condition) do { \
    if (!(condition)) { \
        fprintf(stderr, "Remort store check failed at line %d: %s\n", __LINE__, #condition); \
        exit(1); \
    } \
    ++checks; \
} while (0)

static int valid_name(const char *name)
{
    size_t i;
    if (!name || name[0] < 'A' || name[0] > 'Z') return 0;
    for (i = 1; i < 20; ++i) {
        if (!name[i]) return i >= 2;
        if (!((name[i] >= 'A' && name[i] <= 'Z') ||
                (name[i] >= 'a' && name[i] <= 'z'))) return 0;
    }
    return 0;
}

static int native_name(const char *candidate, const char *name)
{
    size_t length = strlen(name);
    return candidate && length < 80 && !memcmp(candidate, name, length) &&
        candidate[length] == '\0';
}

static void lock_state(int held)
{
    int descriptor, result;
    if (!path_available) return;
    descriptor = open(PLAYERPATH, O_RDONLY | O_DIRECTORY | O_NOFOLLOW);
    CHECK(descriptor >= 0);
    errno = 0;
    result = flock(descriptor, LOCK_EX | LOCK_NB);
    if (held) CHECK(result < 0 && (errno == EWOULDBLOCK || errno == EAGAIN));
    else CHECK(result == 0);
    close(descriptor);
}

/* Reset construction has its own native behavior suite. Here it is a spy:
 * the transaction must serialize this exact candidate, not the old owner. */
int hd_remort_build_reset(const creature *live, const hd_remort_choice *selected,
                          creature *staged)
{
    ++builds;
    CHECK(live == &owner && selected == &choice);
    if (fault == RESET_REJECTED) return -1;
    *staged = *live;
    staged->class = (char)selected->class_id;
    staged->level = 1;
    staged->experience = 0;
    staged->rom_num = 1;
    staged->hpcur = staged->hpmax = 23;
    staged->mpcur = staged->mpmax = 11;
    memset(staged->spells, 0, sizeof(staged->spells));
    if (fault == RESET_STAFF) staged->class = DM;
    if (fault == RESET_LEVEL) staged->level = 2;
    if (fault == RESET_IDENTITY) strcpy(staged->name, "Another");
    if (fault == RESET_EXPERIENCE) staged->experience = 1;
    if (fault == RESET_CLASS) staged->class = CLERIC;
    reset_character = *staged;
    return 0;
}

static int native_size(creature *staged, size_t *size)
{
    CHECK(!memcmp(staged, &reset_character, sizeof(*staged)));
    if (fault == SIZE_REJECTED) return -1;
    *size = sizeof(creature) + sizeof(int);
    return 0;
}

static int read_record(const char *name, unsigned char *raw, size_t *size,
                       size_t *native, hd_receipt_set *receipts)
{
    ++reads;
    CHECK(!strcmp(name, owner.name));
    if (require_lock) lock_state(1);
    if (fault == READ_REJECTED) return -1;
    if (fault == READ_ABSENT) return 1;
    memcpy(raw, &disk_character, sizeof(disk_character));
    *native = fault == SHORT_RECORD ? sizeof(creature) - 1 : sizeof(creature) + sizeof(int);
    *size = *native + sizeof(*receipts);
    *receipts = disk_receipts;
    return 0;
}

static int life_remorts(const hd_receipt_set *receipts)
{
    CHECK(receipts->count <= HD_RECEIPT_MAX);
    return fixture_remorts;
}

static int hd_roster_decode(const unsigned char *wire, size_t length, hd_pet_roster *out)
{
    unsigned i;
    CHECK(length == disk_receipts.roster_size);
    CHECK(!memcmp(wire, disk_receipts.roster, length));
    if (fault == ROSTER_INVALID) return -1;
    out->count = roster_count;
    for (i = 0; i < HD_ROSTER_CAP; ++i)
        out->pets[i].hpcur = !!(roster_alive & (1U << i));
    return 0;
}

static int pet_decode(const char *wire, hd_pet_state *out)
{
    CHECK(strlen(wire) == 64);
    if (fault == PET_INVALID) return -1;
    out->hpcur = pet_hp;
    return 0;
}

static int cj_decode(const char *wire, hd_conjure_state *out)
{
    CHECK(strlen(wire) == 64);
    if (fault == CONJURE_INVALID) return -1;
    out->active = conjure_active;
    return 0;
}

static int hd79_mount_find(const hd_receipt_set *set, const char *id)
{
    size_t i;
    for (i = 0; i < set->count; ++i)
        if (!strcmp(set->entries[i].claim_id, id)) return (int)i;
    return -1;
}

static int hd_breath_entry(const hd_receipt_set *set)
{
    return hd79_mount_find(set, breath_id);
}

static int hd_breath_record_decode(const char *wire, hd_breath_record *out)
{
    CHECK(strlen(wire) == 64);
    if (fault == BREATH_INVALID) return -1;
    strcpy(out->epoch, "111111111111111111111111");
    return 0;
}

static int hd79_ad_four_snapshot(const hd_receipt_set *set, const char *epoch,
                                 hd79_mount_roster *roster,
                                 hd79_mount_presence *position,
                                 hd79_ad_death_receipt *death)
{
    unsigned i;
    CHECK(!strcmp(epoch, "111111111111111111111111"));
    if (fault == MOUNT_INVALID || hd79_mount_find(set, hd79_mount_a_id) < 0 ||
            hd79_mount_find(set, hd79_mount_b_id) < 0 ||
            hd79_mount_find(set, HD79_MOUNT_PRESENCE_ID) < 0 ||
            hd79_mount_find(set, HD79_AD_DEATH_RECEIPT_ID) < 0) return -1;
    memset(roster, 0, sizeof(*roster));
    roster->count = mount_count;
    roster->active_id = position->active_id = mount_active;
    for (i = 0; i < HD79_MOUNT_MAX_OWNED; ++i)
        roster->entries[i].stabled = !!(mount_stabled & (1U << i));
    death->dead_mask = mount_dead;
    return 0;
}

static int hd79_ad_spawn_idle_in(const hd_receipt_set *set)
{
    int slot = hd79_mount_find(set, HD79_AD_SPAWN_JOURNAL_ID);
    return slot < 0 || !strcmp(set->entries[slot].manifest_sha256,
        "0000000000000000000000000000000000000000000000000000000000000000");
}

static int hd79_ad_spawn_wire(const hd79_mount_roster *roster,
                             const hd79_mount_presence *position,
                             unsigned id, char wire[65])
{
    CHECK(position->active_id == roster->active_id);
    if (roster->active_id || !id || id > roster->count ||
            roster->entries[id - 1].stabled) return -1;
    return snprintf(wire, 65, "%064x", id) == 64 ? 0 : -1;
}

static int hd79_ad_death_action_eligible(const hd79_mount_roster *roster,
                                        const hd79_ad_death_receipt *death, unsigned id)
{
    CHECK(id > 0 && id <= roster->count);
    if (fault == DEATH_INVALID) return -1;
    return !(death->dead_mask & (1U << (id - 1)));
}

static int write_crt_to_mem(char *raw, creature *staged, int flags)
{
    int zero = 0;
    ++serializations;
    CHECK(flags == 0);
    CHECK(!memcmp(staged, &reset_character, sizeof(*staged)));
    lock_state(1);
    if (fault == SERIALIZE_REJECTED) return -1;
    serialized_character = *staged;
    memcpy(raw, staged, sizeof(*staged));
    memcpy(raw + sizeof(*staged), &zero, sizeof(zero));
    return (int)(sizeof(*staged) + sizeof(zero)) +
        (fault == SERIALIZE_SHORT ? -1 : fault == SERIALIZE_LONG ? 1 : 0);
}

static int hd_receipt_encode(unsigned char *raw, size_t capacity, size_t native,
                             const hd_receipt_set *receipts, size_t *total)
{
    ++encodings;
    lock_state(1);
    CHECK(native == sizeof(creature) + sizeof(int));
    CHECK(capacity >= native + sizeof(*receipts));
    if (fault == ENCODE_REJECTED) return -1;
    memcpy(raw + native, receipts, sizeof(*receipts));
    *total = native + sizeof(*receipts);
    return 0;
}

static int hd_compress_bounded(char *raw, char *packed, int size, int capacity)
{
    ++compressions;
    lock_state(1);
    CHECK(size == (int)(sizeof(creature) + sizeof(int) + sizeof(hd_receipt_set)));
    CHECK(capacity == (int)HD_PLAYER_COMPRESSED_LIMIT && size <= capacity);
    if (fault == COMPRESS_REJECTED) return -1;
    if (fault == COMPRESS_ZERO) return 0;
    if (fault == COMPRESS_OVERSIZE) return capacity + 1;
    memcpy(packed, raw, (size_t)size);
    return size;
}

static int hd_atomic_player_snapshot(const char *directory, const char *name,
                                     const unsigned char *packed, size_t size)
{
    ++snapshots;
    lock_state(1);
    CHECK(!strcmp(directory, PLAYERPATH) && !strcmp(name, owner.name));
    CHECK(size == sizeof(creature) + sizeof(int) + sizeof(hd_receipt_set));
    if (fault == SNAPSHOT_REJECTED) return HD_SNAPSHOT_ERROR;
    memcpy(&disk_character, packed, sizeof(disk_character));
    memcpy(&disk_receipts, packed + sizeof(creature) + sizeof(int), sizeof(disk_receipts));
    ++fixture_remorts;
    return fault == SNAPSHOT_UNCERTAIN ? HD_SNAPSHOT_UNCERTAIN : HD_SNAPSHOT_OK;
}

static void *test_malloc(size_t size)
{
    ++allocations;
    if ((fault == ALLOC_FIRST && allocations == 1) ||
            (fault == ALLOC_SECOND && allocations == 2)) return NULL;
    return malloc(size);
}

#define malloc test_malloc
#include "hd_remort_store.inc"
#undef malloc

static void entry(hd_receipt_entry *item, const char *id, char digit)
{
    snprintf(item->claim_id, sizeof(item->claim_id), "%s", id);
    memset(item->manifest_sha256, digit, sizeof(item->manifest_sha256) - 1);
    item->manifest_sha256[64] = '\0';
}

static void reset(void)
{
    unsigned i;
    memset(&owner, 0, sizeof(owner));
    memset(&carried, 0, sizeof(carried));
    memset(&inventory, 0, sizeof(inventory));
    memset(&disk_receipts, 0, sizeof(disk_receipts));
    memset(&choice, 0, sizeof(choice));
    strcpy(owner.name, "Remorttest");
    owner.type = PLAYER;
    owner.class = MAGE;
    owner.level = 60;
    owner.gold = 57842;
    owner.experience = 13749950;
    owner.hpcur = owner.hpmax = 251;
    owner.mpcur = owner.mpmax = 191;
    owner.rom_num = 128;
    owner.fd = 4;
    owner.race = HUMAN;
    owner.alignment = -100;
    owner.proficiency[0] = 7846;
    owner.proficiency[4] = 123;
    owner.realm[2] = 9823;
    memset(owner.spells, 0x73, sizeof(owner.spells));
    memset(owner.quests, 0x59, sizeof(owner.quests));
    strcpy(carried.name, "keepsake");
    carried.parent_crt = &owner;
    inventory.obj = &carried;
    owner.first_obj = &inventory;
    disk_character = owner;
    choice.class_id = FIGHTER;
    for (i = 0; i < 5; ++i) choice.stats[i] = 13;
    disk_receipts.count = 3;
    disk_receipts.roster_size = sizeof(disk_receipts.roster);
    for (i = 0; i < sizeof(disk_receipts.roster); ++i)
        disk_receipts.roster[i] = (unsigned char)(i ^ 0x59);
    entry(&disk_receipts.entries[0], "00000000000000000000000000000001", '1');
    entry(&disk_receipts.entries[1], life_id, '0');
    strcpy(disk_receipts.entries[1].manifest_sha256, first_life);
    entry(&disk_receipts.entries[2], "ffffffffffffffffffffffffffffff8f", '0');
    strcpy(disk_receipts.entries[2].manifest_sha256,
           "4844524700000001000000140000000000000000000000030000000000000000");
    allocations = reads = builds = serializations = encodings = compressions = snapshots = 0;
    fixture_remorts = 0;
    roster_count = roster_alive = pet_hp = conjure_active = 0;
    mount_count = 2;
    mount_active = mount_dead = 0;
    mount_stabled = 3;
    fault = CLEAN;
    require_lock = 1;
}

static void mount_records(void)
{
    disk_receipts.count = 8;
    entry(&disk_receipts.entries[3], breath_id, '3');
    entry(&disk_receipts.entries[4], hd79_mount_a_id, '4');
    entry(&disk_receipts.entries[5], hd79_mount_b_id, '5');
    entry(&disk_receipts.entries[6], HD79_MOUNT_PRESENCE_ID, '6');
    entry(&disk_receipts.entries[7], HD79_AD_DEATH_RECEIPT_ID, '7');
}

static void spawn_record(unsigned id)
{
    disk_receipts.count = 9;
    entry(&disk_receipts.entries[8], HD79_AD_SPAWN_JOURNAL_ID, '0');
    snprintf(disk_receipts.entries[8].manifest_sha256, 65, "%064x", id);
}

static void invoke(int expected_status, int expected_count)
{
    creature before = owner, previous_disk = disk_character, output, untouched;
    hd_receipt_set previous_receipts = disk_receipts, expected_receipts;
    object before_item = carried;
    otag before_link = inventory;
    unsigned before_snapshots = snapshots;
    int old_count = fixture_remorts, result;
    size_t i;
    memset(&output, 0xa5, sizeof(output));
    untouched = output;
    result = hd_store_remort(owner.name, &owner, &choice, expected_count, &output);
    CHECK(result == expected_status);
    CHECK(!memcmp(&owner, &before, sizeof(owner)));
    CHECK(!memcmp(&carried, &before_item, sizeof(carried)));
    CHECK(!memcmp(&inventory, &before_link, sizeof(inventory)));
    lock_state(0);
    if (result == HD_STORE_OK || result == HD_STORE_UNCERTAIN) {
        CHECK(snapshots == before_snapshots + 1);
        CHECK(fixture_remorts == old_count + 1);
        CHECK(!memcmp(&output, &reset_character, sizeof(output)));
        CHECK(!memcmp(&disk_character, &reset_character, sizeof(disk_character)));
        expected_receipts = previous_receipts;
        for (i = 0; i < expected_receipts.count; ++i)
            if (!strcmp(expected_receipts.entries[i].claim_id, life_id))
                snprintf(expected_receipts.entries[i].manifest_sha256 + 56, 9, "%08x",
                         (unsigned)(expected_count + 1));
        CHECK(!memcmp(&disk_receipts, &expected_receipts, sizeof(disk_receipts)));
        CHECK(output.gold == before.gold && output.first_obj == before.first_obj);
        CHECK(!memcmp(output.quests, before.quests, sizeof(output.quests)));
        CHECK(!memcmp(output.proficiency, before.proficiency, sizeof(output.proficiency)));
        CHECK(!memcmp(output.realm, before.realm, sizeof(output.realm)));
    } else {
        CHECK(!memcmp(&output, &untouched, sizeof(output)));
        CHECK(!memcmp(&disk_character, &previous_disk, sizeof(disk_character)));
        CHECK(!memcmp(&disk_receipts, &previous_receipts, sizeof(disk_receipts)));
        CHECK(fixture_remorts == old_count);
        CHECK(snapshots == before_snapshots + (fault == SNAPSHOT_REJECTED ? 1U : 0U));
    }
}

static void read_status(int result, int count, int blocked)
{
    hd_remort_record output = {1234567, 7654321}, before = output;
    creature previous_disk = disk_character;
    hd_receipt_set previous_receipts = disk_receipts;
    unsigned before_writes = snapshots;
    require_lock = 0;
    CHECK(hd_store_remort_read(owner.name, &output) == result);
    if (result == HD_STORE_OK) CHECK(output.remorts == count && output.blocked == blocked);
    else CHECK(!memcmp(&output, &before, sizeof(output)));
    CHECK(!memcmp(&disk_character, &previous_disk, sizeof(disk_character)));
    CHECK(!memcmp(&disk_receipts, &previous_receipts, sizeof(disk_receipts)));
    CHECK(snapshots == before_writes && serializations == 0 && encodings == 0);
    require_lock = 1;
}

int main(int argc, char **argv)
{
    unsigned i;
    enum fault faults[] = {ALLOC_FIRST, ALLOC_SECOND, RESET_REJECTED, SIZE_REJECTED,
        READ_REJECTED, READ_ABSENT, SHORT_RECORD, SERIALIZE_REJECTED, SERIALIZE_SHORT,
        SERIALIZE_LONG, ENCODE_REJECTED, COMPRESS_REJECTED, COMPRESS_ZERO,
        COMPRESS_OVERSIZE, SNAPSHOT_REJECTED, RESET_STAFF, RESET_LEVEL,
        RESET_IDENTITY, RESET_EXPERIENCE, RESET_CLASS};
    creature output;
    CHECK(argc == 2 && chdir(argv[1]) == 0);
    CHECK(mkdir(PLAYERPATH, 0700) == 0);

    reset(); read_status(HD_STORE_OK, 0, HD_REMORT_BLOCK_NONE);
    reset(); fault = READ_REJECTED; read_status(HD_STORE_FAILURE, 0, 0);
    reset(); fault = READ_ABSENT; read_status(HD_STORE_FAILURE, 0, 0);
    reset(); fault = SHORT_RECORD; read_status(HD_STORE_FAILURE, 0, 0);
    reset(); fault = ALLOC_FIRST; read_status(HD_STORE_FAILURE, 0, 0);
    reset(); disk_receipts.count = 0;
    read_status(HD_STORE_OK, -1, HD_REMORT_BLOCK_UNVERIFIED);
    invoke(HD_STORE_FAILURE, 0);
    reset(); fixture_remorts = -2; read_status(HD_STORE_FAILURE, 0, 0);
    invoke(HD_STORE_FAILURE, 0);
    reset(); disk_receipts.entries[2] = disk_receipts.entries[1];
    read_status(HD_STORE_FAILURE, 0, 0); invoke(HD_STORE_FAILURE, 0);
    reset(); disk_receipts.count = HD_RECEIPT_MAX + 1;
    read_status(HD_STORE_FAILURE, 0, 0); invoke(HD_STORE_FAILURE, 0);
    for (i = 0; i < 2; ++i) {
        reset();
        strcpy(disk_receipts.entries[2].claim_id, i ?
               "ffffffffffffffffffffffffffffff78" : "ffffffffffffffffffffffffffffff75");
        read_status(HD_STORE_OK, 0, HD_REMORT_BLOCK_ARCHETYPE);
        invoke(HD_STORE_FAILURE, 0);
    }
    reset(); fault = ROSTER_INVALID;
    read_status(HD_STORE_FAILURE, 0, 0); invoke(HD_STORE_FAILURE, 0);
    reset(); roster_count = 1; roster_alive = 1;
    read_status(HD_STORE_OK, 0, HD_REMORT_BLOCK_COMPANION); invoke(HD_STORE_FAILURE, 0);
    reset(); roster_count = 1;
    read_status(HD_STORE_OK, 0, HD_REMORT_BLOCK_NONE); invoke(HD_STORE_OK, 0);
    reset(); roster_count = HD_ROSTER_CAP + 1;
    read_status(HD_STORE_FAILURE, 0, 0); invoke(HD_STORE_FAILURE, 0);
    reset(); strcpy(disk_receipts.entries[2].claim_id, pet_id); pet_hp = 30;
    read_status(HD_STORE_OK, 0, HD_REMORT_BLOCK_COMPANION); invoke(HD_STORE_FAILURE, 0);
    reset(); strcpy(disk_receipts.entries[2].claim_id, pet_id); fault = PET_INVALID;
    read_status(HD_STORE_FAILURE, 0, 0); invoke(HD_STORE_FAILURE, 0);
    reset(); strcpy(disk_receipts.entries[2].claim_id, pet_id);
    read_status(HD_STORE_OK, 0, HD_REMORT_BLOCK_NONE); invoke(HD_STORE_OK, 0);
    reset(); strcpy(disk_receipts.entries[2].claim_id, conjure_id); conjure_active = 1;
    read_status(HD_STORE_OK, 0, HD_REMORT_BLOCK_COMPANION); invoke(HD_STORE_FAILURE, 0);
    reset(); strcpy(disk_receipts.entries[2].claim_id, conjure_id); fault = CONJURE_INVALID;
    read_status(HD_STORE_FAILURE, 0, 0); invoke(HD_STORE_FAILURE, 0);
    reset(); strcpy(disk_receipts.entries[2].claim_id, conjure_id);
    read_status(HD_STORE_OK, 0, HD_REMORT_BLOCK_NONE); invoke(HD_STORE_OK, 0);
    reset(); strcpy(disk_receipts.entries[2].claim_id, breath_id);
    read_status(HD_STORE_OK, 0, HD_REMORT_BLOCK_NONE); invoke(HD_STORE_OK, 0);
    reset(); strcpy(disk_receipts.entries[2].claim_id, breath_id); fault = BREATH_INVALID;
    read_status(HD_STORE_FAILURE, 0, 0); invoke(HD_STORE_FAILURE, 0);
    reset(); mount_records();
    read_status(HD_STORE_OK, 0, HD_REMORT_BLOCK_NONE); invoke(HD_STORE_OK, 0);
    reset(); mount_records(); mount_active = 1;
    read_status(HD_STORE_OK, 0, HD_REMORT_BLOCK_MOUNT); invoke(HD_STORE_FAILURE, 0);
    reset(); mount_records(); mount_stabled = 1;
    read_status(HD_STORE_OK, 0, HD_REMORT_BLOCK_MOUNT); invoke(HD_STORE_FAILURE, 0);
    reset(); mount_records(); mount_stabled = 1; mount_dead = 2;
    read_status(HD_STORE_OK, 0, HD_REMORT_BLOCK_NONE); invoke(HD_STORE_OK, 0);
    reset(); mount_records(); mount_stabled = 0; mount_dead = 3;
    read_status(HD_STORE_OK, 0, HD_REMORT_BLOCK_NONE); invoke(HD_STORE_OK, 0);
    reset(); mount_records(); spawn_record(0);
    read_status(HD_STORE_OK, 0, HD_REMORT_BLOCK_NONE); invoke(HD_STORE_OK, 0);
    reset(); mount_records(); mount_stabled = 2; spawn_record(1);
    read_status(HD_STORE_OK, 0, HD_REMORT_BLOCK_TRANSITION); invoke(HD_STORE_FAILURE, 0);
    reset(); mount_records(); mount_stabled = 2; spawn_record(5);
    read_status(HD_STORE_FAILURE, 0, 0); invoke(HD_STORE_FAILURE, 0);
    reset(); mount_records(); fault = MOUNT_INVALID;
    read_status(HD_STORE_FAILURE, 0, 0); invoke(HD_STORE_FAILURE, 0);
    reset(); mount_records(); fault = DEATH_INVALID;
    read_status(HD_STORE_FAILURE, 0, 0); invoke(HD_STORE_FAILURE, 0);
    reset(); mount_records(); mount_count = HD79_MOUNT_MAX_OWNED + 1;
    read_status(HD_STORE_FAILURE, 0, 0); invoke(HD_STORE_FAILURE, 0);
    for (i = 3; i <= 7; ++i) {
        reset(); mount_records();
        snprintf(disk_receipts.entries[i].claim_id, 33, "%032x", i + 50);
        read_status(HD_STORE_FAILURE, 0, 0); invoke(HD_STORE_FAILURE, 0);
    }
    reset(); strcpy(disk_receipts.entries[2].claim_id, HD79_AD_SPAWN_JOURNAL_ID);
    read_status(HD_STORE_FAILURE, 0, 0); invoke(HD_STORE_FAILURE, 0);
    reset(); mount_records(); spawn_record(1);
    for (i = 4; i <= 7; ++i)
        snprintf(disk_receipts.entries[i].claim_id, 33, "%032x", i + 50);
    read_status(HD_STORE_FAILURE, 0, 0); invoke(HD_STORE_FAILURE, 0);
    reset(); mount_records(); spawn_record(0);
    for (i = 4; i <= 7; ++i)
        snprintf(disk_receipts.entries[i].claim_id, 33, "%032x", i + 50);
    read_status(HD_STORE_OK, 0, HD_REMORT_BLOCK_NONE); invoke(HD_STORE_OK, 0);
    for (i = 0; i < sizeof(faults) / sizeof(faults[0]); ++i) {
        reset(); fault = faults[i]; invoke(HD_STORE_FAILURE, 0);
    }
    reset(); invoke(HD_STORE_OK, 0);
    invoke(HD_REMORT_STORE_CONFLICT, 0); /* exact duplicate/stale session */
    reset(); fault = SNAPSHOT_UNCERTAIN; invoke(HD_STORE_UNCERTAIN, 0);
    reset(); fixture_remorts = 5;
    strcpy(disk_receipts.entries[1].manifest_sha256 + 56, "00000005");
    read_status(HD_STORE_OK, 5, HD_REMORT_BLOCK_NONE);
    invoke(HD_REMORT_STORE_CONFLICT, 4);
    invoke(HD_STORE_OK, 5);
    reset(); fixture_remorts = INT_MAX - 1;
    strcpy(disk_receipts.entries[1].manifest_sha256 + 56, "7ffffffe");
    invoke(HD_STORE_OK, INT_MAX - 1);
    reset(); fixture_remorts = INT_MAX; invoke(HD_STORE_FAILURE, INT_MAX);
    reset(); invoke(HD_STORE_FAILURE, -1);
    reset(); disk_character.level = 59; invoke(HD_REMORT_STORE_CONFLICT, 0);
    reset(); disk_character.class = CLERIC; invoke(HD_REMORT_STORE_CONFLICT, 0);
    reset(); disk_character.type = MONSTER; invoke(HD_REMORT_STORE_CONFLICT, 0);
    reset(); strcpy(disk_character.name, "Another"); invoke(HD_REMORT_STORE_CONFLICT, 0);
    /* A new saved life/class/level must force reload even if its retained
     * state now blocks remort. Treating it as a retry could save stale memory. */
    for (i = 0; i < 12; ++i) {
        reset();
        switch (i / 3) {
        case 0:
            strcpy(disk_receipts.entries[2].claim_id, "ffffffffffffffffffffffffffffff75");
            break;
        case 1: roster_count = roster_alive = 1; break;
        case 2: mount_records(); mount_active = 1; break;
        default: mount_records(); mount_stabled = 2; spawn_record(1); break;
        }
        switch (i % 3) {
        case 0:
            fixture_remorts = 1;
            strcpy(disk_receipts.entries[1].manifest_sha256 + 56, "00000001");
            break;
        case 1: disk_character.class = CLERIC; break;
        default: disk_character.level = 1; break;
        }
        invoke(HD_REMORT_STORE_CONFLICT, 0);
    }
    reset(); fixture_remorts = 1; fault = ROSTER_INVALID;
    invoke(HD_STORE_FAILURE, 0); /* malformed data still has no usable status */
    reset(); owner.level = 59; invoke(HD_STORE_FAILURE, 0);
    reset(); owner.type = MONSTER; invoke(HD_STORE_FAILURE, 0);
    reset(); owner.class = CARETAKER; invoke(HD_STORE_FAILURE, 0);
    reset(); owner.class = DM; invoke(HD_STORE_FAILURE, 0);
    reset(); owner.class = 0; invoke(HD_STORE_FAILURE, 0);
    reset(); owner.ready[0] = &carried; invoke(HD_STORE_FAILURE, 0);
    reset(); CHECK(hd_store_remort("../Remorttest", &owner, &choice, 0, &output) == HD_STORE_FAILURE);
    CHECK(hd_store_remort(NULL, &owner, &choice, 0, &output) == HD_STORE_FAILURE);
    CHECK(hd_store_remort(owner.name, NULL, &choice, 0, &output) == HD_STORE_FAILURE);
    CHECK(hd_store_remort(owner.name, &owner, NULL, 0, &output) == HD_STORE_FAILURE);
    CHECK(hd_store_remort(owner.name, &owner, &choice, 0, NULL) == HD_STORE_FAILURE);
    CHECK(hd_store_remort(owner.name, &owner, &choice, 0, &owner) == HD_STORE_FAILURE);
    CHECK(hd_store_remort_read(owner.name, NULL) == HD_STORE_FAILURE);
    CHECK(hd_store_remort_read("../Remorttest", NULL) == HD_STORE_FAILURE);

    reset(); disk_receipts.count = HD_RECEIPT_MAX;
    for (i = 0; i < HD_RECEIPT_MAX; ++i) {
        snprintf(disk_receipts.entries[i].claim_id, 33, "%032x", i + 1);
        memset(disk_receipts.entries[i].manifest_sha256, 'a' + (i % 6), 64);
        disk_receipts.entries[i].manifest_sha256[64] = '\0';
    }
    strcpy(disk_receipts.entries[17].claim_id, life_id);
    strcpy(disk_receipts.entries[17].manifest_sha256, first_life);
    invoke(HD_STORE_OK, 0); /* no spare receipt slot required */

    reset(); CHECK(rename(PLAYERPATH, "held-player") == 0);
    path_available = 0;
    invoke(HD_STORE_FAILURE, 0);
    CHECK(symlink("held-player", PLAYERPATH) == 0);
    invoke(HD_STORE_FAILURE, 0); /* refuse a symlinked save directory */
    CHECK(unlink(PLAYERPATH) == 0);
    CHECK(rename("held-player", PLAYERPATH) == 0);
    path_available = 1;
    lock_state(0);
    printf("Native remort store: %u checks passed.\n", checks);
    return 0;
}
