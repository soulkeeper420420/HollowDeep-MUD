/* Independent gameplay checks of the real bounty module. The store double
 * models an atomic character+receipt commit and uncertain writes; the separate
 * native-store suite exercises actual serialization and recovery. */
#include "mstruct.h"
#include "hollowdeep_bounty.h"
#include "hollowdeep_home.h"
#include "hollowdeep_staff.h"
#include "hd_flags.h"
#include <assert.h>
#include <limits.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct { creature *ply; iobuf *io; extra *extr; } Ply[PMAX];
int Tablesize = PMAX;

int hd_bounty(creature *, cmd *);
void hd_bounty_monster_origin(creature *, int);
void hd_bounty_monster_forget(creature *);
void hd_bounty_kill(creature *, creature *);
void hd_bounty_restore_room(room *);

enum store_mode { COMMIT, FAIL, UNCERTAIN_BEFORE, UNCERTAIN_AFTER, CONFLICT };
struct durable {
    char name[20];
    struct hd_bounty_record record;
    long gold, xp;
};
static struct durable disk[3];
static creature hero, ally, watcher, beast;
static room location[4];
static iobuf connections[3];
static extra transients[3];
static etag contribution[3];
static int fenced[PMAX], staff_role[PMAX];
static long clock_now;
static enum store_mode write_mode;
static unsigned checks, reads, writes, reloads, fences;
static int fail_reads, last_output_fd;
static creature template_record;
static int template_read_failure, template_expected_id;
static unsigned template_loads, template_frees;
static char output[65536];
static const char *const contract_ids[] = {
    "mansion-rats", "sewer-sweep", "goblin-patrol", "goblin-guards",
    "moat-alligators", "moat-crocodiles", "crypt-keeper", "pirate-captain", "paranoid-wizard"
};

#define CHECK(test) do { if (!(test)) { \
    fprintf(stderr, "FAIL %s:%d: %s\nOutput:\n%s\n", __FILE__, __LINE__, #test, output); \
    exit(1); } ++checks; } while (0)

long hd_bounty_test_now(void) { return clock_now; }

void print(int fd, const char *format, ...)
{
    va_list args;
    size_t used = strlen(output);
    CHECK(used < sizeof output - 1);
    last_output_fd = fd;
    va_start(args, format);
    vsnprintf(output + used, sizeof output - used, format, args);
    va_end(args);
}

int hd_staff_role(creature *player)
{
    return player && player->fd >= 0 && player->fd < PMAX ? staff_role[player->fd] : -1;
}

int load_crt(int template_id, creature **out)
{
    ++template_loads;
    CHECK(out != NULL);
    *out = NULL;
    if (template_read_failure == 1 || template_id != template_expected_id) return -1;
    if (template_read_failure == 3) return 0;
    *out = malloc(sizeof **out);
    CHECK(*out != NULL);
    **out = template_record;
    return template_read_failure == 2 ? -1 : 0;
}

void free_crt(creature *monster)
{
    CHECK(monster != NULL && monster != &beast);
    ++template_frees;
    hd_bounty_monster_forget(monster);
    free(monster);
}

int hd_home_pending_reload(const creature *player)
{
    return player && player->fd >= 0 && player->fd < PMAX && fenced[player->fd];
}

void hd_bounty_fence(creature *player)
{
    CHECK(player && player->fd >= 0 && player->fd < PMAX);
    fenced[player->fd] = 1;
    ++fences;
}

int hd_bounty_reload(creature *player)
{
    hd_bounty_fence(player);
    ++reloads;
    return DISCONNECT;
}

static struct durable *row(const char *name)
{
    unsigned i;
    for (i = 0; i < 3; ++i) if (!strcmp(disk[i].name, name)) return &disk[i];
    return NULL;
}

int hd_bounty_read(const char *name, struct hd_bounty_record *out)
{
    struct durable *saved = row(name);
    ++reads;
    if (fail_reads || !saved || !out) return 0;
    *out = saved->record;
    return 1;
}

int hd_bounty_update(creature *player, const struct hd_bounty_record *expected,
                     const struct hd_bounty_record *next, long gold, long xp)
{
    struct durable *saved = row(player->name);
    ++writes;
    CHECK(saved && expected && next);
    CHECK(!hd_home_pending_reload(player));
    CHECK(!memcmp(expected, &saved->record, sizeof *expected));
    CHECK(next->revision == expected->revision);
    CHECK(gold >= 0 && xp >= 0);
    CHECK(player->gold <= HD_BOUNTY_REWARD_LIMIT - gold);
    CHECK(player->experience <= HD_BOUNTY_REWARD_LIMIT - xp);
    if (write_mode == FAIL) return HD_HOME_FAILURE;
    if (write_mode == CONFLICT) return HD_HOME_CONFLICT;
    if (write_mode == UNCERTAIN_BEFORE) return HD_HOME_UNCERTAIN;
    saved->record = *next;
    saved->record.revision++;
    saved->gold = player->gold + gold;
    saved->xp = player->experience + xp;
    if (write_mode == UNCERTAIN_AFTER) return HD_HOME_UNCERTAIN;
    player->gold = saved->gold;
    player->experience = saved->xp;
    return HD_HOME_OK;
}

