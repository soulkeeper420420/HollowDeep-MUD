/* Native module tests with independent world, session and template doubles. */
#include "mstruct.h"
#include "hollowdeep_elite.h"
#include "hollowdeep_staff.h"
#include <limits.h>
#include <stddef.h>
#include <stdint.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct { creature *ply; iobuf *io; extra *extr; } Ply[PMAX];
int Tablesize = PMAX;

static creature beast, hero, ally, visitor, templates[3];
static room location, remote;
static iobuf connections[3];
static extra transient[3];
static etag contribution[3];
static int roles[PMAX], fenced[PMAX];
static int template_failure, template_alias, template_mutation;
static unsigned checks, loads, allocations, frees;
static char output[65536];
static unsigned output_to[PMAX];

#define CHECK(condition) do { if (!(condition)) { \
    fprintf(stderr, "FAIL %s:%d: %s\nOutput:\n%s\n", __FILE__, __LINE__, #condition, output); \
    exit(1); } ++checks; } while (0)

void print(int fd, const char *format, ...)
{
    va_list args;
    size_t used = strlen(output);
    CHECK(fd >= 0 && fd < PMAX && used < sizeof output - 1024);
    ++output_to[fd];
    va_start(args, format);
    vsnprintf(output + used, sizeof output - used, format, args);
    va_end(args);
}

int hd_staff_role(creature *player) { return roles[player->fd]; }
int hd_home_pending_reload(const creature *player) { return fenced[player->fd]; }

int load_crt(int number, creature **out)
{
    ++loads;
    *out = NULL;
    if (template_failure || number < 800 || number > 802) return -1;
    if (template_alias) { *out = &beast; return 0; }
    *out = malloc(sizeof **out);
    CHECK(*out != NULL);
    ++allocations;
    **out = templates[number - 800];
    if (template_mutation == 1) (*out)->hpmax++;
    if (template_mutation == 2) (*out)->ndice++;
    if (template_mutation == 3) strcpy((*out)->key[0], "imposter");
    if (template_mutation == 4) (*out)->type = PLAYER;
    if (template_mutation == 5) memset((*out)->name, 'x', sizeof (*out)->name);
    if (template_mutation == 6) (*out)->armor++;
    return 0;
}

void free_crt(creature *monster)
{
    CHECK(monster && monster != &beast);
    hd_elite_forget(monster);
    ++frees;
    free(monster);
}

static void clear_output(void)
{
    memset(output, 0, sizeof output);
    memset(output_to, 0, sizeof output_to);
}

static void make_templates(void)
{
    static const char *names[] = {"Guttermaw Broodmother", "Ironbanner Captain", "Old Moatback"};
    static const char *keys[] = {"guttermaw", "ironbanner", "moatback"};
    static const char *seconds[] = {"broodmother", "captain", "crocodile"};
    static const int levels[] = {5, 8, 10}, hp[] = {90, 160, 210}, xp[] = {110, 250, 400};
    static const int armor[] = {60, 40, 20}, thaco[] = {15, 12, 10};
    static const int ndice[] = {2, 3, 3}, sdice[] = {4, 3, 4}, pdice[] = {1, 1, 2};
    unsigned i;
    memset(templates, 0, sizeof templates);
    for (i = 0; i < 3; ++i) {
        strcpy(templates[i].name, names[i]);
        strcpy(templates[i].key[0], keys[i]);
        strcpy(templates[i].key[1], seconds[i]);
        strcpy(templates[i].key[2], "elite");
        templates[i].fd = -1;
        templates[i].type = MONSTER;
        templates[i].level = levels[i];
        templates[i].hpcur = templates[i].hpmax = hp[i];
        templates[i].experience = xp[i];
        templates[i].armor = armor[i];
        templates[i].thaco = thaco[i];
        templates[i].ndice = ndice[i];
        templates[i].sdice = sdice[i];
        templates[i].pdice = pdice[i];
    }
}

