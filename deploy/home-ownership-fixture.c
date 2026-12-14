/* Standalone synthetic HDTR ownership fixture. Never a game command. */
#ifndef HD_HOME_OWNERSHIP_FIXTURE
#error "Build only as the separate home ownership fixture"
#endif
#ifndef HD74_PRIVATE_NATIVE
#error "The ownership fixture requires the native atomic store"
#endif
#include "hd_player_store.h"
#include "atomic_player_snapshot.h"
#include "hd_home_record.h"
#include "hd_remort_store.h"
#include "hd74_xp.h"
#include "mextern.h"
#ifdef HD_ITEM_REPLAY
#include "../engine/extensions/hd_item_flags.h"
#endif
#ifdef HD_GUILD_AMENITIES_REPLAY
#include "hd_breath_record.h"
#endif
#include <errno.h>
#include <fcntl.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define OWNER "Homeowner"
#define GUEST "Homeguest"
#define STRANGER "Homestranger"
#define BUYER "Homebuyer"
#define SIGNATURE "HOLLOWDEEP_SYNTHETIC_HOME_OWNERSHIP\n"
#define MUTATION_SIGNATURE "HOLLOWDEEP_STOPPED_SYNTHETIC_HOME_OWNERSHIP\n"
#define CLAIM_ID "11111111111111111111111111111118"
#define CLAIM_DIGEST "8888888888888888888888888888888888888888888888888888888888888888"
static const char *const names[] = {OWNER, GUEST, STRANGER, BUYER,
    "Homelow", "Homepoor", "Homealpha", "Homebeta", "Homegamma", "Homedelta"};
#define RAW_CAPACITY HD_HOME_PLAYER_RAW_CAPACITY

extern int hd_compress_bounded(char *, char *, int, int);
extern int hd_uncompress_bounded(char *, char *, int, int);

static void fail(const char *message)
{
    fprintf(stderr, "Ownership fixture refused: %s\n", message);
    exit(1);
}

static void marker(const char *path, const char *signature)
{
    char bytes[128];
    struct stat info;
    ssize_t count;
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0 || fstat(fd, &info) || !S_ISREG(info.st_mode) ||
            info.st_uid || info.st_gid || (info.st_mode & 0777) != 0444)
        fail("missing protected synthetic marker");
    count = read(fd, bytes, sizeof(bytes)); close(fd);
    if (count != (ssize_t)strlen(signature) || memcmp(bytes, signature, strlen(signature)))
        fail("synthetic marker differs");
}

static void require_root(void)
{
    if (geteuid() != 65534 || getegid() != 65534 || sizeof(void *) != 4 ||
            sizeof(long) != 4 || sizeof(int) != 4 || sizeof(room) != 480)
        fail("requires the unprivileged ELF32 synthetic root");
    marker("/.home-ownership-replay", SIGNATURE);
}

static int allowed(const char *name)
{
    unsigned i;
    if (name) for (i = 0; i < sizeof(names) / sizeof(names[0]); ++i)
        if (!strcmp(name, names[i])) return 1;
    return 0;
}

static void hex(const void *bytes, size_t length)
{
    const unsigned char *p = bytes;
    size_t i;
    for (i = 0; i < length; ++i) printf("%02x", (unsigned)p[i]);
}

