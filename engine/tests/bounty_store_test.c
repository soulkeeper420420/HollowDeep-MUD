/* Reuse the existing native serialization/receipt fixture and its injected
 * atomic-write boundaries. Its original home test main is not executed here.
 */
#define main hd_bounty_home_fixture_main
#include "home_store_test.c"
#undef main

static int bounty_reload_pending;
int hd_home_pending_reload(const creature *player)
{
    return player == &owner && bounty_reload_pending;
}

#define malloc home_test_malloc
#define write_crt_to_mem serialize_fixture
#define hd_receipt_encode encode_fixture
#include "hd_bounty_store.inc"
#undef malloc
#undef write_crt_to_mem
#undef hd_receipt_encode

__typeof__(Ply) Ply;
static iobuf bounty_io;
static extra bounty_extra;

static void bounty_reset(void)
{
    reset();
    memset(Ply, 0, sizeof Ply);
    owner.fd = 3;
    owner.experience = 900;
    Ply[3].ply = &owner;
    Ply[3].io = &bounty_io;
    Ply[3].extr = &bounty_extra;
    bounty_reload_pending = 0;
    disk_write(&owner, &initial_receipts);
}

static void bounty_read(struct hd_bounty_record *record)
{
    committed = 0;
    CHECK(hd_bounty_read(owner.name, record));
}

static void bounty_accept(struct hd_bounty_record *record, unsigned id, unsigned cycle)
{
    struct hd_bounty_record next;
    bounty_read(record);
    next = *record;
    next.active_id = id;
    next.active_cycle = cycle;
    next.progress = 0;
    mutation_start();
    CHECK(hd_bounty_update(&owner, record, &next, 0, 0) == HD_HOME_OK);
    CHECK(next.revision == record->revision && atomic_calls == 1);
    bounty_read(record);
    CHECK(record->active_id == id && record->active_cycle == cycle);
}

static void bounty_progress(struct hd_bounty_record *record)
{
    struct hd_bounty_record next = *record;
    next.progress++;
    mutation_start();
    CHECK(hd_bounty_update(&owner, record, &next, 0, 0) == HD_HOME_OK);
    bounty_read(record);
    CHECK(record->progress == next.progress && record->revision == next.revision + 1);
}

static void bounty_ready(struct hd_bounty_record *record)
{
    CHECK(record->active_id >= 1 && record->active_id <= HD_BOUNTY_CONTRACTS);
    while (record->progress < bounty_required[record->active_id - 1U]) bounty_progress(record);
}

static struct hd_bounty_record bounty_claim(const struct hd_bounty_record *before, unsigned day)
{
    struct hd_bounty_record next = *before;
    unsigned i;
    next.last_claim[before->active_id - 1U] = before->active_cycle;
    next.active_id = next.active_cycle = next.progress = 0;
    ++next.completed;
    next.reputation += 5;
    for (i = HD_BOUNTY_HISTORY - 1U; i; --i) {
        next.history_id[i] = next.history_id[i - 1U];
        next.history_day[i] = next.history_day[i - 1U];
    }
    next.history_id[0] = before->active_id;
    next.history_day[0] = day;
    if (next.history_count < HD_BOUNTY_HISTORY) ++next.history_count;
    return next;
}

static void bounty_preserved_receipts(void)
{
    hd_receipt_set set;
    creature disk;
    size_t i;
    int slot;
    disk_read(&disk, &set);
    CHECK(set.count == initial_receipts.count + HD_BOUNTY_RECEIPTS);
    for (i = 0; i < initial_receipts.count; ++i) {
        slot = hd79_mount_find(&set, initial_receipts.entries[i].claim_id);
        CHECK(slot >= 0 && !memcmp(&set.entries[slot], &initial_receipts.entries[i],
                                   sizeof initial_receipts.entries[i]));
    }
    CHECK(set.roster_size == initial_receipts.roster_size &&
          !memcmp(set.roster, initial_receipts.roster, set.roster_size));
    CHECK(set.home_size == initial_receipts.home_size &&
          !memcmp(set.home, initial_receipts.home, set.home_size));
}