static void player(creature *p, int fd, const char *name, room *where)
{
    memset(p, 0, sizeof *p);
    strcpy(p->name, name);
    p->fd = fd;
    p->type = PLAYER;
    p->class = FIGHTER;
    p->level = 10;
    p->hpcur = p->hpmax = 100;
    p->parent_rom = where;
    Ply[fd].ply = p;
    Ply[fd].io = &connections[fd];
    Ply[fd].extr = &transient[fd];
}

static void setup(unsigned kind)
{
    static const int rooms[] = {256, 3042, 2058};
    hd_elite_forget(&beast);
    memset(&location, 0, sizeof location);
    memset(&remote, 0, sizeof remote);
    memset(Ply, 0, sizeof Ply);
    memset(transient, 0, sizeof transient);
    memset(roles, 0, sizeof roles);
    memset(fenced, 0, sizeof fenced);
    memset(contribution, 0, sizeof contribution);
    make_templates();
    location.rom_num = rooms[kind];
    location.perm_mon[0].misc = 800 + kind;
    remote.rom_num = 99;
    beast = templates[kind];
    beast.parent_rom = &location;
    F_SET(&beast, MPERMT);
    player(&hero, 0, "Adventurer", &location);
    player(&ally, 1, "Companion", &location);
    player(&visitor, 2, "Visitor", &remote);
    strcpy(contribution[0].enemy, hero.name);
    contribution[0].damage = 20;
    beast.first_enm = &contribution[0];
    template_failure = template_alias = template_mutation = 0;
    clear_output();
}

static int frenzy_damage(void)
{
    beast.hpcur = 40;
    return hd_elite_outgoing(&beast, &hero, 12, 100);
}

static void discovery(void)
{
    cmd command;
    creature before;
    room before_room;
    unsigned before_loads, before_frees;
    setup(0);
    before = hero;
    before_room = location;
    before_loads = loads; before_frees = frees;
    memset(&command, 0, sizeof command);
    strcpy(command.fullstr, "elites"); command.num = 1;
    CHECK(hd_elites(&hero, &command) == 0);
    CHECK(strstr(output, "NAMED REGIONAL ELITES") != NULL);
    CHECK(strstr(output, "Guttermaw Broodmother / Brownhaven sewers") != NULL);
    CHECK(strstr(output, "Ironbanner Captain / Goblin Underground") != NULL);
    CHECK(strstr(output, "Old Moatback / Kista moat") != NULL);
    CHECK(strstr(output, "Cramped Sewer Alcove") != NULL);
    CHECK(strstr(output, "Goblin Meeting Room") != NULL);
    CHECK(strstr(output, "Moat Around the Kista Towers") != NULL);
    CHECK(strstr(output, "Magic passes the guard") != NULL);
    CHECK(strstr(output, "Rare gear: Moatscale Boots") != NULL);
    CHECK(output_to[0] > 0 && output_to[1] == 0 && output_to[2] == 0);
    CHECK(loads == before_loads && frees == before_frees);
    CHECK(!memcmp(&hero, &before, sizeof hero) && !memcmp(&location, &before_room, sizeof location));
    clear_output(); strcpy(command.fullstr, " elite ");
    roles[0] = HD_ROLE_ADMIN; fenced[0] = 1; hero.parent_rom = &remote;
    CHECK(hd_elites(&hero, &command) == 0);
    CHECK(strstr(output, "NAMED REGIONAL ELITES") != NULL);
    clear_output(); strcpy(command.fullstr, "elites spawn"); command.num = 2;
    CHECK(hd_elites(&hero, &command) == 0);
    CHECK(strstr(output, "Usage: elites") != NULL && !strstr(output, "NAMED REGIONAL ELITES"));
    clear_output(); memset(command.fullstr, 'x', sizeof command.fullstr);
    CHECK(hd_elites(&hero, &command) == 0 && !output[0]);
    CHECK(hd_elites(NULL, &command) == 0 && !output[0]);
    CHECK(hd_elites(&hero, NULL) == 0 && !output[0]);
    hero.fd = -1; CHECK(hd_elites(&hero, &command) == 0 && !output[0]);
    puts("PASS: read-only discovery, both aliases, regional hints and no live-state lookup");
}

