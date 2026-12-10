/* Separate synthetic data tool. Never linked into the production executable. */
#ifndef HD_REMORT_PROGRESSION_FIXTURE
#error "Build only as the separate remort-progression replay fixture"
#endif
#ifndef HD74_PRIVATE_NATIVE
#error "The fixture requires the reviewed native progression and atomic store"
#endif
#include "hd_player_store.h"
#include "mextern.h"
#include "hd74_xp.h"
#include "hollowdeep_remort.h"
#include "hd_remort_store.h"
#include <errno.h>
#include <fcntl.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define REPLAY_NAME "Remortreplay"
#define LOW_NAME "Lowreplay"
#define REPLAY_MARKER "/.remort-progression-replay"
#define REPLAY_SIGNATURE "HOLLOWDEEP_SYNTHETIC_REMORT_REPLAY\n"
#define MUTATION_MARKER "/.remort-fixture-mutation-window"
#define MUTATION_SIGNATURE "HOLLOWDEEP_STOPPED_SYNTHETIC_REMORT_WORLD\n"
#define CLAIM_ID "11111111111111111111111111111111"
#define CLAIM_DIGEST "2222222222222222222222222222222222222222222222222222222222222222"

static void fail(const char *message)
{
    fprintf(stderr, "Fixture refused: %s\n", message);
    exit(1);
}

static void marker(const char *path, const char *signature)
{
    char bytes[128];
    struct stat info;
    ssize_t length;
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0 || fstat(fd, &info) || !S_ISREG(info.st_mode) ||
            info.st_uid != 0 || info.st_gid != 0 || (info.st_mode & 0777) != 0444)
        fail("expected a protected root-owned synthetic marker");
    length = read(fd, bytes, sizeof(bytes));
    close(fd);
    if (length != (ssize_t)strlen(signature) || memcmp(bytes, signature, strlen(signature)))
        fail("synthetic marker content differs");
}

static void require_synthetic_root(void)
{
    if (sizeof(void *) != 4 || sizeof(long) != 4 || sizeof(room) != 480 ||
            sizeof(((creature *)0)->spells) != 16 || geteuid() != 65534 || getegid() != 65534)
        fail("expected the unprivileged ELF32 synthetic world");
    marker(REPLAY_MARKER, REPLAY_SIGNATURE);
}

static int allowed_name(const char *name)
{
    return name && (!strcmp(name, REPLAY_NAME) || !strcmp(name, LOW_NAME));
}

static creature *load(const char *name)
{
    creature *player = NULL;
    if (!allowed_name(name) || hd_store_load_player(name, &player) != HD_STORE_OK ||
            !player || strcmp(player->name, name) || player->type != PLAYER)
        fail("synthetic player could not be read");
    return player;
}