static uint32_t get32(const unsigned char *p)
{
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

static void scan_objects(const unsigned char *raw, size_t length, size_t *position,
                         unsigned depth, int count, unsigned *nodes)
{
    int children, i;
    if ((count && depth > 8) || count < 0 || count > 80 || *nodes + (unsigned)count > 80)
        fail("synthetic native object graph exceeds bounds");
    for (i = 0; i < count; ++i) {
        if (*position > length || length - *position < sizeof(object) + sizeof(int))
            fail("synthetic native object graph is truncated");
        *position += sizeof(object);
        memcpy(&children, raw + *position, sizeof(children)); *position += sizeof(children);
        ++*nodes;
        scan_objects(raw, length, position, depth + 1, children, nodes);
    }
}

static size_t native_end(const unsigned char *raw, size_t length)
{
    size_t offset = sizeof(creature);
    unsigned nodes = 0;
    int count;
    if (length < offset + sizeof(count)) fail("synthetic native character is truncated");
    memcpy(&count, raw + offset, sizeof(count)); offset += sizeof(count);
    scan_objects(raw, length, &offset, 1, count, &nodes);
    return offset;
}

static void read_snapshot(const char *name, unsigned char *raw, size_t *length,
                          size_t *native, hd_receipt_set *receipts)
{
    unsigned char packed[HD_PLAYER_COMPRESSED_LIMIT + 1];
    char path[80];
    struct stat info;
    ssize_t got;
    size_t used = 0;
    int fd, decoded;
    if (!allowed(name)) fail("unrecognized synthetic identity");
    snprintf(path, sizeof(path), "player/%s", name);
    fd = open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0 || fstat(fd, &info) || !S_ISREG(info.st_mode) || info.st_uid != 65534 ||
            info.st_nlink != 1 || info.st_size < 1 || info.st_size > HD_PLAYER_COMPRESSED_LIMIT)
        fail("synthetic snapshot path is invalid");
    while (used < sizeof(packed)) {
        got = read(fd, packed + used, sizeof(packed) - used);
        if (got < 0 && errno == EINTR) continue;
        if (got < 0) fail("synthetic snapshot read failed");
        if (!got) break;
        used += (size_t)got;
    }
    close(fd);
    if (!used || used > HD_PLAYER_COMPRESSED_LIMIT ||
            (decoded = hd_uncompress_bounded((char *)packed, (char *)raw, (int)used, RAW_CAPACITY)) <= 0)
        fail("synthetic snapshot decompression failed");
    *length = (size_t)decoded; *native = native_end(raw, *length);
    if (hd_receipt_decode(raw, *length, *native, receipts)) fail("synthetic receipt decoding failed");
}

static void rewrite(const char *name, unsigned char *raw, size_t native, const hd_receipt_set *receipts)
{
    unsigned char packed[HD_PLAYER_COMPRESSED_LIMIT];
    size_t length;
    int count, lock;
    lock = open(PLAYERPATH, O_RDONLY | O_DIRECTORY | O_NOFOLLOW);
    if (lock < 0 || flock(lock, LOCK_EX) ||
            hd_receipt_encode(raw, RAW_CAPACITY, native, receipts, &length) ||
            (count = hd_compress_bounded((char *)raw, (char *)packed, (int)length, sizeof(packed))) <= 0 ||
            hd_atomic_player_snapshot(PLAYERPATH, name, packed, (size_t)count) != HD_SNAPSHOT_OK)
        fail("stopped synthetic trailer creation was not confirmed");
    flock(lock, LOCK_UN); close(lock);
}