static void natural_identity(void)
{
    int flags[] = {MCHARM, MTRADE, MDMFOL, MUNKIL};
    unsigned i;
    setup(0);
    CHECK(frenzy_damage() == 12);
    hd_elite_spawn(&beast, 17);
    CHECK(frenzy_damage() == 12);
    hd_elite_spawn(&beast, 800);
    CHECK(frenzy_damage() == 15);
    hd_elite_forget(&beast);
    CHECK(frenzy_damage() == 12);
    for (i = 0; i < sizeof flags / sizeof flags[0]; ++i) {
        setup(0); F_SET(&beast, flags[i]); hd_elite_spawn(&beast, 800);
        CHECK(frenzy_damage() == 12);
    }
    setup(0); F_CLR(&beast, MPERMT); hd_elite_spawn(&beast, 800); CHECK(frenzy_damage() == 12);
    setup(0); beast.following = &hero; hd_elite_spawn(&beast, 800); CHECK(frenzy_damage() == 12);
    setup(0); transient[0].alias_crt = &beast; hd_elite_spawn(&beast, 800); CHECK(frenzy_damage() == 12);
    setup(0); location.rom_num++; hd_elite_spawn(&beast, 800); CHECK(frenzy_damage() == 12);
    setup(0); location.perm_mon[0].misc = 0; hd_elite_spawn(&beast, 800); CHECK(frenzy_damage() == 12);
    setup(0); location.perm_mon[1].misc = 800; hd_elite_spawn(&beast, 800); CHECK(frenzy_damage() == 12);
    setup(0); beast.parent_rom = NULL; hd_elite_spawn(&beast, 800); CHECK(frenzy_damage() == 12);
    setup(0); beast.type = PLAYER; hd_elite_spawn(&beast, 800); CHECK(frenzy_damage() == 12);
    setup(0); beast.hpcur = 91; hd_elite_spawn(&beast, 800); CHECK(frenzy_damage() == 12);
    setup(0); beast.hpcur = 0; hd_elite_spawn(&beast, 800); CHECK(frenzy_damage() == 12);
    setup(0); beast.level++; hd_elite_spawn(&beast, 800); CHECK(frenzy_damage() == 12);
    setup(0); beast.experience++; hd_elite_spawn(&beast, 800); CHECK(frenzy_damage() == 12);
    setup(0); beast.class = MAGE; hd_elite_spawn(&beast, 800); CHECK(frenzy_damage() == 12);
    setup(0); beast.race++; hd_elite_spawn(&beast, 800); CHECK(frenzy_damage() == 12);
    setup(0); beast.hpmax++; hd_elite_spawn(&beast, 800); CHECK(frenzy_damage() == 12);
    setup(0); strcpy(beast.key[0], "fake"); hd_elite_spawn(&beast, 800); CHECK(frenzy_damage() == 12);
    setup(0); memset(beast.name, 'x', sizeof beast.name); hd_elite_spawn(&beast, 800); CHECK(frenzy_damage() == 12);
    for (i = 1; i <= 6; ++i) {
        setup(0); template_mutation = i; hd_elite_spawn(&beast, 800); CHECK(frenzy_damage() == 12);
    }
    setup(0); template_failure = 1; hd_elite_spawn(&beast, 800); CHECK(frenzy_damage() == 12);
    setup(0); template_alias = 1; hd_elite_spawn(&beast, 800); CHECK(frenzy_damage() == 12);
    hd_elite_spawn(NULL, 800); hd_elite_forget(NULL); hd_elite_depart(NULL);
    puts("PASS: exact permanent origin, location, population, template and control exclusions");
}