static void bounty_round_trip_tests(void)
{
    struct hd_bounty_record record, next, before;
    hd_receipt_set set;
    creature live, disk, normalized;
    otag tags[HD_HOME_NATIVE_INVENTORY_MAX];
    object *bag, *ring;
    size_t native, size;
    int carried, length;
    unsigned i;
    bounty_reset();
    bounty_read(&record);
    memset(&next, 0, sizeof next);
    CHECK(bounty_same(&record, &next) && hd_bounty_record_valid(&record));
    buy();
    disk_read(&disk, &initial_receipts);
    owner.experience = 950; /* Unsaved ordinary progress remains in the snapshot. */
    memset(owner.quests, 0x39, sizeof owner.quests);
    memset(owner.proficiency, 0x17, sizeof owner.proficiency);
    memset(owner.realm, 0x23, sizeof owner.realm);
    bag = item_new("pack", 2);
    append_item(&bag->first_obj, item_new("keepsake", 1));
    append_item(&owner.first_obj, bag);
    ring = item_new("signet", 1);
    owner.ready[0] = ring;
    live = owner;
    bounty_accept(&record, 1, 20001);
    CHECK(!memcmp(&owner, &live, sizeof owner));
    bounty_preserved_receipts();
    bounty_progress(&record);
    CHECK(record.revision == 2 && record.progress == 1);
    bounty_ready(&record);
    next = bounty_claim(&record, 20001);
    before = next;
    mutation_start();
    CHECK(hd_bounty_update(&owner, &record, &next, 50, 75) == HD_HOME_OK);
    CHECK(bounty_same(&next, &before) && owner.gold == live.gold + 50 &&
          owner.experience == live.experience + 75 && owner.ready[0] == ring &&
          owner.first_obj == live.first_obj);
    committed = 0;
    disk_read(&disk, &set);
    CHECK(disk.gold == owner.gold && disk.experience == owner.experience);
    CHECK(!memcmp(disk.quests, live.quests, sizeof disk.quests) &&
          !memcmp(disk.proficiency, live.proficiency, sizeof disk.proficiency) &&
          !memcmp(disk.realm, live.realm, sizeof disk.realm));
    CHECK(home_snapshot(&owner, NULL, NULL, &normalized, tags));
    CHECK(disk.ready[0] == NULL);
    CHECK(raw_native(raw_buffer, HD_RAW_CAPACITY, &native));
    CHECK(!native_size(&normalized, &size) && size == native);
    length = write_crt_to_mem((char *)before_disk, &normalized, 0);
    CHECK(length > 0 && (size_t)length == native);
    CHECK(!memcmp(raw_buffer + sizeof(creature), before_disk + sizeof(creature),
                   native - sizeof(creature)));
    memcpy(&carried, raw_buffer + sizeof(creature), sizeof carried);
    CHECK(carried == 2 && native == sizeof(creature) + sizeof(int) +
          3U * (sizeof(object) + sizeof(int)));
    CHECK(hd_receipt_lookup(&set, initial_receipts.entries[0].claim_id,
                             initial_receipts.entries[0].manifest_sha256) == 1);
    bounty_preserved_receipts();
    remember_disk(); mutation_start();
    CHECK(hd_bounty_update(&owner, &record, &next, 50, 75) == HD_HOME_CONFLICT && !atomic_calls);
    unchanged_disk();
    bounty_read(&record);
    CHECK(record.completed == 1 && record.reputation == 5 && record.last_claim[0] == 20001 &&
          record.history_count == 1 && record.history_id[0] == 1 && !record.active_id);

    /* A reconnect uses disk state. Five-entry history stays bounded after many claims. */
    owner.gold = disk.gold;
    owner.experience = disk.experience;
    for (i = 0; i < 7; ++i) {
        bounty_accept(&record, 2 + i, i + 2U <= 6U ? 20002 + i : 3000 + i);
        bounty_ready(&record);
        next = bounty_claim(&record, 20002 + i);
        mutation_start();
        CHECK(hd_bounty_update(&owner, &record, &next, 10, 20) == HD_HOME_OK);
        bounty_read(&record);
    }
    CHECK(record.completed == 8 && record.reputation == 40 && record.history_count == 5);
    CHECK(record.history_id[0] == 8 && record.history_day[0] == 20008 &&
          record.history_id[4] == 4 && record.history_day[4] == 20004);
    bounty_preserved_receipts();

    bounty_accept(&record, 9, 3010);
    next = record;
    next.active_id = next.active_cycle = next.progress = 0;
    mutation_start();
    CHECK(hd_bounty_update(&owner, &record, &next, 0, 0) == HD_HOME_OK);
    bounty_read(&record);
    CHECK(record.completed == 8 && record.last_claim[8] == 0 && !record.active_id);
}