static void init_player(creature *player, unsigned index, const char *name)
{
    int fd = (int)index + 1;
    memset(player, 0, sizeof *player);
    strcpy(player->name, name);
    player->type = PLAYER;
    player->class = FIGHTER;
    player->level = 60;
    player->hpcur = player->hpmax = 100;
    player->fd = fd;
    player->parent_rom = &location[index];
    player->gold = 1000;
    player->experience = 2000;
    Ply[fd].ply = player;
    Ply[fd].io = &connections[index];
    Ply[fd].extr = &transients[index];
    staff_role[fd] = HD_ROLE_PLAYER;
    strcpy(disk[index].name, name);
    disk[index].gold = player->gold;
    disk[index].xp = player->experience;
}

static void reset(void)
{
    hd_bounty_monster_forget(&beast);
    memset(disk, 0, sizeof disk);
    memset(Ply, 0, sizeof Ply);
    memset(location, 0, sizeof location);
    memset(contribution, 0, sizeof contribution);
    memset(connections, 0, sizeof connections);
    memset(transients, 0, sizeof transients);
    memset(fenced, 0, sizeof fenced);
    memset(staff_role, 0, sizeof staff_role);
    init_player(&hero, 0, "Hunter");
    init_player(&ally, 1, "Ranger");
    init_player(&watcher, 2, "Observer");
    clock_now = 20000L * 86400L + 300;
    write_mode = COMMIT;
    fail_reads = 0;
    template_read_failure = 0;
    template_expected_id = 17;
    template_loads = template_frees = 0;
    memset(&template_record, 0, sizeof template_record);
    reads = writes = reloads = fences = 0;
    output[0] = 0;
    last_output_fd = -1;
}

static int command(creature *player, const char *line)
{
    cmd input;
    memset(&input, 0, sizeof input);
    CHECK(strlen(line) < sizeof input.fullstr);
    strcpy(input.fullstr, line);
    /* Deliberately poison legacy parse fields: numbers/articles are lossy in
     * the native parser, so the command must validate the original input. */
    input.num = 1;
    strcpy(input.str[0], "bounty");
    output[0] = 0;
    return hd_bounty(player, &input);
}

static void at(creature *player, int room_number)
{
    player->parent_rom->rom_num = room_number;
}

static void accept(creature *player, int board, unsigned id)
{
    char input[64];
    struct durable *saved = row(player->name);
    at(player, board);
    CHECK(id >= 1 && id <= 9);
    snprintf(input, sizeof input, "bounty accept %s", contract_ids[id - 1]);
    command(player, input);
    CHECK(saved->record.active_id == id);
    CHECK(saved->record.progress == 0);
}

static void monster(int template_id, const char *name, int room_number)
{
    hd_bounty_monster_forget(&beast);
    memset(&beast, 0, sizeof beast);
    memset(contribution, 0, sizeof contribution);
    strcpy(beast.name, name);
    beast.type = MONSTER;
    beast.fd = -1;
    beast.hpmax = 100;
    beast.hpcur = 100;
    beast.experience = 100;
    location[3].rom_num = room_number;
    beast.parent_rom = &location[3];
    memset(location[3].perm_mon, 0, sizeof location[3].perm_mon);
    if (template_id == 154 || template_id == 319 || template_id == 331) {
        F_SET(&beast, MPERMT);
        location[3].perm_mon[0].misc = template_id;
    }
    hd_bounty_monster_origin(&beast, template_id);
    beast.hpcur = 0;
}

static void kill(creature *player, int template_id, const char *name, int room_number)
{
    monster(template_id, name, room_number);
    player->parent_rom = &location[3];
    strcpy(contribution[0].enemy, player->name);
    contribution[0].damage = 100;
    beast.first_enm = &contribution[0];
    output[0] = 0;
    hd_bounty_kill(player, &beast);
}

static void reconnect(creature *player)
{
    struct durable *saved = row(player->name);
    fenced[player->fd] = 0;
    player->gold = saved->gold;
    player->experience = saved->xp;
    write_mode = COMMIT;
    command(player, "bounty active");
}

