/* Standalone synthetic HDTR compatibility fixture. Never a game command. */
#ifndef HD_HOME_COMPATIBILITY_FIXTURE
#error "Build only as the separate home compatibility fixture"
#endif
#ifndef HD74_PRIVATE_NATIVE
#error "The compatibility fixture requires the native atomic store"
#endif
#include "hd_player_store.h"
#include "atomic_player_snapshot.h"
#include "hd_home_record.h"
#include "hd_remort_store.h"
#include "hd74_xp.h"
#include "mextern.h"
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

#define OWNER "Homecompat"
#define LEGACY_ONE "Homeone"
#define LEGACY_TWO "Hometwo"
#define LEGACY_RAW "Homeraw"
#define SIGNATURE "HOLLOWDEEP_SYNTHETIC_HOME_COMPATIBILITY\n"
#define MUTATION_SIGNATURE "HOLLOWDEEP_STOPPED_SYNTHETIC_HOME_COMPATIBILITY\n"
#define CLAIM_ID "11111111111111111111111111111118"
#define CLAIM_DIGEST "8888888888888888888888888888888888888888888888888888888888888888"
#define SECOND_ID "11111111111111111111111111111117"
#define SECOND_DIGEST "7777777777777777777777777777777777777777777777777777777777777777"
#define RAW_CAPACITY HD_HOME_PLAYER_RAW_CAPACITY

extern int hd_compress_bounded(char *, char *, int, int);
extern int hd_uncompress_bounded(char *, char *, int, int);

static void fail(const char *message)
{
    fprintf(stderr, "Compatibility fixture refused: %s\n", message);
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
    marker("/.home-compatibility-replay", SIGNATURE);
}

static int allowed(const char *name)
{
    return name && (!strcmp(name, OWNER) || !strcmp(name, LEGACY_ONE) ||
                    !strcmp(name, LEGACY_TWO) || !strcmp(name, LEGACY_RAW));
}

static void hex(const void *bytes, size_t length)
{
    const unsigned char *p = bytes;
    size_t i;
    for (i = 0; i < length; ++i) printf("%02x", (unsigned)p[i]);
}