static void phases_and_defense(void)
{
    setup(0); hd_elite_spawn(&beast, 800);
    CHECK(hd_elite_before_attack(&beast, &hero, 100) == 0);
    CHECK(!strstr(output, "frenzy"));
    CHECK(hd_elite_outgoing(&beast, &hero, 12, 100) == 12);
    beast.hpcur = 45;
    CHECK(hd_elite_before_attack(&beast, &hero, 103) == 0);
    CHECK(strstr(output, "frenzy") != NULL);
    CHECK(output_to[0] == 1 && output_to[1] == 1 && output_to[2] == 0);
    clear_output();
    CHECK(hd_elite_before_attack(&beast, &hero, 106) == 0);
    CHECK(!output[0]);
    CHECK(hd_elite_outgoing(&beast, &hero, 1, 106) == 2);
    CHECK(hd_elite_outgoing(&beast, &hero, 12, 106) == 15);
    CHECK(hd_elite_outgoing(&beast, &hero, 100, 106) == 103);
    CHECK(hd_elite_outgoing(&beast, &hero, INT_MAX, 106) == INT_MAX);
    CHECK(hd_elite_outgoing(&beast, &hero, 0, 106) == 0);
    CHECK(hd_elite_outgoing(&beast, &hero, -1, 106) == -1);
    CHECK(hd_elite_outgoing(&beast, &visitor, 12, 106) == 12);
    roles[0] = HD_ROLE_ADMIN; CHECK(hd_elite_outgoing(&beast, &hero, 12, 106) == 12);
    roles[0] = HD_ROLE_PLAYER;
    fenced[0] = 1; CHECK(hd_elite_outgoing(&beast, &hero, 12, 106) == 12);
    fenced[0] = 0;
    beast.hpcur = 46; hd_elite_before_attack(&beast, &hero, 109);
    beast.hpcur = 45; hd_elite_before_attack(&beast, &hero, 112);
    CHECK(strstr(output, "frenzy") != NULL);

    setup(1); hd_elite_spawn(&beast, 801);
    CHECK(hd_elite_physical(&beast, &hero, 20) == 15);
    CHECK(hd_elite_physical(&beast, &hero, 100) == 95);
    CHECK(hd_elite_physical(&beast, &hero, 4) == 3);
    CHECK(hd_elite_physical(&beast, &hero, 3) == 3);
    CHECK(hd_elite_physical(&beast, &hero, 1) == 1);
    CHECK(hd_elite_physical(&beast, &hero, 0) == 0);
    CHECK(hd_elite_physical(&beast, &visitor, 20) == 20);
    CHECK(hd_elite_outgoing(&beast, &hero, 20, 100) == 20);
    beast.hpcur = 80; CHECK(hd_elite_physical(&beast, &hero, 20) == 20);
    clear_output();
    CHECK(hd_elite_before_attack(&beast, &hero, 103) == 0);
    CHECK(strstr(output, "guard open") != NULL);
    CHECK(output_to[0] == 1 && output_to[1] == 1 && output_to[2] == 0);
    clear_output();
    CHECK(hd_elite_before_attack(&beast, &hero, 106) == 0);
    CHECK(!output[0]);
    beast.hpcur = 81; CHECK(hd_elite_physical(&beast, &hero, 20) == 15);
    puts("PASS: threshold phases, bounded damage, player eligibility and physical-only defense");
}

static void windup(long start)
{
    CHECK(hd_elite_before_attack(&beast, &hero, start) == 0);
    CHECK(hd_elite_before_attack(&beast, &hero, start + 3) == 0);
    CHECK(hd_elite_before_attack(&beast, &hero, start + 6) == 1);
    CHECK(strstr(output, "gathers himself") != NULL);
}