static void test_catalog_and_claims(void)
{
    static const struct {
        unsigned id, rep, count;
        int board, target, room;
        const char *name;
        long gold, xp, day;
    } cases[] = {
        {1, 1, 6, 2, 17, 200, "giant rat", 30, 25, 20000},
        {2, 1, 6, 2, 40, 240, "sewer rat", 50, 60, 20001},
        {3, 1, 6, 1000, 322, 3010, "goblin", 50, 60, 20000},
        {4, 2, 4, 1000, 502, 3024, "goblin guard", 75, 100, 20001},
        {5, 2, 4, 2002, 218, 2053, "alligator", 100, 150, 20000},
        {6, 3, 4, 2002, 219, 2053, "crocodile", 150, 200, 20001},
        {7, 5, 1, 2, 154, 1392, "the crypt keeper", 150, 200, 20014},
        {8, 6, 1, 1000, 319, 967, "pirate captain", 200, 250, 20000},
        {9, 5, 1, 2002, 331, 3088, "paranoid wizard", 150, 150, 20007}
    };
    unsigned i, n;
    for (i = 0; i < sizeof cases / sizeof cases[0]; ++i) {
        struct hd_bounty_record finished;
        unsigned before;
        reset();
        clock_now = cases[i].day * 86400L + 300;
        accept(&hero, cases[i].board, cases[i].id);
        for (n = 0; n < cases[i].count; ++n) {
            kill(&hero, cases[i].target, cases[i].name, cases[i].room);
            CHECK(disk[0].record.progress == n + 1);
        }
        before = writes;
        kill(&hero, cases[i].target, cases[i].name, cases[i].room);
        CHECK(disk[0].record.progress == cases[i].count && writes == before);
        command(&hero, "bounty claim");
        CHECK(hero.gold == 1000 && hero.experience == 2000);
        at(&hero, cases[i].id <= 6 ? cases[i].board : 2002);
        command(&hero, "bounty claim");
        CHECK(hero.gold == 1000 + cases[i].gold && hero.experience == 2000 + cases[i].xp);
        CHECK(disk[0].record.active_id == 0 && disk[0].record.progress == 0);
        CHECK(disk[0].record.completed == 1 && disk[0].record.reputation == cases[i].rep);
        CHECK(disk[0].record.last_claim[cases[i].id - 1] != 0);
        CHECK(disk[0].record.history_count == 1);
        CHECK(strstr(output, "charter earned"));
        command(&hero, "bounty guild");
        CHECK(strstr(output, "Chartered Novice"));
        finished = disk[0].record;
        before = writes;
        command(&hero, "bounty claim");
        reconnect(&hero);
        command(&hero, "bounty claim");
        CHECK(writes == before && !memcmp(&finished, &disk[0].record, sizeof finished));
        CHECK(hero.gold == 1000 + cases[i].gold && hero.experience == 2000 + cases[i].xp);
    }
    puts("PASS: all nine regional/weekly contracts, exact fixed rewards, bounded progress and repeated claims");
}

static void test_rotation_and_persistence(void)
{
    struct hd_bounty_record before;
    unsigned writes_before;
    reset();
    at(&hero, 2);
    command(&hero, "bounty accept sewer-sweep");
    CHECK(!disk[0].record.active_id);
    command(&hero, "bounty accept goblin-patrol");
    CHECK(!disk[0].record.active_id);
    accept(&hero, 2, 1);
    before = disk[0].record;
    command(&hero, "bounty accept pirate-captain");
    CHECK(!memcmp(&before, &disk[0].record, sizeof before));
    kill(&hero, 17, "giant rat", 200);
    clock_now = 20001L * 86400L;
    reconnect(&hero);
    CHECK(disk[0].record.active_id == 1 && disk[0].record.progress == 1);
    hero.class = CLERIC;
    hero.level = 1;
    reconnect(&hero);
    CHECK(disk[0].record.active_id == 1 && disk[0].record.progress == 1);
    hero.level = 60;
    at(&hero, 2);
    command(&hero, "bounty abandon");
    CHECK(!disk[0].record.active_id && !disk[0].record.progress);
    CHECK(!disk[0].record.completed && !disk[0].record.reputation);
    accept(&hero, 2, 2);
    command(&hero, "bounty abandon");
    clock_now = 20000L * 86400L + 86399L;
    accept(&hero, 2, 1);
    command(&hero, "bounty abandon");
    clock_now++;
    accept(&hero, 2, 2);
    command(&hero, "bounty abandon");
    clock_now = 20000L * 86400L;
    accept(&hero, 2, 8);
    kill(&hero, 319, "pirate captain", 967);
    at(&hero, 2);
    command(&hero, "bounty claim");
    before = disk[0].record;
    command(&hero, "bounty accept pirate-captain");
    CHECK(!memcmp(&before, &disk[0].record, sizeof before));
    clock_now = 20007L * 86400L;
    accept(&hero, 2, 9);
    command(&hero, "bounty abandon");
    clock_now = 20000L * 86400L;
    writes_before = writes;
    command(&hero, "bounty accept pirate-captain");
    CHECK(writes == writes_before && !disk[0].record.active_id);
    puts("PASS: daily/weekly rotation, one active contract, abandonment, reconnect/remort and rollback claim guards");
}