static void bounty_failure_tests(void)
{
    struct hd_bounty_record record, next, untouched;
    creature before, disk;
    hd_receipt_set set;
    int f;
    unsigned allocation;
    for (f = READ_FAIL; f <= ATOMIC_FAIL; ++f) {
        bounty_reset(); bounty_accept(&record, 1, 20001); bounty_ready(&record);
        next = bounty_claim(&record, 20001); before = owner; untouched = next;
        remember_disk(); mutation_start(); fault = f;
        CHECK(hd_bounty_update(&owner, &record, &next, 50, 75) == HD_HOME_FAILURE);
        fault = CLEAN;
        CHECK(!memcmp(&owner, &before, sizeof owner) && bounty_same(&next, &untouched));
        unchanged_disk();
        bounty_read(&record);
        CHECK(record.active_id == 1 && record.progress == 6 && !record.completed);
    }
    for (allocation = 1; allocation <= 2; ++allocation) {
        bounty_reset(); bounty_accept(&record, 1, 20001); bounty_ready(&record);
        next = bounty_claim(&record, 20001); before = owner;
        remember_disk(); mutation_start(); fail_allocation = allocation;
        CHECK(hd_bounty_update(&owner, &record, &next, 50, 75) == HD_HOME_FAILURE);
        fail_allocation = 0;
        CHECK(!memcmp(&owner, &before, sizeof owner)); unchanged_disk();
    }
    bounty_reset(); bounty_accept(&record, 1, 20001); bounty_ready(&record);
    next = bounty_claim(&record, 20001); before = owner;
    mutation_start(); fault = ATOMIC_UNCERTAIN;
    CHECK(hd_bounty_update(&owner, &record, &next, 50, 75) == HD_HOME_UNCERTAIN);
    CHECK(!memcmp(&owner, &before, sizeof owner));
    fault = CLEAN; committed = 0;
    disk_read(&disk, &set);
    CHECK(disk.gold == before.gold + 50 && disk.experience == before.experience + 75);
    bounty_read(&untouched);
    CHECK(untouched.completed == 1 && !untouched.active_id);
    mutation_start();
    CHECK(hd_bounty_update(&owner, &record, &next, 50, 75) == HD_HOME_CONFLICT);
    CHECK(!atomic_calls);

    bounty_reset(); bounty_read(&record); next = record; next.active_id = 1; next.active_cycle = 20001;
    memset(&untouched, 0x5a, sizeof untouched); before = owner;
    remember_disk(); fault = READ_FAIL;
    CHECK(!hd_bounty_read(owner.name, &untouched));
    CHECK(untouched.revision == UINT32_C(0x5a5a5a5a));
    fault = CLEAN; unchanged_disk();
    CHECK(!hd_bounty_read("Absent", &untouched));
    CHECK(!hd_bounty_read("../Aster", &untouched));
    CHECK(untouched.revision == UINT32_C(0x5a5a5a5a));
}