static void make_room(int number, int trainer, const char *name,
                      const char *const *directions, const int *destinations, unsigned count)
{
    room location;
    exit_ exits[4];
    xtag tags[4];
    char path[80];
    unsigned i;
    int fd;
    if (count > 4 || number == 2048) fail("unreviewed synthetic room construction");
    memset(&location, 0, sizeof(location));
    memset(exits, 0, sizeof(exits));
    memset(tags, 0, sizeof(tags));
    location.rom_num = number;
    snprintf(location.name, sizeof(location.name), "%s", name);
    location.short_desc = "An isolated remort replay room.";
    location.long_desc = "This approach exists only in an isolated synthetic replay.";
    location.obj_desc = "";
    if (trainer)
        for (i = 0; i < 4; ++i)
            if (trainer & (1 << i)) F_SET(&location, RTRAIN + 3 - i);
    for (i = 0; i < count; ++i) {
        snprintf(exits[i].name, sizeof(exits[i].name), "%s", directions[i]);
        exits[i].room = destinations[i];
        tags[i].ext = &exits[i];
        tags[i].next_tag = i + 1 < count ? &tags[i + 1] : NULL;
    }
    location.first_ext = count ? tags : NULL;
    snprintf(path, sizeof(path), "rooms/r%05d", number);
    fd = open(path, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
    if (fd < 0) fail("refusing an existing room or a room symlink");
    if (write_rom(fd, &location, 0) != 0 || fsync(fd) || close(fd))
        fail("native synthetic room serialization failed");
}

static void seed_rooms(void)
{
    static const char *arrival[] = {"north", "east"};
    static const int arrival_to[] = {128, 2503};
    static const char *mage[] = {"south"};
    static const int mage_to[] = {1};
    static const char *gate[] = {"west", "east"};
    static const int gate_to[] = {1, 2034};
    static const char *intersection[] = {"west", "north", "south", "east"};
    static const int intersection_to[] = {2503, 2519, 2521, 2047};
    static const char *seating[] = {"south", "west", "north"};
    static const int seating_to[] = {2046, 2034, 2048};
    static const char *south[] = {"south"};
    static const int north_to[] = {2034};
    static const char *north[] = {"north"};
    static const int south_to[] = {2034};
    static const int recovery_to[] = {2047};
    struct stat info;
    if (lstat("rooms/r02048", &info) || !S_ISREG(info.st_mode) || info.st_uid != 65534)
        fail("the reviewed staged Bard room has not been installed in the synthetic root");
    make_room(1, 0, "Remort Replay Arrival", arrival, arrival_to, 2);
    make_room(2, 0, "Remort Replay Recovery", NULL, NULL, 0);
    make_room(128, MAGE, "Replay Mage Training Hall", mage, mage_to, 1);
    make_room(2503, 0, "Replay Approach Gate", gate, gate_to, 2);
    make_room(2034, 0, "Tower Lane/Ivory Way Intersection", intersection, intersection_to, 4);
    make_room(2047, 0, "Kista Amphitheater Main Seating", seating, seating_to, 3);
    make_room(2519, 0, "Replay North Approach", south, north_to, 1);
    make_room(2521, 0, "Replay South Approach", north, south_to, 1);
    make_room(2046, 0, "Replay Seating Exit", north, recovery_to, 1);
}

static object *item(const char *keyword, int type, long value)
{
    object *result = calloc(1, sizeof(*result));
    if (!result) fail("item allocation failed");
    snprintf(result->name, sizeof(result->name), "replay %s", keyword);
    snprintf(result->description, sizeof(result->description), "Synthetic remort %s.", keyword);
    snprintf(result->key[0], sizeof(result->key[0]), "%s", keyword);
    result->type = type;
    result->weight = 1;
    result->value = value;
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

static void seed_player(const char *name, unsigned level, const char *password)
{
    creature player;
    object *keepsake, *satchel, *gem, *lesson;
    unsigned i;
    char path[80];
    struct stat info;
    snprintf(path, sizeof(path), "player/%s", name);
    if (!lstat(path, &info) || errno != ENOENT) fail("a synthetic player path already exists");
    memset(&player, 0, sizeof(player));
    snprintf(player.name, sizeof(player.name), "%s", name);
    snprintf(player.password, sizeof(player.password), "%s", password);
    player.type = PLAYER;
    player.class = MAGE;
    player.race = HUMAN;
    player.level = level;
    player.fd = -1;
    player.rom_num = 128;
    player.strength = player.dexterity = player.constitution = 13;
    player.intelligence = player.piety = 13;
    player.hpcur = player.hpmax = 600;
    player.mpcur = player.mpmax = 400;
    player.armor = 100;
    player.thaco = 20;
    player.ndice = 1;
    player.sdice = 3;
    player.alignment = -150;
    player.gold = 345678;
    player.experience = hd74_xp_for_life_next(level - 1, 0);
    if (player.experience < 0) fail("synthetic cap XP is unavailable");
    for (i = 0; i < 5; ++i) player.proficiency[i] = 11001 + i * 11000;
    for (i = 0; i < 4; ++i) player.realm[i] = 22002 + i * 22000;
    Q_SET(&player, 2);
    Q_SET(&player, 23);
    Q_SET(&player, 101);
    S_SET(&player, SLIGHT);
    S_SET(&player, SFORTU);
    player.lasttime[LT_HOURS].ltime = time(NULL);
    player.lasttime[LT_PRAYD].ltime = time(NULL);
    player.lasttime[LT_PRAYD].interval = 7200;
    player.daily[DL_ENCHA].cur = 1;
    player.daily[DL_ENCHA].max = 3;
    player.daily[DL_ENCHA].ltime = time(NULL);
    F_SET(&player, PPROMP);
    F_SET(&player, PAUTHD);
    F_SET(&player, PANSIC);
    F_SET(&player, PNOBRD);
    F_SET(&player, PNOAAT);
    F_SET(&player, PMALES);
    F_SET(&player, PCHAOS);
    keepsake = item("keepsake", MISC, 167);
    satchel = item("satchel", CONTAINER, 83);
    gem = item("gem", MISC, 91);
    lesson = item("lesson", SCROLL, 43);
    lesson->magicpower = SLIGHT + 1;
    strcpy(lesson->key[1], "scroll");
    satchel->shotsmax = 10;
    satchel->shotscur = 1;
    gem->parent_obj = satchel;
    append(&satchel->first_obj, gem);
    keepsake->parent_crt = satchel->parent_crt = lesson->parent_crt = &player;
    append(&player.first_obj, keepsake);
    append(&player.first_obj, satchel);
    append(&player.first_obj, lesson);
    if (hd_store_create_player(name, &player) != HD_STORE_OK ||
            hd_store_save_claim(name, &player, CLAIM_ID, CLAIM_DIGEST) != HD_STORE_OK)
        fail("native store did not confirm synthetic player and quest receipt creation");
}

static uint32_t hash_bytes(uint32_t value, const void *bytes, size_t length)
{
    const unsigned char *input = bytes;
    size_t i;
    for (i = 0; i < length; ++i) value = (value ^ input[i]) * 16777619U;
    return value;
}

struct inventory {
    uint32_t all, keepsakes;
    unsigned total, top, nested, lesson;
};

static void inspect_inventory(const otag *tag, unsigned depth, struct inventory *result)
{
    unsigned count = 0;
    if (depth > 4) fail("synthetic inventory exceeds its depth bound");
    for (; tag; tag = tag->next_tag) {
        const object *entry = tag->obj;
        unsigned char boundary = (unsigned char)depth;
        if (!entry || ++count > 16 || ++result->total > 16)
            fail("synthetic inventory exceeds its node bound");
        if (depth) result->nested++;
        else result->top++;
        result->all = hash_bytes(result->all, &boundary, 1);
        result->all = hash_bytes(result->all, entry, offsetof(object, first_obj));
        if (!strcmp(entry->key[0], "lesson")) result->lesson++;
        else {
            result->keepsakes = hash_bytes(result->keepsakes, &boundary, 1);
            result->keepsakes = hash_bytes(result->keepsakes, entry, offsetof(object, first_obj));
        }
        inspect_inventory(entry->first_obj, depth + 1, result);
    }
}

static void hex16(const char *bytes, char *out)
{
    unsigned i;
    for (i = 0; i < 16; ++i)
        snprintf(out + 2 * i, 3, "%02x", (unsigned)(unsigned char)bytes[i]);
}

static void inspect(const char *name)
{
    creature *player = load(name);
    hd_remort_record life;
    struct inventory possessions = {2166136261U, 2166136261U, 0, 0, 0, 0};
    char spells[33], quests[33];
    unsigned slot, equipped = 0;
    if (hd_store_remort_read(name, &life) != HD_STORE_OK) fail("synthetic life could not be read");
    inspect_inventory(player->first_obj, 0, &possessions);
    for (slot = 0; slot < MAXWEAR; ++slot) if (player->ready[slot]) equipped++;
    hex16(player->spells, spells);
    hex16(player->quests, quests);
    printf("{\"level\":%u,\"class\":%u,\"race\":%u,\"remorts\":%d,\"blocked\":%d,"
           "\"experience\":%ld,\"gold\":%ld,\"room\":%d,\"hp\":[%d,%d],\"mp\":[%d,%d],"
           "\"stats\":[%u,%u,%u,%u,%u],\"alignment\":%d,"
           "\"proficiency\":[%ld,%ld,%ld,%ld,%ld],\"realm\":[%ld,%ld,%ld,%ld],"
           "\"spells_hex\":\"%s\",\"quests_hex\":\"%s\",\"light\":%d,\"fortune\":%d,"
           "\"total_items\":%u,\"top_items\":%u,\"nested_items\":%u,\"lesson\":%u,\"equipped\":%u,"
           "\"inventory_hash\":\"%08x\",\"keepsakes_hash\":\"%08x\",\"quest_receipt\":%d,"
           "\"prayer_cooldown\":[%ld,%ld],\"enchant_uses\":%d,"
           "\"preferences\":[%d,%d,%d,%d,%d,%d,%d]}\n",
           (unsigned char)player->level, (unsigned char)player->class, (unsigned char)player->race,
           life.remorts, life.blocked, player->experience, player->gold, player->rom_num,
           player->hpcur, player->hpmax, player->mpcur, player->mpmax,
           (unsigned char)player->strength, (unsigned char)player->dexterity, (unsigned char)player->constitution,
           (unsigned char)player->intelligence, (unsigned char)player->piety, player->alignment,
           player->proficiency[0], player->proficiency[1], player->proficiency[2], player->proficiency[3], player->proficiency[4],
           player->realm[0], player->realm[1], player->realm[2], player->realm[3], spells, quests,
           !!S_ISSET(player, SLIGHT), !!S_ISSET(player, SFORTU), possessions.total, possessions.top,
           possessions.nested, possessions.lesson, equipped, possessions.all, possessions.keepsakes,
           hd_store_read_claim(name, CLAIM_ID, CLAIM_DIGEST),
           player->lasttime[LT_PRAYD].ltime, player->lasttime[LT_PRAYD].interval,
           player->daily[DL_ENCHA].cur,
           !!F_ISSET(player, PPROMP), !!F_ISSET(player, PAUTHD), !!F_ISSET(player, PANSIC),
           !!F_ISSET(player, PNOBRD), !!F_ISSET(player, PNOAAT), !!F_ISSET(player, PMALES), !!F_ISSET(player, PCHAOS));
    free_crt(player);
}

static void seed(void)
{
    char password[80];
    long required, fee;
    if (!fgets(password, sizeof(password), stdin)) fail("missing synthetic password");
    password[strcspn(password, "\r\n")] = '\0';
    if (strlen(password) < 8 || strlen(password) > 14) fail("invalid synthetic password length");
    if (hd74_training_cost_for_remorts(1, 1, &required, &fee) || required != 1050 || fee != 525)
        fail("the reviewed native new-life training costs changed");
    seed_rooms();
    seed_player(REPLAY_NAME, HD74_LEVEL_CAP, password);
    seed_player(LOW_NAME, HD74_LEVEL_CAP - 1, password);
    memset(password, 0, sizeof(password));
    printf("{\"level_cap\":%u,\"mage_class\":%u,\"bard_class\":%u,"
           "\"training_xp\":%ld,\"training_gold\":%ld,\"light_spell_id\":%d,"
           "\"bard_hp\":%d,\"bard_mp\":%d,\"mage_hp\":%d,\"mage_mp\":%d,"
           "\"reset_stats\":[13,13,14,13,13]}\n",
           HD74_LEVEL_CAP, MAGE, BARD, required, fee, SLIGHT,
           class_stats[BARD].hpstart, class_stats[BARD].mpstart,
           class_stats[MAGE].hpstart, class_stats[MAGE].mpstart);
}

static void fund_training(void)
{
    creature *player = load(REPLAY_NAME);
    long required, fee;
    if (player->class != BARD || player->level != 1 || player->experience != 0 ||
            hd_store_verified_remorts(REPLAY_NAME) != 1 ||
            hd74_training_cost_for_remorts(1, 1, &required, &fee) ||
            required != 1050 || fee != 525 || player->gold < fee)
        fail("training setup does not match the first committed new life");
    player->experience = required;
    if (hd_store_save_player(REPLAY_NAME, player) != HD_STORE_OK)
        fail("synthetic earned-XP setup could not be saved");
    free_crt(player);
    inspect(REPLAY_NAME);
}

static void advance_bard(void)
{
    creature *player = load(REPLAY_NAME);
    if (player->class != BARD || player->level != 2 || !S_ISSET(player, SLIGHT) ||
            hd_store_verified_remorts(REPLAY_NAME) != 1)
        fail("second-life setup does not follow training and spell learning");
    player->level = HD74_LEVEL_CAP;
    player->experience = hd74_xp_for_life_next(HD74_LEVEL_CAP - 1, 1);
    if (player->experience < 0) fail("second-life cap XP unavailable");
    player->rom_num = 2048;
    player->hpcur = player->hpmax;
    player->mpcur = player->mpmax;
    player->lasttime[LT_ATTCK].ltime = player->lasttime[LT_SPELL].ltime = 0;
    player->lasttime[LT_ATTCK].interval = player->lasttime[LT_SPELL].interval = 0;
    if (hd_store_save_player(REPLAY_NAME, player) != HD_STORE_OK)
        fail("synthetic second-life cap setup could not be saved");
    free_crt(player);
    inspect(REPLAY_NAME);
}

int main(int argc, char **argv)
{
    require_synthetic_root();
    if (argc < 2 || argc > 3) fail("unknown synthetic operation");
    if (!strcmp(argv[1], "inspect") && argc == 3 && allowed_name(argv[2])) inspect(argv[2]);
    else {
        if (argc != 2) fail("mutation operations do not accept player names");
        marker(MUTATION_MARKER, MUTATION_SIGNATURE);
        if (!strcmp(argv[1], "seed")) seed();
        else if (!strcmp(argv[1], "fund-training")) fund_training();
        else if (!strcmp(argv[1], "advance-bard")) advance_bard();
        else fail("unknown synthetic mutation");
    }
    return 0;
}