static void test_target_and_contribution_guards(void)
{
    unsigned before, i;
    const int flags[] = {MCHARM, MDMFOL, MTRADE, MUNKIL};
    reset();
    accept(&hero, 2, 1);
    before = writes;
    kill(&hero, 17, "giant rat", 3219);
    CHECK(writes == before);
    kill(&hero, 16, "giant rat", 200);
    CHECK(writes == before);
    monster(17, "giant rat", 200);
    hero.parent_rom = beast.parent_rom;
    strcpy(contribution[0].enemy, hero.name);
    contribution[0].damage = 100;
    beast.first_enm = &contribution[0];
    hd_bounty_monster_forget(&beast);
    hd_bounty_kill(&hero, &beast);
    CHECK(writes == before);
    for (i = 0; i < sizeof flags / sizeof flags[0]; ++i) {
        monster(17, "giant rat", 200);
        strcpy(contribution[0].enemy, hero.name);
        contribution[0].damage = 100;
        beast.first_enm = &contribution[0];
        F_SET(&beast, flags[i]);
        hd_bounty_kill(&hero, &beast);
        CHECK(writes == before);
    }
    monster(17, "giant rat", 200);
    strcpy(contribution[0].enemy, hero.name);
    contribution[0].damage = 100;
    beast.first_enm = &contribution[0];
    beast.following = &ally;
    hd_bounty_kill(&hero, &beast);
    CHECK(writes == before);
    beast.following = NULL;
    transients[1].alias_crt = &beast;
    hd_bounty_kill(&hero, &beast);
    CHECK(writes == before);
    transients[1].alias_crt = NULL;
    beast.hpcur = 1;
    hd_bounty_kill(&hero, &beast);
    CHECK(writes == before);
    beast.hpcur = 0;
    contribution[0].damage = 0;
    hd_bounty_kill(&hero, &beast);
    CHECK(writes == before);
    contribution[0].damage = 1;
    beast.experience = 1;
    hd_bounty_kill(&hero, &beast);
    CHECK(writes == before);
    contribution[0].damage = 100;
    beast.experience = 100;
    hero.parent_rom = &location[0];
    location[0].rom_num = 200;
    hd_bounty_kill(&hero, &beast);
    CHECK(writes == before);
    hero.parent_rom = beast.parent_rom;
    hero.hpcur = 0;
    hd_bounty_kill(&hero, &beast);
    CHECK(writes == before);
    hero.hpcur = 100;
    staff_role[hero.fd] = HD_ROLE_ADMIN;
    hd_bounty_kill(&hero, &beast);
    CHECK(writes == before);
    staff_role[hero.fd] = HD_ROLE_PLAYER;
    /* Native NPC records may carry fd == 0. The real possession relation,
     * rather than this legacy field, must determine whether credit is denied. */
    beast.fd = 0;
    hd_bounty_kill(&hero, &beast);
    CHECK(disk[0].record.progress == 1);
    hd_bounty_kill(&hero, &beast);
    CHECK(disk[0].record.progress == 1);
    puts("PASS: regional identity, server provenance, living/remote/noncontributor/pet/staff exclusions and duplicate kill guard");
}

static void test_private_contributors(void)
{
    reset();
    accept(&hero, 2, 1);
    accept(&ally, 2, 1);
    accept(&watcher, 2, 1);
    monster(17, "giant rat", 200);
    hero.parent_rom = ally.parent_rom = watcher.parent_rom = beast.parent_rom;
    strcpy(contribution[0].enemy, hero.name);
    strcpy(contribution[1].enemy, ally.name);
    contribution[0].damage = 70;
    contribution[1].damage = 30;
    contribution[0].next_tag = &contribution[1];
    beast.first_enm = &contribution[0];
    ally.following = watcher.following = &hero;
    hd_bounty_kill(&hero, &beast);
    CHECK(disk[0].record.progress == 1 && !disk[1].record.progress && !disk[2].record.progress);
    hd_bounty_kill(&ally, &beast);
    CHECK(disk[1].record.progress == 1);
    hd_bounty_kill(&watcher, &beast);
    CHECK(!disk[2].record.progress);
    command(&watcher, "bounty active Hunter");
    CHECK(!strstr(output, "Hunter") && !disk[2].record.progress);
    command(&hero, "bounty active");
    CHECK(last_output_fd == hero.fd && !strstr(output, "Ranger"));
    puts("PASS: independent contributing players and private active state; idle follower receives no credit");
}

static void test_weekly_origin_and_room_notice(void)
{
    unsigned before, i;
    int room_ids[] = {2, 1000, 2002};
    char singular[65536];
    reset();
    for (i = 0; i < 3; ++i) {
        at(&hero, room_ids[i]);
        output[0] = 0;
        hd_bounty_room_notice(&hero);
        CHECK(strstr(output, "regional bounty board"));
    }
    at(&hero, 1);
    output[0] = 0;
    hd_bounty_room_notice(&hero);
    CHECK(!output[0]);
    at(&hero, 2);
    command(&hero, "bounty");
    strcpy(singular, output);
    command(&hero, "bounties");
    CHECK(!strcmp(singular, output));
    accept(&hero, 2, 8);
    before = writes;
    for (i = 0; i < 3; ++i) {
        monster(319, "pirate captain", 967);
        hero.parent_rom = beast.parent_rom;
        strcpy(contribution[0].enemy, hero.name);
        contribution[0].damage = 100;
        beast.first_enm = &contribution[0];
        if (i == 0) F_CLR(&beast, MPERMT);
        if (i == 1) location[3].perm_mon[0].misc = 154;
        if (i == 2) strcpy(beast.name, "renamed captain");
        hd_bounty_kill(&hero, &beast);
        CHECK(writes == before && !disk[0].record.progress);
    }
    kill(&hero, 319, "pirate captain", 967);
    CHECK(disk[0].record.progress == 1);
    puts("PASS: board discovery/alias and permanent, unrenamed weekly boss identity");
}

static void persisted_monster(ctag *entry)
{
    /* Build a saved permanent directly, without a wandering spawn roll. */
    monster(0, "giant rat", 200);
    hd_bounty_monster_forget(&beast);
    beast.hpcur = 50;
    beast.level = 2;
    strcpy(beast.key[0], "rat");
    strcpy(beast.key[1], "giant");
    template_record = beast;
    template_record.hpcur = template_record.hpmax;
    template_record.parent_rom = NULL;
    F_SET(&beast, MPERMT);
    location[3].perm_mon[0].misc = 17;
    entry->crt = &beast;
    entry->next_tag = NULL;
    location[3].first_mon = entry;
    hero.parent_rom = &location[3];
    strcpy(contribution[0].enemy, hero.name);
    contribution[0].damage = 100;
    beast.first_enm = &contribution[0];
}