static void lunges(void)
{
    setup(2); hd_elite_spawn(&beast, 802); windup(100);
    CHECK(hd_elite_before_attack(&beast, &hero, 108) == 1);
    CHECK(hd_elite_before_attack(&beast, &hero, 109) == 0);
    CHECK(hd_elite_outgoing(&beast, &hero, 12, 109) == 17);
    CHECK(hd_elite_outgoing(&beast, &hero, 12, 109) == 12);
    windup(112);
    CHECK(hd_elite_before_attack(&beast, &hero, 121) == 0);
    /* A miss spends the prepared lunge at the next native combat turn. */
    CHECK(hd_elite_before_attack(&beast, &hero, 124) == 0);
    CHECK(hd_elite_outgoing(&beast, &hero, 12, 124) == 12);

    setup(2); hd_elite_spawn(&beast, 802); windup(200);
    CHECK(hd_elite_before_attack(&beast, &ally, 209) == 0);
    CHECK(hd_elite_outgoing(&beast, &ally, 12, 209) == 12);

    setup(2); hd_elite_spawn(&beast, 802); windup(300);
    hd_elite_depart(&hero); hero.parent_rom = &remote; hero.parent_rom = &location;
    CHECK(hd_elite_before_attack(&beast, &hero, 309) == 0);
    CHECK(hd_elite_outgoing(&beast, &hero, 12, 309) == 12);

    setup(2); hd_elite_spawn(&beast, 802); windup(400);
    CHECK(hd_elite_before_attack(&beast, &hero, 390) == 0);
    CHECK(hd_elite_outgoing(&beast, &hero, 12, 409) == 12);

    setup(2); hd_elite_spawn(&beast, 802); windup(500);
    CHECK(hd_elite_before_attack(&beast, &hero, 0) == 0);
    CHECK(hd_elite_before_attack(&beast, &hero, 2147483647L) == 0);
    CHECK(hd_elite_outgoing(&beast, &hero, 12, 509) == 12);

    setup(2); hd_elite_spawn(&beast, 802); windup(600);
    hero.parent_rom = &remote;
    CHECK(hd_elite_before_attack(&beast, &hero, 609) == 0);
    hero.parent_rom = &location;
    CHECK(hd_elite_before_attack(&beast, &hero, 612) == 0);
    CHECK(hd_elite_outgoing(&beast, &hero, 12, 612) == 12);

    setup(2); hd_elite_spawn(&beast, 802); windup(700);
    Ply[0].io = &connections[1];
    CHECK(hd_elite_before_attack(&beast, &hero, 709) == 0);
    CHECK(hd_elite_outgoing(&beast, &hero, 12, 709) == 12);
    puts("PASS: telegraph, spent misses, retarget, flee, connection change and clock boundaries");
}

static void restoration(void)
{
    ctag first, second;
    creature ordinary;
    memset(&first, 0, sizeof first); memset(&second, 0, sizeof second);
    setup(0); beast.hpcur = 32;
    first.crt = &beast; location.first_mon = &first;
    hd_elite_restore_room(&location);
    CHECK(beast.hpcur == 32 && frenzy_damage() == 15);
    ordinary = templates[1]; ordinary.parent_rom = &location;
    F_SET(&ordinary, MPERMT); second.crt = &ordinary; first.next_tag = &second;
    hd_elite_restore_room(&location);
    CHECK(frenzy_damage() == 15);
    CHECK(hd_elite_physical(&ordinary, &hero, 20) == 20);
    ordinary = beast;
    hd_elite_restore_room(&location);
    CHECK(frenzy_damage() == 12);
    CHECK(hd_elite_outgoing(&ordinary, &hero, 12, 100) == 12);
    ordinary = templates[1]; ordinary.parent_rom = &location;
    F_SET(&ordinary, MPERMT);
    hd_elite_restore_room(&location);
    CHECK(frenzy_damage() == 15);
    second.next_tag = &first;
    hd_elite_restore_room(&location);
    CHECK(frenzy_damage() == 12);
    second.next_tag = NULL; second.crt = NULL;
    hd_elite_restore_room(&location);
    CHECK(frenzy_damage() == 12);
    first.next_tag = NULL;
    beast.parent_rom = &remote;
    hd_elite_restore_room(&location);
    CHECK(frenzy_damage() == 12);

    setup(2); first.crt = &beast; first.next_tag = NULL; location.first_mon = &first;
    hd_elite_spawn(&beast, 802); windup(100);
    beast.hpcur = 101;
    hd_elite_restore_room(&location);
    CHECK(beast.hpcur == 101);
    CHECK(hd_elite_before_attack(&beast, &hero, 109) == 0);
    CHECK(hd_elite_outgoing(&beast, &hero, 12, 109) == 12);
    template_mutation = 1;
    hd_elite_restore_room(&location);
    CHECK(hd_elite_before_attack(&beast, &hero, 112) == 0);
    CHECK(hd_elite_before_attack(&beast, &hero, 115) == 0);
    CHECK(hd_elite_before_attack(&beast, &hero, 118) == 0);
    hd_elite_restore_room(NULL);
    puts("PASS: saved permanent restoration, damaged populations and transient reset");
}