static void bounty_corruption_tests(void)
{
    struct hd_bounty_record record, output;
    hd_receipt_set good, changed;
    creature disk;
    unsigned i;
    int slot;
    bounty_reset(); bounty_accept(&record, 1, 20001);
    disk_read(&disk, &good);
    for (i = 0; i < HD_BOUNTY_RECEIPTS; ++i) {
        changed = good;
        slot = hd79_mount_find(&changed, bounty_receipt_ids[i]);
        CHECK(slot >= 0);
        memmove(&changed.entries[slot], &changed.entries[slot + 1],
                (changed.count - (size_t)slot - 1U) * sizeof changed.entries[0]);
        --changed.count;
        disk_write(&owner, &changed);
        memset(&output, 0x42, sizeof output);
        CHECK(!hd_bounty_read(owner.name, &output) && output.revision == UINT32_C(0x42424242));
    }
    for (i = 0; i < 5; ++i) {
        changed = good;
        slot = hd79_mount_find(&changed, bounty_receipt_ids[i == 2 ? 3 : 0]);
        CHECK(slot >= 0);
        if (i == 0) changed.entries[slot].manifest_sha256[0] = '0'; /* Magic */
        if (i == 1) changed.entries[slot].manifest_sha256[15] = '2'; /* Version */
        if (i == 2) changed.entries[slot].manifest_sha256[63] = '1'; /* Padding */
        if (i == 3) memset(changed.entries[slot].manifest_sha256 + 16, '0', 8); /* Persisted revision0 */
        if (i == 4) changed.entries[slot].manifest_sha256[31] = 'a'; /* ID10 */
        disk_write(&owner, &changed);
        CHECK(!hd_bounty_read(owner.name, &output));
    }
    /* Canonical lowercase encoding is checked even before framing validation. */
    changed = good;
    slot = hd79_mount_find(&changed, bounty_receipt_ids[0]);
    changed.entries[slot].manifest_sha256[0] = 'A';
    CHECK(!bounty_from_receipts(&changed, &output));
    changed = good;
    changed.entries[slot].manifest_sha256[63] = '\0';
    CHECK(!bounty_from_receipts(&changed, &output));
    disk_write(&owner, &good);
    CHECK(hd_bounty_read(owner.name, &output) && bounty_same(&record, &output));
}