static void test_persisted_natural_origins(void)
{
    unsigned i, before;
    ctag entry;
    reset();
    accept(&hero, 2, 1);
    persisted_monster(&entry);
    before = writes;
    beast.hpcur = 0;
    hd_bounty_kill(&hero, &beast);
    CHECK(writes == before && !disk[0].record.progress);
    beast.hpcur = 50;
    hd_bounty_restore_room(&location[3]);
    CHECK(template_loads == 1 && template_frees == 1);
    beast.hpcur = 0;
    hd_bounty_kill(&hero, &beast);
    CHECK(disk[0].record.progress == 1);
    hd_bounty_kill(&hero, &beast);
    CHECK(disk[0].record.progress == 1);
    /* A saved creature is trusted only after the successful room-read hook
     * validates its permanent population entry and original template. */
    for (i = 0; i < 21; ++i) {
        reset();
        accept(&hero, 2, 1);
        persisted_monster(&entry);
        before = writes;
        switch (i) {
        case 0: strcpy(beast.name, "renamed rat"); break;
        case 1: strcpy(beast.key[0], "counterfeit"); break;
        case 2: ++beast.level; break;
        case 3: ++beast.class; break;
        case 4: ++beast.race; break;
        case 5: ++beast.hpmax; break;
        case 6: ++beast.experience; break;
        case 7: location[3].rom_num = 3219; break;
        case 8: location[3].perm_mon[0].misc = 40; break;
        case 9: F_CLR(&beast, MPERMT); break;
        case 10: F_SET(&beast, MTRADE); break;
        case 11: F_SET(&beast, MCHARM); break;
        case 12: F_SET(&beast, MDMFOL); break;
        case 13: F_SET(&beast, MUNKIL); break;
        case 14: beast.following = &ally; break;
        case 15: transients[1].alias_crt = &beast; break;
        case 16: beast.hpcur = 0; break;
        case 17: beast.hpcur = beast.hpmax + 1; break;
        case 18: beast.parent_rom = &location[0]; break;
        case 19: beast.type = PLAYER; break;
        case 20: memset(beast.name, 'x', sizeof beast.name); break;
        }
        hd_bounty_restore_room(&location[3]);
        /* Remove transient exclusions after the attempted restore to prove
         * the rejected restoration did not leave an origin behind. */
        beast.type = MONSTER;
        beast.parent_rom = &location[3];
        location[3].rom_num = 200;
        beast.following = NULL;
        transients[1].alias_crt = NULL;
        F_CLR(&beast, MTRADE); F_CLR(&beast, MCHARM);
        F_CLR(&beast, MDMFOL); F_CLR(&beast, MUNKIL);
        beast.hpcur = 0;
        hd_bounty_kill(&hero, &beast);
        CHECK(writes == before && !disk[0].record.progress);
        CHECK(template_loads == template_frees);
    }
    reset();
    accept(&hero, 2, 1);
    persisted_monster(&entry);
    template_read_failure = 1;
    hd_bounty_restore_room(&location[3]);
    CHECK(template_loads == 1 && !template_frees);
    beast.hpcur = 0;
    hd_bounty_kill(&hero, &beast);
    CHECK(!disk[0].record.progress);
    puts("PASS: restored permanent provenance, authoritative template fields, malformed/changed population and failed template reads");
}

static void ready_daily(void)
{
    unsigned i;
    accept(&hero, 2, 1);
    for (i = 0; i < 6; ++i) kill(&hero, 17, "giant rat", 200);
    at(&hero, 2);
}

static void test_transaction_failures(void)
{
    enum store_mode modes[] = {FAIL, UNCERTAIN_BEFORE, UNCERTAIN_AFTER, CONFLICT};
    unsigned i;
    for (i = 0; i < sizeof modes / sizeof modes[0]; ++i) {
        struct hd_bounty_record before;
        unsigned previous;
        reset();
        ready_daily();
        before = disk[0].record;
        write_mode = modes[i];
        command(&hero, "bounty claim");
        CHECK(!strstr(output, "charter earned!"));
        CHECK(hero.gold == 1000 && hero.experience == 2000);
        if (modes[i] == UNCERTAIN_AFTER) {
            CHECK(disk[0].gold == 1030 && disk[0].xp == 2025 && disk[0].record.completed == 1);
        } else CHECK(!memcmp(&before, &disk[0].record, sizeof before));
        if (modes[i] == FAIL) {
            CHECK(!fenced[hero.fd]);
        } else {
            CHECK(fenced[hero.fd] && reloads == 1);
            previous = writes;
            command(&hero, "bounty claim");
            CHECK(writes == previous);
        }
        reconnect(&hero);
        command(&hero, "bounty claim");
        CHECK(hero.gold == 1030 && hero.experience == 2025 && disk[0].record.completed == 1);
        command(&hero, "bounty claim");
        CHECK(hero.gold == 1030 && hero.experience == 2025 && disk[0].record.completed == 1);
    }
    reset();
    accept(&hero, 2, 1);
    write_mode = UNCERTAIN_AFTER;
    kill(&hero, 17, "giant rat", 200);
    CHECK(fenced[hero.fd] && fences == 1 && reloads == 0 && disk[0].record.progress == 1);
    reconnect(&hero);
    CHECK(disk[0].record.progress == 1);
    write_mode = FAIL;
    kill(&hero, 17, "giant rat", 200);
    CHECK(disk[0].record.progress == 1 && !fenced[hero.fd]);
    puts("PASS: rejected and uncertain claims/progress, conflict fences, recovery and exactly-once rewards");
}