static void put32(unsigned char *p, uint32_t value)
{
    p[0] = value >> 24; p[1] = value >> 16; p[2] = value >> 8; p[3] = value;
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

static void make_room(int number, int trainer, const char *name, const char *direction, int target)
{
    room location;
    exit_ exit;
    xtag tag;
    char path[80];
    int fd;
    unsigned i;
    if (number != 1 && number != 2 && number != 128) fail("unreviewed synthetic room");
    memset(&location, 0, sizeof(location)); memset(&exit, 0, sizeof(exit)); memset(&tag, 0, sizeof(tag));
    location.rom_num = number; snprintf(location.name, sizeof(location.name), "%s", name);
    location.short_desc = "An isolated receipt compatibility room.";
    location.long_desc = "This room exists only in the synthetic compatibility replay.";
    location.obj_desc = "";
    if (trainer)
        for (i = 0; i < 4; ++i) if (trainer & (1 << i)) F_SET(&location, RTRAIN + 3 - i);
    if (direction) {
        snprintf(exit.name, sizeof(exit.name), "%s", direction); exit.room = target;
        tag.ext = &exit; location.first_ext = &tag;
    }
    snprintf(path, sizeof(path), "rooms/r%05d", number);
    fd = open(path, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
    if (fd < 0 || write_rom(fd, &location, 0) || fsync(fd) || close(fd))
        fail("synthetic room creation failed or target exists");
}

static object *new_item(const char *keyword, int type, long value)
{
    object *item = calloc(1, sizeof(*item));
    if (!item) fail("item allocation failed");
    snprintf(item->name, sizeof(item->name), "compatibility %s", keyword);
    snprintf(item->description, sizeof(item->description), "Synthetic compatibility %s.", keyword);
    snprintf(item->key[0], sizeof(item->key[0]), "%s", keyword);
    item->type = type; item->weight = 1; item->value = value;
    return item;
}

static void append(otag **head, object *item)
{
    otag *tag = calloc(1, sizeof(*tag));
    if (!tag) fail("inventory allocation failed");
    tag->obj = item;
    while (*head) head = &(*head)->next_tag;
    *head = tag;
}

static void seed_player(const char *name, unsigned level, const char *password)
{
    creature player;
    object *keepsake;
    char path[80];
    struct stat info;
    unsigned i;
    snprintf(path, sizeof(path), "player/%s", name);
    if (!allowed(name) || !lstat(path, &info) || errno != ENOENT) fail("synthetic player exists or is unrecognized");
    memset(&player, 0, sizeof(player));
    snprintf(player.name, sizeof(player.name), "%s", name);
    snprintf(player.password, sizeof(player.password), "%s", password);
    player.type = PLAYER; player.class = MAGE; player.race = HUMAN;
    player.level = level; player.fd = -1; player.rom_num = 128;
    player.strength = player.dexterity = player.constitution = 13;
    player.intelligence = player.piety = 13;
    player.hpcur = player.hpmax = 600; player.mpcur = player.mpmax = 400;
    player.armor = 100; player.thaco = 20; player.ndice = 1; player.sdice = 3;
    player.alignment = -150; player.gold = 345678;
    player.experience = hd74_xp_for_life_next(level - 1, 0);
    if (player.experience < 0) fail("synthetic XP unavailable");
    for (i = 0; i < 5; ++i) player.proficiency[i] = 11001 + i * 11000;
    for (i = 0; i < 4; ++i) player.realm[i] = 22002 + i * 22000;
    Q_SET(&player, 2); Q_SET(&player, 23); Q_SET(&player, 101);
    S_SET(&player, SLIGHT); S_SET(&player, SFORTU);
    player.lasttime[LT_HOURS].ltime = time(NULL);
    F_SET(&player, PPROMP); F_SET(&player, PAUTHD); F_SET(&player, PANSIC);
    F_SET(&player, PNOBRD); F_SET(&player, PNOAAT); F_SET(&player, PMALES);
    keepsake = new_item("keepsake", MISC, 37); keepsake->parent_crt = &player;
    append(&player.first_obj, keepsake);
    if (hd_store_create_player(name, &player) != HD_STORE_OK ||
            hd_store_save_claim(name, &player, CLAIM_ID, CLAIM_DIGEST) != HD_STORE_OK)
        fail("native synthetic character creation failed");
}

static void seed_roster(hd_receipt_set *receipts)
{
    hd_pet_roster roster;
    memset(&roster, 0, sizeof(roster));
    memset(roster.epoch, 0x31, sizeof(roster.epoch));
    roster.revision = 7; roster.next_id = 1;
    receipts->roster_size = hd_roster_encode(&roster, receipts->roster, sizeof(receipts->roster));
    if (!receipts->roster_size) fail("valid empty roster could not be encoded");
}

static void seed_home(hd_receipt_set *receipts)
{
    hd_home_record home;
    object *keepsake = new_item("vaultkeepsake", MISC, 71);
    object *satchel = new_item("vaultsatchel", CONTAINER, 83);
    object *gem = new_item("vaultgem", MISC, 91);
    int count;
    size_t offset = 0;
    memset(&home, 0, sizeof(home));
    home.revision = 7; home.plot_id = 1; home.guest_count = 2; home.vault_count = 2;
    strcpy(home.guests[0], "Homeguest"); strcpy(home.guests[1], "Homestranger");
    satchel->shotsmax = 10; satchel->shotscur = 1; gem->parent_obj = satchel;
    append(&satchel->first_obj, gem);
    count = write_obj_to_mem((char *)home.vault + 4, keepsake, 0);
    if (count != (int)(sizeof(object) + sizeof(int))) fail("single vault object serialization differs");
    put32(home.vault, (uint32_t)count); offset = 4 + (size_t)count;
    count = write_obj_to_mem((char *)home.vault + offset + 4, satchel, 0);
    if (count != 2 * (int)(sizeof(object) + sizeof(int))) fail("nested vault serialization differs");
    put32(home.vault + offset, (uint32_t)count); offset += 4 + (size_t)count;
    home.vault_size = (uint32_t)offset;
    receipts->home_size = hd_home_record_encode(&home, receipts->home, sizeof(receipts->home));
    if (!receipts->home_size) fail("synthetic home encoding failed");
}

static void seed(void)
{
    static const char *names[] = {OWNER, LEGACY_ONE, LEGACY_TWO, LEGACY_RAW};
    char password[80];
    unsigned char raw[RAW_CAPACITY];
    hd_receipt_set receipts;
    size_t length, native;
    unsigned i;
    if (!fgets(password, sizeof(password), stdin)) fail("synthetic password missing");
    password[strcspn(password, "\r\n")] = 0;
    if (strlen(password) < 8 || strlen(password) > 14) fail("synthetic password length invalid");
    make_room(1, 0, "Compatibility Replay Arrival", "north", 128);
    make_room(2, 0, "Compatibility Replay Recovery", NULL, 0);
    make_room(128, MAGE, "Compatibility Mage Trainer", "south", 1);
    for (i = 0; i < 4; ++i) {
        seed_player(names[i], i ? 5 : HD74_LEVEL_CAP, password);
        read_snapshot(names[i], raw, &length, &native, &receipts);
        if (i == 0 || i == 2) seed_roster(&receipts);
        if (i == 0) seed_home(&receipts);
        if (i == 3) memset(&receipts, 0, sizeof(receipts));
        rewrite(names[i], raw, native, &receipts);
    }
    memset(password, 0, sizeof(password));
    printf("{\"level_cap\":%u,\"mage_class\":%u,\"bard_class\":%u,\"home_plot\":1,"
           "\"home_revision\":7,\"home_guests\":2,\"vault_slots\":2,\"vault_nodes\":3}\n",
           HD74_LEVEL_CAP, MAGE, BARD);
}

static void inspect_inventory(const otag *tag, unsigned *count)
{
    unsigned siblings = 0;
    for (; tag; tag = tag->next_tag) {
        if (!tag->obj || ++siblings > 8 || ++*count > 8) fail("unexpected synthetic carried inventory");
        if (*count > 1) putchar(',');
        putchar('"'); hex(tag->obj, offsetof(object, first_obj)); putchar('"');
        inspect_inventory(tag->obj->first_obj, count);
    }
}

static void inspect(const char *name)
{
    unsigned char raw[RAW_CAPACITY];
    hd_receipt_set receipts;
    hd_home_record home;
    hd_remort_record life;
    creature *player = NULL;
    size_t length, native, header = 0, off, home_bytes = 0, roster_bytes = 0;
    unsigned i, version = 0, nodes = 0, vault_nodes = 0;
    read_snapshot(name, raw, &length, &native, &receipts);
    if (native < length) {
        version = raw[native + 4] - '0';
        header = version == 3 ? 12 : 6;
        off = native + header + 96U * raw[native + 5];
        if (version == 3) {
            roster_bytes = ((size_t)raw[native + 6] << 8) | raw[native + 7];
            home_bytes = get32(raw + native + 8);
        } else if (version == 2) roster_bytes = length - off - 4;
        if (off + roster_bytes + home_bytes + 4 != length ||
                receipts.roster_size != roster_bytes || receipts.home_size != home_bytes ||
                memcmp(raw + off, receipts.roster, roster_bytes) ||
                memcmp(raw + off + roster_bytes, receipts.home, home_bytes))
            fail("independent framing disagrees with receipt decoder");
    }
    if (hd_store_load_player(name, &player) != HD_STORE_OK || !player ||
            hd_store_remort_read(name, &life) != HD_STORE_OK)
        fail("native reader did not load synthetic character");
    printf("{\"name\":\"%s\",\"version\":%u,\"level\":%u,\"class\":%u,\"race\":%u,"
           "\"remorts\":%d,\"blocked\":%d,\"gold\":%ld,\"experience\":%ld,\"room\":%d,"
           "\"quests\":\"", name, version, (unsigned char)player->level, (unsigned char)player->class,
           (unsigned char)player->race, life.remorts, life.blocked, player->gold, player->experience, player->rom_num);
    hex(player->quests, sizeof(player->quests)); printf("\",\"spells\":\"");
    hex(player->spells, sizeof(player->spells)); printf("\",\"inventory\":[");
    inspect_inventory(player->first_obj, &nodes);
    printf("],\"inventory_nodes\":%u,\"roster\":\"", nodes);
    hex(receipts.roster, receipts.roster_size); printf("\",\"home\":\"");
    hex(receipts.home, receipts.home_size);
    printf("\",\"claims\":%u,\"quest_receipt\":%d,\"second_receipt\":%d,\"receipts\":{",
           (unsigned)receipts.count, hd_store_read_claim(name, CLAIM_ID, CLAIM_DIGEST),
           hd_store_read_claim(name, SECOND_ID, SECOND_DIGEST));
    for (i = 0; i < receipts.count; ++i) {
        if (i) putchar(',');
        printf("\"%s\":\"%s\"", receipts.entries[i].claim_id, receipts.entries[i].manifest_sha256);
    }
    printf("},\"home_summary\":");
    if (!home_bytes) printf("null");
    else {
        if (hd_home_record_decode(receipts.home, receipts.home_size, &home)) fail("home record invalid");
        off = 0;
        for (i = 0; i < home.vault_count; ++i) {
            size_t end, used = 0;
            if (off > home.vault_size || home.vault_size - off < 4) fail("vault slot truncated");
            end = get32(home.vault + off); off += 4;
            if (!end || end > home.vault_size - off) fail("vault slot length invalid");
            scan_objects(home.vault + off, end, &used, 1, 1, &vault_nodes);
            if (used != end) fail("vault slot has trailing bytes");
            off += end;
        }
        if (off != home.vault_size) fail("vault has trailing data");
        printf("{\"plot\":%u,\"revision\":%u,\"guests\":%u,\"slots\":%u,\"nodes\":%u}",
               home.plot_id, home.revision, home.guest_count, home.vault_count, vault_nodes);
    }
    printf("}\n");
    free_crt(player);
}

static void add_receipt(void)
{
    static const char *names[] = {OWNER, LEGACY_ONE, LEGACY_TWO, LEGACY_RAW};
    unsigned i;
    for (i = 0; i < 4; ++i) {
        creature *player = NULL;
        if (hd_store_load_player(names[i], &player) != HD_STORE_OK || !player ||
                hd_store_read_claim(names[i], SECOND_ID, SECOND_DIGEST) != 0 ||
                hd_store_save_claim(names[i], player, SECOND_ID, SECOND_DIGEST) != HD_STORE_OK)
            fail("native receipt mutation did not commit exactly once");
        free_crt(player);
    }
    printf("{\"native_receipt_writes\":4}\n");
}

int main(int argc, char **argv)
{
    require_root();
    if (argc == 3 && !strcmp(argv[1], "inspect") && allowed(argv[2])) inspect(argv[2]);
    else {
        if (argc != 2) fail("unknown synthetic operation");
        marker("/.home-compatibility-mutation-window", MUTATION_SIGNATURE);
        if (!strcmp(argv[1], "seed")) seed();
        else if (!strcmp(argv[1], "receipt")) add_receipt();
        else fail("unknown synthetic mutation");
    }
    return 0;
}