static void make_room(int number, int trainer, const char *name,
                      const char *const *directions, const int *targets, unsigned count)
{
    room location;
    exit_ exits[3];
    xtag tags[3];
    char path[80];
    unsigned i;
    int fd;
    if ((number != 1 && number != 2 && number != 128
#ifdef HD_MOUNT_ROUTE_REPLAY
         && number != 2002 && number != 8910
#endif
         ) || count > 3)
        fail("unreviewed synthetic room");
    memset(&location, 0, sizeof(location)); memset(exits, 0, sizeof(exits)); memset(tags, 0, sizeof(tags));
    location.rom_num = number;
    snprintf(location.name, sizeof(location.name), "%s", name);
    location.short_desc = "An isolated housing replay room.";
    location.long_desc = "Only synthetic characters enter this disposable replay.";
    location.obj_desc = "";
    if (trainer)
        for (i = 0; i < 4; ++i) if (trainer & (1 << i)) F_SET(&location, RTRAIN + 3 - i);
    for (i = 0; i < count; ++i) {
        snprintf(exits[i].name, sizeof(exits[i].name), "%s", directions[i]);
        exits[i].room = targets[i]; tags[i].ext = &exits[i];
        tags[i].next_tag = i + 1 < count ? &tags[i + 1] : NULL;
    }
#ifdef HD_VOID_REALM_REPLAY
    if (number == 1) {
        static creature dummy;
        static ctag tag;
        strcpy(dummy.name, "training wisp");
        strcpy(dummy.key[0], "wisp");
        dummy.type = MONSTER;
        dummy.hpcur = dummy.hpmax = 500;
        dummy.mpcur = dummy.mpmax = 100;
        dummy.experience = 20000;
        dummy.level = 5;
        dummy.thaco = 100;
        dummy.ndice = dummy.sdice = 1;
        tag.crt = &dummy;
        location.first_mon = &tag;
    }
#endif
    location.first_ext = count ? tags : NULL;
    snprintf(path, sizeof(path), "rooms/r%05d", number);
    fd = open(path, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
    if (fd < 0 || write_rom(fd, &location, 0) || fsync(fd) || close(fd))
        fail("synthetic room creation failed or target exists");
}

static object *item(long identity, const char *keyword, int type)
{
    object *result = calloc(1, sizeof(*result));
    if (!result) fail("object allocation failed");
    snprintf(result->name, sizeof(result->name), "housing %s %ld", keyword, identity);
    snprintf(result->description, sizeof(result->description), "Synthetic housing object %ld.", identity);
    snprintf(result->key[0], sizeof(result->key[0]), "%s", keyword);
    result->value = identity; result->weight = 1; result->type = type;
    return result;
}

static void append(otag **head, object *entry)
{
    otag *tag = calloc(1, sizeof(*tag));
    if (!tag) fail("inventory allocation failed");
    tag->obj = entry;
    while (*head) head = &(*head)->next_tag;
    *head = tag;
}

static void carry(creature *player, object *entry)
{
    entry->parent_crt = player;
    append(&player->first_obj, entry);
}

#ifdef HD_VOID_REALM_REPLAY
#include "hd_elemental_loot.inc"
static void seed_voidrealm(creature *player)
{
#ifdef HD_VOIDWARDS_REPLAY
    enum { limit = 77 };
#elif defined(HD_VOID2_REPLAY)
    enum { limit = 74 };
#else
    enum { limit = 70 };
#endif
    int counts[limit] = {0}, kind, roll;
    object scroll, *entry;
    for (kind = 0; kind < 4; kind++) {
        for (roll = 1; roll <= 100; roll++) {
            if (!hd_elemental_scroll(&scroll, kind, roll)) continue;
            if (scroll.magicpower < 57 || scroll.magicpower > limit) fail("unexpected scroll");
            if (++counts[scroll.magicpower - 1] != 1 || scroll.magicpower <= 67) continue;
            entry = malloc(sizeof *entry);
            if (!entry) fail("scroll allocation failed");
            *entry = scroll;
            carry(player, entry);
        }
    }
    for (kind = 56; kind < limit; kind++)
        if (counts[kind] != 5) fail("unexpected scroll odds");
}
#endif

#ifdef HD_HEAL_REPLAY
#include "hd_elemental_loot.inc"
static void seed_healing(creature *player)
{
    int kind, roll, count = 0;
    object scroll, *entry;
    for (kind = 0; kind < 4; kind++) {
        for (roll = 1; roll <= 100; roll++) {
            if (!hd_elemental_scroll(&scroll, kind, roll) || scroll.magicpower != 67) continue;
            if (kind != 2 || !F_ISSET(&scroll, OCLSEL) || !F_ISSET(&scroll, OCLSEL + CLERIC))
                fail("wrong healing scroll source or class");
            count++;
        }
    }
    if (count != 5 || !hd_elemental_scroll(&scroll, 2, 11)) fail("wrong healing scroll odds");
    entry = malloc(sizeof *entry);
    if (!entry) fail("healing scroll allocation failed");
    *entry = scroll;
    carry(player, entry);
}
#endif

#ifdef HD_WARDS_REPLAY
#include "hd_elemental_loot.inc"
static void seed_wards(creature *player)
{
    int kind, roll, counts[66] = {0};
    object scroll, *entry;
    for (kind = 0; kind < 4; kind++) {
        for (roll = 1; roll <= 100; roll++) {
            if (!hd_elemental_scroll(&scroll, kind, roll)) continue;
            if (scroll.magicpower < 57 || scroll.magicpower > 66) fail("unexpected scroll");
            if (++counts[scroll.magicpower - 1] != 1 || scroll.magicpower <= 60) continue;
            entry = malloc(sizeof *entry);
            if (!entry) fail("scroll allocation failed");
            *entry = scroll;
            carry(player, entry);
        }
    }
    for (kind = 56; kind < 66; kind++)
        if (counts[kind] != 5) fail("wrong elemental or ward scroll odds");
}
#endif

#ifdef HD_ELEMENTAL_REPLAY
#include "hd_elemental_loot.inc"

static void seed_elemental_scrolls(creature *player)
{
    room battlefield;
    creature boss;
    etag contribution;
    object scroll, *entry;
    int i;

    memset(&battlefield, 0, sizeof battlefield);
    memset(&boss, 0, sizeof boss);
    memset(&contribution, 0, sizeof contribution);
    boss.type = MONSTER;
    boss.parent_rom = &battlefield;
    boss.first_enm = &contribution;
    strcpy(contribution.enemy, player->name);
    F_SET(&boss, MPERMT);
    player->parent_rom = &battlefield;
    for (i = 0; i < sizeof hd_elemental_bosses / sizeof hd_elemental_bosses[0]; i++) {
        int roll, drops = 0;
        battlefield.rom_num = hd_elemental_bosses[i].room;
        strcpy(boss.name, hd_elemental_bosses[i].boss);
        contribution.damage = 0;
        if (hd_elemental_loot_kind(&boss, player) >= 0) fail("scroll drop without a contribution");
        contribution.damage = 1;
        if (hd_elemental_loot_kind(&boss, player) != i) fail("elemental boss does not match");
        F_SET(&boss, MDMFOL);
        if (hd_elemental_loot_kind(&boss, player) >= 0) fail("possessed boss drops a scroll");
        F_CLR(&boss, MDMFOL);
        battlefield.rom_num++;
        if (hd_elemental_loot_kind(&boss, player) >= 0) fail("wrong room drops a scroll");
        battlefield.rom_num--;
        for (roll = 1; roll <= 100; roll++)
            drops += hd_elemental_scroll(&scroll, i, roll);
        if (drops != 5 || !hd_elemental_scroll(&scroll, i, 5) ||
                scroll.type != SCROLL || scroll.magicpower != 57 + i || scroll.shotscur != 1)
            fail("rare scroll odds or saved spell encoding differ");
        entry = malloc(sizeof *entry);
        if (!entry) fail("elemental scroll allocation failed");
        *entry = scroll;
        carry(player, entry);
    }
    player->parent_rom = NULL;
}
#endif

static void seed_player(const char *name, const char *password)
{
    creature player;
    object *satchel, *pouch, *entry;
    char path[80];
    struct stat info;
    unsigned i;
    snprintf(path, sizeof(path), "player/%s", name);
    if (!allowed(name) || !lstat(path, &info) || errno != ENOENT) fail("synthetic player already exists");
    memset(&player, 0, sizeof(player));
    snprintf(player.name, sizeof(player.name), "%s", name);
    snprintf(player.password, sizeof(player.password), "%s", password);
    player.type = PLAYER; player.class = MAGE; player.race = HUMAN;
    player.level = !strcmp(name, "Homelow") ? 4 : 5; player.fd = -1; player.rom_num = 1;
#ifdef HD_MOUNT_ROUTE_REPLAY
    /* Fixed test-only stable identity; no live room or player copied. */
    if (!strcmp(name, GUEST) || !strcmp(name, STRANGER)) player.rom_num = 2002;
#endif
    player.strength = player.dexterity = player.constitution = player.intelligence = player.piety = 13;
    player.hpcur = player.hpmax = 600; player.mpcur = player.mpmax = 400;
    player.armor = 100; player.thaco = 20; player.ndice = 1; player.sdice = 3;
    player.alignment = -150; player.gold = !strcmp(name, "Homepoor") ? 99999 : 345678;
#ifdef HD_HEAL_REPLAY
    if (!strcmp(name, GUEST)) {
        player.class = CLERIC;
        player.level = 12;
        player.hpcur = 580;
    } else player.hpcur = 500;
    if (!strcmp(name, GUEST) || !strcmp(name, STRANGER)) seed_healing(&player);
#endif
#ifdef HD_VOID_REALM_REPLAY
    if (!strcmp(name, GUEST)) {
        player.level = 15;
        player.hpcur = 450;
        player.mpcur = 300;
        seed_voidrealm(&player);
    }
#endif
    player.experience = hd74_xp_for_life_next(player.level - 1, 0);
    if (player.experience < 0) fail("synthetic progression unavailable");
    for (i = 0; i < 5; ++i) player.proficiency[i] = 11001 + i * 11000;
    for (i = 0; i < 4; ++i) player.realm[i] = 22002 + i * 22000;
    Q_SET(&player, 2); Q_SET(&player, 23); Q_SET(&player, 101);
    S_SET(&player, SLIGHT); S_SET(&player, SFORTU);
    player.lasttime[LT_HOURS].ltime = time(NULL);
    F_SET(&player, PPROMP); F_SET(&player, PAUTHD); F_SET(&player, PANSIC);
    F_SET(&player, PNOBRD); F_SET(&player, PNOAAT); F_SET(&player, PMALES);
    if (!strcmp(name, OWNER)) {
#ifdef HD_GUILD_AMENITIES_REPLAY
        entry = item(97008, "testblade", SHARP);
        entry->shotscur = 2; entry->shotsmax = 30;
        carry(&player, entry);
#endif
        carry(&player, item(97001, "keepsake", MISC));
        carry(&player, item(97002, "token", MISC));
        carry(&player, item(97003, "token", MISC));
        satchel = item(97004, "satchel", CONTAINER);
        pouch = item(97005, "pouch", CONTAINER);
        entry = item(97006, "gem", MISC);
        satchel->shotsmax = pouch->shotsmax = 10;
        satchel->shotscur = pouch->shotscur = 1;
        entry->parent_obj = pouch; append(&pouch->first_obj, entry);
        pouch->parent_obj = satchel; append(&satchel->first_obj, pouch);
        carry(&player, satchel);
        entry = item(97007, "lesson", SCROLL);
        entry->magicpower = SLIGHT + 1; strcpy(entry->key[1], "scroll");
        carry(&player, entry);
        for (i = 0; i < 14; ++i) carry(&player, item(97101 + i, "pebble", MISC));
    } else if (!strcmp(name, BUYER)) {
        entry = item(98001, "questmark", MISC); entry->questnum = 7; carry(&player, entry);
        entry = item(98002, "temporary", MISC); F_SET(entry, OTEMPP); carry(&player, entry);
        entry = item(98003, "permanent", MISC); F_SET(entry, OPERM2); carry(&player, entry);
        carry(&player, item(98004, "coins", MONEY));
    }
#ifdef HD_ELEMENTAL_REPLAY
    if (!strcmp(name, GUEST)) seed_elemental_scrolls(&player);
#endif
#ifdef HD_WARDS_REPLAY
    if (!strcmp(name, GUEST)) seed_wards(&player);
    if (!strcmp(name, OWNER)) {
        F_SET(&player, PSILNC);
        player.lasttime[LT_SILNC].ltime = time(NULL);
        player.lasttime[LT_SILNC].interval = 300;
    }
#endif
#ifdef HD_ITEM_REPLAY
    if (!strcmp(name, GUEST)) {
        entry = item(98010, "moonring", ARMOR);
        entry->wearflag = FINGER;
        entry->shotscur = entry->shotsmax = 10;
        if (!hi_write(entry, HI_BIND|HI_UNIQUE|HI_SET, 3, "")) fail("ring mark");
        carry(&player, entry);
        entry = item(98011, "rustplate", MISC);
        if (!hi_write(entry, HI_SALVAGE, 0, "")) fail("salvage mark");
        carry(&player, entry);
    }
#endif
    if (hd_store_create_player(name, &player) != HD_STORE_OK ||
        hd_store_save_claim(name, &player, CLAIM_ID, CLAIM_DIGEST) != HD_STORE_OK)
        fail("native synthetic character creation failed");
}

static void seed(void)
{
    static const char *const arrival_directions[] = {"north", "east", "private"};
#ifdef HD_OCEANCREST_REPLAY
    static const int arrival_targets[] = {757, 128, 8601};
#else
    static const int arrival_targets[] = {2034, 128, 8501};
#endif
    static const char *const trainer_directions[] = {"west"};
    static const int trainer_targets[] = {1};
    char password[80];
    unsigned char raw[RAW_CAPACITY];
    hd_receipt_set receipts;
    hd_pet_roster roster;
    size_t length, native;
    unsigned i;
    if (!fgets(password, sizeof(password), stdin)) fail("synthetic password missing");
    password[strcspn(password, "\r\n")] = 0;
    if (strlen(password) < 8 || strlen(password) > 14) fail("synthetic password length invalid");
    make_room(1, 0, "Housing Replay Arrival", arrival_directions, arrival_targets, 3);
    make_room(2, 0, "Housing Replay Recovery", NULL, NULL, 0);
    make_room(128, MAGE, "Housing Mage Trainer", trainer_directions, trainer_targets, 1);
#ifdef HD_MOUNT_ROUTE_REPLAY
    {
        static const char *const north[] = {"north"};
        static const char *const south[] = {"south"};
        static const int lane[] = {8910}, stable[] = {2002};
        make_room(2002, 0, "Kista Stables and Exercise Yard", north, lane, 1);
        make_room(8910, 0, "Kista Stable Lane", south, stable, 1);
    }
#endif
    for (i = 0; i < sizeof(names) / sizeof(names[0]); ++i) seed_player(names[i], password);
    read_snapshot(OWNER, raw, &length, &native, &receipts);
    memset(&roster, 0, sizeof(roster)); memset(roster.epoch, 0x31, sizeof(roster.epoch));
    roster.revision = 7; roster.next_id = 1;
    receipts.roster_size = hd_roster_encode(&roster, receipts.roster, sizeof(receipts.roster));
    if (!receipts.roster_size) fail("empty valid roster encoding failed");
    rewrite(OWNER, raw, native, &receipts);
    memset(password, 0, sizeof(password));
    printf("{\"characters\":10,\"mage_class\":%u,\"bard_class\":%u,\"level_cap\":%u,\"owner_nodes\":21}\n",
           MAGE, BARD, HD74_LEVEL_CAP);
}

static void print_item(const object *entry, long root, long parent, unsigned depth, unsigned slot, unsigned *count)
{
    /* Only the two real outfitter rewards in the rollback replay lack fixture IDs. */
    int reward = !entry->value && !depth && !slot && entry->type == ARMOR &&
        entry->weight == 1 && entry->shotsmax == 100 && !entry->first_obj &&
        ((entry->wearflag == BODY && entry->armor == 2 &&
          !strncmp(entry->name, "Brownhaven Lantern Cloak", sizeof entry->name) &&
          !strncmp(entry->key[0], "lantern", sizeof entry->key[0])) ||
         (entry->wearflag == FINGER && entry->armor == 1 &&
          !strncmp(entry->name, "Brownhaven Watch Ring", sizeof entry->name) &&
          !strncmp(entry->key[0], "havenring", sizeof entry->key[0])));
    if ((!reward && (entry->value < 97001 || entry->value > 98004)) || depth > 7 || ++*count > 80)
        fail("unexpected synthetic object identity or depth");
    /* Report-only IDs preserve the real zero value and raw prefix. */
    long identity = reward ? (entry->wearflag == BODY ? 97998L : 97999L) : entry->value;
    if (reward) root = identity;
    if (*count > 1) putchar(',');
    printf("{\"id\":%ld,\"root\":%ld,\"parent\":%ld,\"depth\":%u,\"slot\":%u,\"prefix\":\"",
           identity, root, parent, depth, slot);
    hex(entry, offsetof(object, first_obj)); printf("\"}");
}

static void inspect_carried(const otag *tag, const creature *player, const object *parent,
                            long root, unsigned depth, unsigned *count)
{
    unsigned siblings = 0;
    for (; tag; tag = tag->next_tag) {
        object *entry = tag->obj;
        if (!entry || ++siblings > 80 || depth > 7 || entry->parent_rom ||
            (parent ? (entry->parent_obj != parent || entry->parent_crt != NULL) :
                      (entry->parent_obj != NULL || entry->parent_crt != player)))
            fail("native carried object parents are not correctly reconstructed");
        print_item(entry, depth ? root : entry->value, parent ? parent->value : 0, depth, 0, count);
        inspect_carried(entry->first_obj, player, entry, depth ? root : entry->value, depth + 1, count);
    }
}

static void inspect_vault_tree(const unsigned char *raw, size_t size, size_t *offset,
                               long root, long parent, unsigned depth, unsigned slot, unsigned *nodes)
{
    object entry;
    int children, i;
    if (*offset > size || size - *offset < sizeof(entry) + sizeof(children) || depth > 7)
        fail("synthetic vault tree is truncated or too deep");
    memcpy(&entry, raw + *offset, sizeof(entry)); *offset += sizeof(entry);
    memcpy(&children, raw + *offset, sizeof(children)); *offset += sizeof(children);
    if (children < 0 || children > 20 || (children && entry.type != CONTAINER))
        fail("synthetic vault children are invalid");
    print_item(&entry, depth ? root : entry.value, parent, depth, slot, nodes);
    for (i = 0; i < children; ++i)
        inspect_vault_tree(raw, size, offset, depth ? root : entry.value, entry.value, depth + 1, slot, nodes);
}

static void inspect(const char *name)
{
    unsigned char raw[RAW_CAPACITY];
    hd_receipt_set receipts;
    hd_home_record home;
    hd_remort_record life;
    creature *player = NULL;
    size_t length, native, off;
    unsigned version = 0, nodes = 0, vault_nodes = 0, i;
    read_snapshot(name, raw, &length, &native, &receipts);
    if (native < length) {
        size_t roster_size, home_size;
        version = raw[native + 4] - '0';
        off = native + (version == 3 ? 12 : 6) + 96U * raw[native + 5];
        roster_size = version == 3 ? ((size_t)raw[native + 6] << 8) | raw[native + 7] :
                      version == 2 ? length - off - 4 : 0;
        home_size = version == 3 ? get32(raw + native + 8) : 0;
        if (off + roster_size + home_size + 4 != length || receipts.roster_size != roster_size ||
            receipts.home_size != home_size || memcmp(raw + off, receipts.roster, roster_size) ||
            memcmp(raw + off + roster_size, receipts.home, home_size))
            fail("independent native framing disagrees with receipt decoding");
    }
    if (hd_store_load_player(name, &player) != HD_STORE_OK || !player ||
        hd_store_remort_read(name, &life) != HD_STORE_OK)
        fail("native reader did not load synthetic player");
    printf("{\"name\":\"%s\",\"version\":%u,\"level\":%u,\"class\":%u,\"race\":%u,"
           "\"remorts\":%d,\"blocked\":%d,\"gold\":%ld,\"experience\":%ld,\"room\":%d,"
           "\"poison\":%d,\"disease\":%d,\"quests\":\"", name, version, (unsigned char)player->level,
           (unsigned char)player->class, (unsigned char)player->race, life.remorts, life.blocked,
           player->gold, player->experience, player->rom_num, !!F_ISSET(player, PPOISN), !!F_ISSET(player, PDISEA));
    hex(player->quests, sizeof(player->quests)); printf("\",\"spells\":\"");
    hex(player->spells, sizeof(player->spells)); printf("\",\"proficiency\":\"");
    hex(player->proficiency, sizeof(player->proficiency)); printf("\",\"realm\":\"");
    hex(player->realm, sizeof(player->realm));
    printf("\",\"prefix_bytes\":%u,\"inventory\":[", (unsigned)offsetof(object, first_obj));
    inspect_carried(player->first_obj, player, NULL, 0, 0, &nodes);
    printf("],\"inventory_nodes\":%u,\"roster\":\"", nodes);
    hex(receipts.roster, receipts.roster_size); printf("\",\"home\":\"");
    hex(receipts.home, receipts.home_size);
    printf("\",\"claims\":%u,\"quest_receipt\":%d,\"receipts\":{",
           (unsigned)receipts.count, hd_store_read_claim(name, CLAIM_ID, CLAIM_DIGEST));
    for (i = 0; i < receipts.count; ++i) {
        if (i) putchar(',');
        printf("\"%s\":\"%s\"", receipts.entries[i].claim_id, receipts.entries[i].manifest_sha256);
    }
    printf("},\"home_summary\":");
    if (!receipts.home_size) printf("null,\"vault\":[]");
    else {
        if (hd_home_record_decode(receipts.home, receipts.home_size, &home)) fail("invalid home");
        printf("{\"plot\":%u,\"revision\":%u,\"guests\":[", home.plot_id, home.revision);
        for (i = 0; i < home.guest_count; ++i) {
            if (i) putchar(',');
            printf("\"%s\"", home.guests[i]);
        }
        printf("],\"slots\":%u},\"vault\":[", home.vault_count);
        off = 0;
        for (i = 0; i < home.vault_count; ++i) {
            size_t end, used = 0;
            if (off > home.vault_size || home.vault_size - off < 4) fail("vault slot truncated");
            end = get32(home.vault + off); off += 4;
            if (!end || end > home.vault_size - off) fail("vault slot size invalid");
            inspect_vault_tree(home.vault + off, end, &used, 0, 0, 0, i + 1, &vault_nodes);
            if (used != end) fail("vault slot contains trailing data");
            off += end;
        }
        if (off != home.vault_size || vault_nodes > 20) fail("vault total invalid");
        printf("]");
    }
    printf(",\"vault_nodes\":%u", vault_nodes);
#ifdef HD_GUILD_AMENITIES_REPLAY
    printf(",\"hp\":%d,\"hpmax\":%d,\"mp\":%d,\"mpmax\":%d", player->hpcur,
           player->hpmax, player->mpcur, player->mpmax);
#endif
    printf("}\n");
    free_crt(player);
}

static void mutate(const char *operation)
{
    unsigned char raw[RAW_CAPACITY];
    hd_receipt_set receipts;
    hd_home_record home;
    creature saved;
    size_t length, native;
    unsigned i, count = 1;
    int poison = !strncmp(operation, "poison-", 7);
    int disease = !strncmp(operation, "disease-", 8);
    int clear = !strcmp(operation, "clear-affliction");
    int affliction = poison || disease || clear;
#ifdef HD_GUILD_AMENITIES_REPLAY
    if (!strcmp(operation, "amenity-drain")) {
        hd_breath_record breath;
        read_snapshot(OWNER, raw, &length, &native, &receipts);
        memcpy(&saved, raw, sizeof(saved));
        saved.hpcur = 20;
        saved.mpcur = 0;
        for (i = 0; i < receipts.count; i++)
            if (!strcmp(receipts.entries[i].claim_id, "ffffffffffffffffffffffffffffff79")) break;
        if (i == receipts.count || hd_breath_record_decode(receipts.entries[i].manifest_sha256, &breath))
            fail("synthetic player has no valid Breath record");
        breath.current = 20;
        if (hd_breath_record_encode(&breath, receipts.entries[i].manifest_sha256))
            fail("synthetic Breath change was refused");
        memcpy(raw, &saved, sizeof(saved));
        rewrite(OWNER, raw, native, &receipts);
        printf("{\"mutation\":\"amenity-drain\"}\n");
        return;
    }
#endif
    if (affliction) count = 2;
    for (i = 0; i < count; ++i) {
        const char *name = i ? GUEST : OWNER;
        read_snapshot(name, raw, &length, &native, &receipts);
        if (!i && (!receipts.home_size || hd_home_record_decode(receipts.home, receipts.home_size, &home) ||
                   home.plot_id != 1 || !home.vault_count))
            fail("mutation requires the purchased populated synthetic owner home");
        memcpy(&saved, raw, sizeof(saved));
        if (affliction) {
            F_CLR(&saved, PPOISN); F_CLR(&saved, PDISEA);
            if (poison) F_SET(&saved, PPOISN);
            if (disease) F_SET(&saved, PDISEA);
            saved.rom_num = strstr(operation, "-login") ? 8501 : 8500;
            saved.hpcur = saved.hpmax;
            saved.lasttime[LT_HEALS].ltime = clear ? 0 : time(NULL);
            saved.lasttime[LT_HEALS].interval = clear ? 0 : 3600;
        } else if (!strcmp(operation, "owner-arrival")) {
            saved.rom_num = 1;
        } else if (!strcmp(operation, "cap-owner")) {
            hd_remort_record life;
            if (hd_store_remort_read(OWNER, &life) != HD_STORE_OK || life.remorts != 0 ||
                saved.class != MAGE || saved.level != 5) fail("cap fixture requires the initial life");
            saved.level = HD74_LEVEL_CAP;
            saved.experience = hd74_xp_for_life_next(HD74_LEVEL_CAP - 1, 0);
            saved.rom_num = 128; saved.hpcur = saved.hpmax; saved.mpcur = saved.mpmax;
            saved.lasttime[LT_ATTCK].ltime = saved.lasttime[LT_SPELL].ltime = 0;
            saved.lasttime[LT_ATTCK].interval = saved.lasttime[LT_SPELL].interval = 0;
        } else fail("unknown synthetic mutation");
        memcpy(raw, &saved, sizeof(saved));
        rewrite(name, raw, native, &receipts);
    }
    printf("{\"mutation\":\"%s\",\"characters\":%u}\n", operation, count);
}

int main(int argc, char **argv)
{
    static const char *const mutations[] = {"owner-arrival", "cap-owner", "poison-entry", "disease-entry",
        "poison-login", "disease-login", "clear-affliction"
#ifdef HD_GUILD_AMENITIES_REPLAY
        , "amenity-drain"
#endif
    };
    unsigned i;
    require_root();
    if (argc == 3 && !strcmp(argv[1], "inspect") && allowed(argv[2])) inspect(argv[2]);
    else {
        if (argc != 2) fail("unknown synthetic operation");
        marker("/.home-ownership-mutation-window", MUTATION_SIGNATURE);
        if (!strcmp(argv[1], "seed")) seed();
        else {
            for (i = 0; i < sizeof(mutations) / sizeof(mutations[0]); ++i)
                if (!strcmp(argv[1], mutations[i])) { mutate(argv[1]); return 0; }
            fail("unknown synthetic mutation");
        }
    }
    return 0;
}