static void test_history_rank_and_corruption(void)
{
    unsigned n, i, before;
    struct hd_bounty_record saved;
    reset();
    for (n = 0; n < 10; ++n) {
        unsigned id = n % 2 ? 2 : 1;
        clock_now = (20000L + n) * 86400L + 300;
        accept(&hero, 2, id);
        for (i = 0; i < 6; ++i)
            kill(&hero, id == 1 ? 17 : 40, id == 1 ? "giant rat" : "sewer rat", id == 1 ? 200 : 240);
        at(&hero, 2);
        command(&hero, "bounty claim");
        CHECK(disk[0].record.completed == n + 1 && disk[0].record.reputation == n + 1);
        CHECK(disk[0].record.history_count == (n < 5 ? n + 1 : 5));
        CHECK(disk[0].record.history_id[0] == id && disk[0].record.history_day[0] == 20001 + n);
    }
    for (i = 0; i < 5; ++i) CHECK(disk[0].record.history_day[i] == 20010 - i);
    CHECK(strstr(output, "Tracker"));
    hero.class = MAGE;
    hero.level = 1;
    reconnect(&hero);
    before = writes;
    command(&hero, "bounty rank");
    command(&hero, "bounty guild");
    CHECK(strstr(output, "Brownhaven seal 2/2 - earned"));
    command(&hero, "bounty rank");
    CHECK(strstr(output, "Tracker") && strstr(output, "10") && !strstr(output, "Ranger"));
    command(&hero, "bounty history");
    CHECK(writes == before && disk[0].record.completed == 10);
    command(&ally, "bounty rank");
    CHECK(strstr(output, "Rank: Novice") && !strstr(output, "HUNTER RECORD / Hunter"));
    saved = disk[0].record;
    disk[0].record.active_id = 10;
    command(&hero, "bounty active");
    CHECK(writes == before && strstr(output, "host check"));
    disk[0].record = saved;
    disk[0].record.history_count = 6;
    command(&hero, "bounty history");
    CHECK(writes == before && strstr(output, "host check"));
    disk[0].record = saved;
    disk[0].record.history_id[0] = 0;
    command(&hero, "bounty history");
    CHECK(writes == before && strstr(output, "host check"));
    disk[0].record = saved;
    hero.level = 60;
    clock_now = 20000L * 86400L;
    at(&hero, 2);
    command(&hero, "bounty accept mansion-rats");
    CHECK(writes == before && !disk[0].record.active_id);
    puts("PASS: bounded latest-five history, earned rank, personal/remort retention and corrupt/clock-backward records");
}

static void test_elites(void)
{
    unsigned i, elites = 0;
    reset();
    for (i = 0; i < 16; i++) {
        monster(17, "giant rat", 200);
        if (strstr(beast.name, "[Elite]")) {
            elites++;
            CHECK(beast.hpmax == 125 && beast.experience == 150);
        } else CHECK(beast.hpmax == 100 && beast.experience == 100);
        monster(154, "the crypt keeper", 1392);
        CHECK(beast.hpmax == 100 && beast.experience == 100);
        monster(17, "giant rat", 2);
        CHECK(beast.hpmax == 100 && beast.experience == 100);
    }
    CHECK(elites == 2);
    command(&hero, "bounty elite");
    CHECK(strstr(output, "[Posted]") && strstr(output, "50% more") && !writes);
}