static void drops(void)
{
    object item, untouched;
    int roll, hits;
    unsigned kind;
    setup(0); hd_elite_prepare_death(&beast);
    CHECK(beast.hpcur == beast.hpmax);
    hd_elite_spawn(&beast, 800); hd_elite_prepare_death(&beast);
    CHECK(beast.hpcur == 0 && hd_elite_drop_ready(&beast, &hero) == 1);
    setup(0); hd_elite_spawn(&beast, 800); F_SET(&beast, MCHARM);
    hd_elite_prepare_death(&beast); CHECK(beast.hpcur == beast.hpmax);
    hd_elite_prepare_death(NULL);
    for (kind = 0; kind < 3; ++kind) {
        hits = 0;
        for (roll = 1; roll <= 100; ++roll) {
            setup(kind); hd_elite_spawn(&beast, 800 + kind); beast.hpcur = 0;
            memset(&item, 0xa5, sizeof item); untouched = item;
            CHECK(hd_elite_drop_ready(&beast, &hero) == 1);
            if (hd_elite_drop(&beast, &hero, roll, &item)) {
                ++hits;
                CHECK(roll <= 10 && hd_elite_item_kind(&item) == (int)kind);
                F_SET(&item, OWEARS);
                CHECK(hd_elite_item_kind(&item) == (int)kind);
                F_CLR(&item, OWEARS);
                CHECK(item.shotscur == 100 && item.shotsmax == 100);
                CHECK(!item.parent_obj && !item.parent_rom && !item.parent_crt && !item.first_obj);
            } else CHECK(!memcmp(&item, &untouched, sizeof item));
            CHECK(hd_elite_drop(&beast, &hero, 1, &item) == 0);
            CHECK(hd_elite_drop(&beast, &ally, 1, &item) == 0);
            CHECK(hd_elite_drop_ready(&beast, &hero) == 0);
        }
        CHECK(hits == HD_ELITE_DROP_PERCENT);
    }
    setup(0); hd_elite_spawn(&beast, 800);
    memset(&item, 0, sizeof item); untouched = item;
    CHECK(hd_elite_drop_ready(&beast, &hero) == 0);
    CHECK(hd_elite_drop(&beast, &hero, 1, &item) == 0);
    beast.hpcur = 0;
    CHECK(hd_elite_drop_ready(&beast, &hero) == 1);
    CHECK(hd_elite_drop_ready(&beast, &ally) == 0);
    CHECK(hd_elite_drop(&beast, &hero, 0, &item) == 0);
    CHECK(hd_elite_drop(&beast, &hero, 101, &item) == 0);
    CHECK(hd_elite_drop(&beast, &hero, 1, NULL) == 0);
    CHECK(hd_elite_drop(&beast, &ally, 1, &item) == 0);
    CHECK(hd_elite_drop(&beast, &visitor, 1, &item) == 0);
    roles[0] = HD_ROLE_ADMIN; CHECK(hd_elite_drop(&beast, &hero, 1, &item) == 0);
    roles[0] = HD_ROLE_PLAYER;
    hero.hpcur = 0; CHECK(hd_elite_drop(&beast, &hero, 1, &item) == 0); hero.hpcur = 100;
    contribution[0].damage = 0; CHECK(hd_elite_drop(&beast, &hero, 1, &item) == 0);
    contribution[0].damage = 20; contribution[0].next_tag = &contribution[0];
    CHECK(hd_elite_drop(&beast, &hero, 1, &item) == 0);
    contribution[0].next_tag = NULL;
    CHECK(!memcmp(&item, &untouched, sizeof item));
    CHECK(hd_elite_drop(&beast, &hero, 1, &item) == 1);
    CHECK(hd_elite_item_kind(&item) == 0);
    item.shotscur = 0; CHECK(hd_elite_item_kind(&item) == 0);
    item.adjustment = 1; CHECK(hd_elite_item_kind(&item) == -1);
    item.adjustment = 0; item.magicpower = 1; CHECK(hd_elite_item_kind(&item) == -1);
    CHECK(hd_elite_item_kind(NULL) == -1);

    setup(1); hd_elite_spawn(&beast, 801); beast.hpcur = 0;
    strcpy(contribution[1].enemy, ally.name); contribution[1].damage = 2;
    contribution[0].next_tag = &contribution[1];
    roles[0] = HD_ROLE_ADMIN;
    CHECK(hd_elite_drop(&beast, &hero, 1, &item) == 0);
    CHECK(hd_elite_drop(&beast, &ally, 1, &item) == 1);
    CHECK(hd_elite_item_kind(&item) == 1);
    puts("PASS: native shared drops, exact chance, eligible contributor and one decision per death");
}