static void bounty_guard_tests(void)
{
    struct hd_bounty_record record, next, bad;
    creature before;
    unsigned i;
    bounty_reset(); bounty_read(&record);
    next = record; next.active_id = 1; next.active_cycle = 20001;
    before = owner; remember_disk();
    for (i = 0; i < 10; ++i) {
        owner = before; Ply[3].ply = &owner; Ply[3].io = &bounty_io; Ply[3].extr = &bounty_extra;
        spawn_idle = 1; bounty_reload_pending = 0;
        if (i == 0) owner.class = CARETAKER;
        if (i == 1) owner.type = MONSTER;
        if (i == 2) owner.hpcur = 0;
        if (i == 3) owner.fd = -1;
        if (i == 4) owner.fd = PMAX;
        if (i == 5) Ply[3].ply = NULL;
        if (i == 6) Ply[3].io = NULL;
        if (i == 7) Ply[3].extr = NULL;
        if (i == 8) bounty_reload_pending = 1;
        if (i == 9) spawn_idle = 0;
        mutation_start();
        CHECK(hd_bounty_update(&owner, &record, &next, 0, 0) == HD_HOME_FAILURE && !atomic_calls);
        unchanged_disk();
    }
    owner = before; Ply[3].ply = &owner; Ply[3].io = &bounty_io; Ply[3].extr = &bounty_extra;
    spawn_idle = 1; bounty_reload_pending = 0;
    owner.level++;
    CHECK(hd_bounty_update(&owner, &record, &next, 0, 0) == HD_HOME_CONFLICT);
    owner = before;
    bad = next; bad.revision = 1;
    CHECK(hd_bounty_update(&owner, &record, &bad, 0, 0) == HD_HOME_FAILURE);
    bad = next; bad.progress = 1;
    CHECK(hd_bounty_update(&owner, &record, &bad, 0, 0) == HD_HOME_FAILURE);
    CHECK(hd_bounty_update(&owner, &record, &next, 1, 0) == HD_HOME_FAILURE);
    CHECK(hd_bounty_update(&owner, &record, &next, -1, 0) == HD_HOME_FAILURE);
    unchanged_disk();

    bounty_accept(&record, 1, 20001); bounty_ready(&record);
    next = bounty_claim(&record, 20001);
    before = owner; remember_disk();
    owner.gold = HD_BOUNTY_REWARD_LIMIT - 49;
    CHECK(hd_bounty_update(&owner, &record, &next, 50, 75) == HD_HOME_FAILURE);
    owner = before; owner.experience = HD_BOUNTY_REWARD_LIMIT - 74;
    CHECK(hd_bounty_update(&owner, &record, &next, 50, 75) == HD_HOME_FAILURE);
    owner = before;
    bad = next; bad.last_claim[1] = 20001;
    CHECK(hd_bounty_update(&owner, &record, &bad, 50, 75) == HD_HOME_FAILURE);
    bad = next; bad.history_id[0] = 2;
    CHECK(hd_bounty_update(&owner, &record, &bad, 50, 75) == HD_HOME_FAILURE);
    bad = next; bad.completed++;
    CHECK(hd_bounty_update(&owner, &record, &bad, 50, 75) == HD_HOME_FAILURE);
    bad = record; bad.progress += 2;
    CHECK(hd_bounty_update(&owner, &record, &bad, 0, 0) == HD_HOME_FAILURE);
    bad = record; bad.reputation++;
    CHECK(hd_bounty_update(&owner, &record, &bad, 0, 0) == HD_HOME_FAILURE);
    /* Same revision but changed content must still lose the compare-and-swap. */
    bad = record; --bad.progress;
    CHECK(hd_bounty_update(&owner, &bad, &record, 0, 0) == HD_HOME_CONFLICT);
    unchanged_disk();
    owner.gold = HD_BOUNTY_REWARD_LIMIT - 50;
    owner.experience = HD_BOUNTY_REWARD_LIMIT - 75;
    mutation_start();
    CHECK(hd_bounty_update(&owner, &record, &next, 50, 75) == HD_HOME_OK);
    CHECK(owner.gold == HD_BOUNTY_REWARD_LIMIT && owner.experience == HD_BOUNTY_REWARD_LIMIT);
    committed = 0;
}

static void bounty_capacity_tests(void)
{
    struct hd_bounty_record record, next;
    char id[33];
    unsigned i;
    bounty_reset();
    for (i = 0; initial_receipts.count < HD_RECEIPT_MAX - HD_BOUNTY_RECEIPTS + 1U; ++i) {
        CHECK(snprintf(id, sizeof id, "%032x", i + 1U) == 32);
        CHECK(!hd_receipt_add(&initial_receipts, id,
                             "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"));
    }
    disk_write(&owner, &initial_receipts);
    bounty_read(&record);
    next = record; next.active_id = 1; next.active_cycle = 20001;
    remember_disk(); mutation_start();
    CHECK(hd_bounty_update(&owner, &record, &next, 0, 0) == HD_HOME_FAILURE && !atomic_calls);
    unchanged_disk();
    bounty_read(&record);
    CHECK(record.revision == 0 && !record.active_id);
}

int main(int argc, char **argv)
{
    CHECK(argc == 2 && !chdir(argv[1]));
    bounty_round_trip_tests();
    bounty_failure_tests();
    bounty_corruption_tests();
    bounty_guard_tests();
    bounty_capacity_tests();
    clear_inventory(&owner);
    printf("PASS: %u bounty store checks: atomic claims, exact rewards, reconnect, CAS, canonical receipts, fault rollback and retained inventory/life/home data\n", checks);
    return 0;
}