static void test_validation_and_readonly(void)
{
    static const char *bad[] = {
        "bounty accept", "bounty accept 0", "bounty accept -1", "bounty accept 10",
        "bounty accept 1 extra", "bounty accept 1x",
        "bounty accept 1 2", "bounty claim 1", "bounty abandon now",
        "bounty history Hunter", "bounty rank Hunter", "bounty active Hunter",
        "bounty accept the 1", "bounty accept 99999999999999999999999999"
    };
    static const char *read_only[] = {"bounty", "bounty board", "bounty list", "bounty info mansion-rats",
                                    "bounty active", "bounty history", "bounty rank"};
    unsigned i, before;
    creature impostor;
    char plain[65536], malformed[256];
    reset();
    at(&hero, 2);
    for (i = 0; i < sizeof bad / sizeof bad[0]; ++i) {
        command(&hero, bad[i]);
        CHECK(!writes && !disk[0].record.active_id);
    }
    for (i = 0; i < sizeof read_only / sizeof read_only[0]; ++i) {
        command(&hero, read_only[i]);
        CHECK(!writes && output[0]);
    }
    command(&hero, "bounty guild");
    CHECK(strstr(output, "Applicant") && strstr(output, "Guild dispatch"));
    command(&hero, "bounty brownhaven");
    CHECK(strstr(output, "Town Square") && strstr(output, "Lantern Cloak - 10 more"));
    command(&hero, "bounty oceancrest");
    CHECK(strstr(output, "Memorial Fountain") && strstr(output, "Tide Ring - 20 more"));
    command(&hero, "bounty kista");
    CHECK(strstr(output, "Stables and Exercise Yard") && strstr(output, "Trailguard Cloak"));
    CHECK(!writes);
    command(&hero, "bounty board");
    strcpy(plain, output);
    F_SET(&hero, PANSIC);
    command(&hero, "bounty board");
    CHECK(!strcmp(plain, output));
    F_CLR(&hero, PANSIC);
    hero.level = 1;
    command(&hero, "bounty accept mansion-rats");
    CHECK(!writes);
    hero.level = 60;
    hero.hpcur = 0;
    command(&hero, "bounty accept mansion-rats");
    CHECK(!writes);
    hero.hpcur = 100;
    hero.class = CARETAKER;
    command(&hero, "bounty accept mansion-rats");
    CHECK(!writes);
    hero.class = FIGHTER;
    staff_role[hero.fd] = HD_ROLE_ADMIN;
    command(&hero, "bounty accept mansion-rats");
    CHECK(!writes);
    staff_role[hero.fd] = -1;
    command(&hero, "bounty accept mansion-rats");
    CHECK(!writes);
    staff_role[hero.fd] = HD_ROLE_PLAYER;
    impostor = hero;
    command(&impostor, "bounty accept 1");
    CHECK(!writes);
    transients[0].alias_crt = &beast;
    command(&hero, "bounty accept mansion-rats");
    CHECK(!writes);
    transients[0].alias_crt = NULL;
    fail_reads = 1;
    command(&hero, "bounty accept mansion-rats");
    CHECK(!writes);
    fail_reads = 0;
    clock_now = 0;
    command(&hero, "bounty accept mansion-rats");
    CHECK(!writes);
    clock_now = 20000L * 86400L;
    memset(malformed, 'x', sizeof malformed - 1);
    malformed[sizeof malformed - 1] = 0;
    command(&hero, malformed);
    CHECK(!writes);
    ready_daily();
    hero.gold = HD_BOUNTY_REWARD_LIMIT - 29;
    before = writes;
    command(&hero, "bounty claim");
    CHECK(writes == before && disk[0].record.active_id == 1);
    hero.gold = 1000;
    hero.experience = HD_BOUNTY_REWARD_LIMIT - 24;
    command(&hero, "bounty claim");
    CHECK(writes == before && disk[0].record.active_id == 1);
    hero.experience = 2000;
    command(&hero, "bounty claim");
    CHECK(hero.gold == 1030 && hero.experience == 2025);
    puts("PASS: strict command/session/role/level validation, read failures, readonly views, plain/ANSI parity and overflow guards");
}

#include "bounty_guild_test.inc"

static void test_progress_alert_preferences(void)
{
    hd_bank preferences;
    char path[256];
    FILE *record;
    unsigned previous, n;
    reset();
    accept(&hero, 2, 1);
    command(&hero, "bounty alerts");
    CHECK(strstr(output, "Bounty progress alerts on."));
    CHECK(hd_bank_update('P', hero.name, HD_MUTE_BONUS, 1));
    previous = writes;
    command(&hero, "bounty alerts off");
    CHECK(strstr(output, "Bounty progress alerts off.") && writes == previous);
    CHECK(hd_bank_read(&preferences, 'P', hero.name));
    CHECK(hd_bit(&preferences, HD_MUTE_BONUS) && hd_bit(&preferences, HD_MUTE_BOUNTY_PROGRESS));
    command(&ally, "bounty alerts");
    CHECK(strstr(output, "Bounty progress alerts on."));
    reconnect(&hero);
    command(&hero, "bounties alerts");
    CHECK(strstr(output, "Bounty progress alerts off."));
    command(&hero, "bounty alerts invalid");
    CHECK(strstr(output, "Use bounty alerts"));
    for (n = 0; n < 5; n++) {
        kill(&hero, 17, "giant rat", 200);
        CHECK(disk[0].record.progress == n + 1 && !strstr(output, "Bounty:"));
    }
    kill(&hero, 17, "giant rat", 200);
    CHECK(disk[0].record.progress == 6 && strstr(output, "READY TO CLAIM"));
    command(&hero, "bounty active");
    CHECK(strstr(output, "6/6"));
    at(&hero, 2);
    command(&hero, "bounty claim");
    CHECK(strstr(output, "Bounty claimed:") && disk[0].record.completed == 1);
    command(&hero, "bounty alerts on");
    CHECK(strstr(output, "Bounty progress alerts on."));
    CHECK(hd_bank_read(&preferences, 'P', hero.name));
    CHECK(hd_bit(&preferences, HD_MUTE_BONUS) && !hd_bit(&preferences, HD_MUTE_BOUNTY_PROGRESS));

    /* Corrupt preference records must not be overwritten or hide messages. */
    CHECK(hd_flag_path(path, 'P', hero.name));
    record = fopen(path, "wb");
    CHECK(record != NULL && fputs("broken", record) >= 0 && !fclose(record));
    command(&hero, "bounty alerts off");
    CHECK(strstr(output, "preferences unavailable"));
    CHECK(!hd_bank_read(&preferences, 'P', hero.name));
    reset();
    accept(&hero, 2, 1);
    kill(&hero, 17, "giant rat", 200);
    CHECK(disk[0].record.progress == 1 && strstr(output, "Bounty:"));
    CHECK(unlink(path) == 0);
    puts("PASS: personal bounty preferences preserve progress, completion, rewards and independent bonus flags");
}