static void bounded_registry(void)
{
    creature *many;
    unsigned i;
    setup(0);
    many = calloc(CMAX * 2 + 1, sizeof *many);
    CHECK(many != NULL);
    for (i = 0; i < CMAX * 2 + 1; ++i) {
        many[i] = beast; many[i].hpcur = 40;
        hd_elite_spawn(&many[i], 800);
    }
    CHECK(hd_elite_outgoing(&many[0], &hero, 12, 100) == 15);
    CHECK(hd_elite_outgoing(&many[CMAX * 2 - 1], &hero, 12, 100) == 15);
    CHECK(hd_elite_outgoing(&many[CMAX * 2], &hero, 12, 100) == 12);
    hd_elite_forget(&many[0]);
    hd_elite_spawn(&many[CMAX * 2], 800);
    CHECK(hd_elite_outgoing(&many[CMAX * 2], &hero, 12, 100) == 15);
    for (i = 0; i < CMAX * 2 + 1; ++i) hd_elite_forget(&many[i]);
    free(many);
    puts("PASS: bounded registry refuses eviction and safely reuses forgotten storage");
}

int main(void)
{
#if UINTPTR_MAX == UINT32_MAX
    CHECK(sizeof(creature) == 1184 && sizeof(room) == 480 && sizeof(object) == 352);
    CHECK(offsetof(creature, key) == 255 && offsetof(creature, fd) == 316);
    CHECK(offsetof(creature, hpmax) == 332 && offsetof(creature, experience) == 344);
    CHECK(offsetof(creature, ndice) == 352 && offsetof(creature, flags) == 412);
    CHECK(offsetof(room, random) == 192 && offsetof(room, perm_mon) == 216);
    CHECK(sizeof(lasttime) == 12 && offsetof(lasttime, misc) == 8);
#endif
    discovery(); natural_identity(); phases_and_defense(); lunges(); restoration(); drops(); bounded_registry();
    hd_elite_forget(&beast);
    CHECK(frees == allocations && allocations <= loads);
    printf("PASS: %u regional elite assertions\n", checks);
    return 0;
}