static void test_monster_template_policies(void)
{
    hd_bank bank;
    char path[256];
    FILE *record;
    unsigned i, elites;
    reset();
    guild_template(0);
    command(&hero, "bounty monsterflags mansion-rats NO_ELITE on");
    CHECK(strstr(output, "Native DM required") && !template_loads);
    CHECK(hd_bank_read(&bank, 'M', "17") && !hd_bit(&bank, HD_MONSTER_NO_ELITE));
    hero.class = DM;
    F_SET(&hero, PALIAS);
    command(&hero, "bounty monsterflags mansion-rats NO_ELITE on");
    CHECK(strstr(output, "Native DM required"));
    F_CLR(&hero, PALIAS);
    command(&hero, "bounty monsterflags mansion-rats");
    CHECK(strstr(output, "every 8 eligible") && !template_loads);
    command(&hero, "bounty monsterflags mansion-rats NO_ELITE");
    CHECK(strstr(output, "bounty monsterflags <contract-id>") && !template_loads);
    command(&hero, "bounty monsterflags ../bad NO_ELITE on");
    CHECK(strstr(output, "Unknown bounty template") && !template_loads);
    template_read_failure = 1;
    command(&hero, "bounty monsterflags mansion-rats NO_ELITE on");
    CHECK(strstr(output, "No flags changed"));
    template_read_failure = 0;
    command(&hero, "bounty monsterflags mansion-rats NO_ELITE on");
    CHECK(strstr(output, "Updated NO_ELITE") && strstr(output, "promotion: disabled"));
    command(&hero, "bounty monsterflags mansion-rats ELITE_FREQUENT on");
    CHECK(strstr(output, "Updated ELITE_FREQUENT") && strstr(output, "promotion: disabled"));
    for (i = 0; i < 16; i++) {
        monster(17, "giant rat", 200);
        CHECK(beast.hpmax == 100 && beast.experience == 100 && !strstr(beast.name, "[Elite]"));
    }
    command(&hero, "bounty monsterflags mansion-rats NO_ELITE off");
    CHECK(strstr(output, "every 4 eligible"));
    elites = 0;
    for (i = 0; i < 16; i++) {
        monster(17, "giant rat", 200);
        if (strstr(beast.name, "[Elite]")) {
            elites++;
            CHECK(beast.hpmax == 125 && beast.experience == 150);
        } else CHECK(beast.hpmax == 100 && beast.experience == 100);
    }
    CHECK(elites == 4);
    command(&hero, "bounty monsterflags mansion-rats BOSS on");
    CHECK(strstr(output, "Updated BOSS") && strstr(output, "promotion: disabled"));
    for (i = 0; i < 16; i++) {
        monster(17, "giant rat", 200);
        CHECK(beast.hpmax == 100 && beast.experience == 100);
        monster(154, "the crypt keeper", 1392);
        CHECK(beast.hpmax == 100 && beast.experience == 100);
    }
    CHECK(hd_bank_read(&bank, 'M', "17") && hd_bit(&bank, HD_MONSTER_BOSS));
    CHECK(hd_bank_read(&bank, 'M', "40") && !hd_bit(&bank, HD_MONSTER_BOSS));
    hero.class = FIGHTER;
    guild_record(10);
    at(&hero, 2);
    command(&hero, "bounty dossier mansion-rats");
    CHECK(strstr(output, "Monster flags: ELITE_FREQUENT BOSS") && strstr(output, "promotion: disabled"));
    CHECK(!writes);
    hero.class = DM;
    command(&hero, "bounty monsterflags mansion-rats BOSS off");
    command(&hero, "bounty monsterflags mansion-rats ELITE_FREQUENT off");
    CHECK(strstr(output, "every 8 eligible"));
    CHECK(hd_flag_path(path, 'M', "17"));
    record = fopen(path, "wb");
    CHECK(record != NULL && fputs("broken", record) >= 0 && !fclose(record));
    command(&hero, "bounty monsterflags mansion-rats ELITE_FREQUENT on");
    CHECK(strstr(output, "No changes saved") && !hd_bank_read(&bank, 'M', "17"));
    for (i = 0; i < 16; i++) {
        monster(17, "giant rat", 200);
        CHECK(beast.hpmax == 100 && beast.experience == 100);
    }
    CHECK(unlink(path) == 0);
    puts("PASS: monster template flags, DM permissions, elite intervals, boss precedence and corrupt bank refusal");
}

int main(void)
{
    test_catalog_and_claims();
    test_rotation_and_persistence();
    test_target_and_contribution_guards();
    test_private_contributors();
    test_weekly_origin_and_room_notice();
    test_persisted_natural_origins();
    test_transaction_failures();
    test_history_rank_and_corruption();
    test_elites();
    test_validation_and_readonly();
    test_guild_membership_and_services();
    test_guild_dossier_access_and_facts();
    test_guild_template_failures();
    test_guild_read_boundaries();
    test_progress_alert_preferences();
    test_monster_template_policies();
    printf("Bounty runtime: %u checks passed.\n", checks);
    return 0;
}
