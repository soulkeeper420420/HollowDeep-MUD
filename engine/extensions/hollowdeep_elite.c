/* Three deliberately bounded regional encounters. Natural identity and
 * transient combat state stay outside the legacy serialized structures. */
#include "mstruct.h"
#include "hollowdeep_elite.h"
#include "hollowdeep_staff.h"
#include "hollowdeep_home.h"
#include <limits.h>
#include <stdio.h>
#include <string.h>

extern int Tablesize;
extern struct { creature *ply; iobuf *io; extra *extr; } Ply[PMAX];
extern int load_crt(int, creature **);
extern void free_crt(creature *);
extern void print(int, const char *, ...);

#define ELITE_ORIGINS (CMAX * 2)
#define ELITE_TIME_MAX 2147483647L

enum elite_kind { BROODMOTHER, CAPTAIN, MOATBACK };
enum elite_phase { ELITE_NORMAL, ELITE_WINDUP, ELITE_LUNGE };

static const struct elite_profile {
    int template_id, room, level, hp, xp, armor, thaco;
    int ndice, sdice, pdice;
    const char *name, *key, *second;
} profiles[HD_ELITE_COUNT] = {
    {800, 256, 5, 90, 110, 60, 15, 2, 4, 1,
     "Guttermaw Broodmother", "guttermaw", "broodmother"},
    {801, 3042, 8, 160, 250, 40, 12, 3, 3, 1,
     "Ironbanner Captain", "ironbanner", "captain"},
    {802, 2058, 10, 210, 400, 20, 10, 3, 4, 2,
     "Old Moatback", "moatback", "crocodile"}
};

static const struct elite_item {
    const char *name, *key, *second, *mark, *description;
    int type, slot, armor, weight, value, ndice, sdice, pdice;
} items[HD_ELITE_COUNT] = {
    {"Gutterfang Knife", "gutterfang", "knife", "hd-elite-fang-v1",
     "A keen fang bound into a short leather-wrapped hilt.",
     THRUST, WIELD, 0, 2, 75, 1, 4, 1},
    {"Ironbanner Buckler", "ironbanner", "buckler", "hd-elite-guard-v1",
     "A compact iron shield marked with a battered goblin banner.",
     ARMOR, SHIELD, 2, 3, 90, 0, 0, 0},
    {"Moatscale Boots", "moatscale", "boots", "hd-elite-scale-v1",
     "Supple boots reinforced with overlapping dark crocodile scales.",
     ARMOR, FEET, 1, 2, 100, 0, 0, 0}
};

int hd_elites(creature *player, cmd *command)
{
    static const struct field_note {
        const char *region, *place, *hint;
    } notes[HD_ELITE_COUNT] = {
        {"Brownhaven sewers", "Cramped Sewer Alcove",
         "A wounded broodmother fights with desperate, sharper bites."},
        {"Goblin Underground", "Goblin Meeting Room",
         "His shield turns aside physical blows until his strength falters. Magic passes the guard."},
        {"Kista moat", "Moat Around the Kista Towers",
         "When the old crocodile gathers himself, move before the crushing lunge."}
    };
    const unsigned char *p;
    unsigned kind, letters = 0;
    int fd = player ? player->fd : -1;
    if (!player || player->type != PLAYER || fd < 0 || fd >= PMAX || fd >= Tablesize ||
        Ply[fd].ply != player || !Ply[fd].io || !command ||
        strnlen(command->fullstr, sizeof command->fullstr) == sizeof command->fullstr)
        return 0;
    p = (const unsigned char *)command->fullstr;
    while (*p == ' ') ++p;
    while (*p && *p != ' ') {
        if (*p < 33 || *p > 126 || ++letters > 31) goto usage;
        ++p;
    }
    while (*p == ' ') ++p;
    if (!letters || *p) goto usage;
    print(fd, "NAMED REGIONAL ELITES\nField notes for optional fights in fixed lairs.\n");
    for (kind = 0; kind < HD_ELITE_COUNT; ++kind) {
        print(fd, "\n%s / %s\n", profiles[kind].name, notes[kind].region);
        print(fd, "  Lair: %s\n  Field note: %s\n  Rare gear: %s\n",
              notes[kind].place, notes[kind].hint, items[kind].name);
    }
    print(fd, "\nRegional gear may fall with a natural kill and follows shared loot rules.\n");
    print(fd, "Use help elites for combat and drop rules.\n");
    return 0;
usage:
    print(fd, "Usage: elites (alias: elite)\n");
    return 0;
}

static struct elite_origin {
    creature *monster;
    unsigned kind;
    creature *target;
    iobuf *connection;
    char target_name[80];
    int target_fd;
    unsigned turns, phase;
    long ready, armed;
    unsigned char announced, loot_decided;
} origins[ELITE_ORIGINS];

static int possessed(const creature *monster)
{
    int fd;
    for (fd = 0; fd < Tablesize && fd < PMAX; ++fd)
        if (Ply[fd].extr && Ply[fd].extr->alias_crt == monster) return 1;
    return 0;
}

static int player_session(const creature *player)
{
    int fd = player ? player->fd : -1;
    return player && player->type == PLAYER && player->hpcur > 0 &&
        player->class >= ASSASSIN && player->class < CARETAKER &&
        fd >= 0 && fd < PMAX && fd < Tablesize && Ply[fd].ply == player &&
        Ply[fd].io && Ply[fd].extr && !Ply[fd].extr->alias_crt &&
        strnlen(player->name, sizeof player->name) < sizeof player->name &&
        strlen(player->name) >= 3 && !hd_home_pending_reload(player) &&
        hd_staff_role((creature *)player) == HD_ROLE_PLAYER;
}

static int identity(const creature *monster, unsigned kind, int alive)
{
    const struct elite_profile *p;
    int slot, population = 0;
    if (kind >= HD_ELITE_COUNT || !monster || monster->type != MONSTER ||
        !monster->parent_rom || !F_ISSET(monster, MPERMT) ||
        F_ISSET(monster, MCHARM) || F_ISSET(monster, MTRADE) ||
        F_ISSET(monster, MDMFOL) || F_ISSET(monster, MUNKIL) ||
        monster->following || possessed(monster)) return 0;
    p = &profiles[kind];
    if (monster->parent_rom->rom_num != p->room ||
        strncmp(monster->name, p->name, sizeof monster->name) ||
        monster->hpmax != p->hp || monster->experience != p->xp ||
        monster->level != p->level || monster->class != 0 || monster->race != 0 ||
        monster->hpcur > monster->hpmax || (alive ? monster->hpcur <= 0 : monster->hpcur > 0))
        return 0;
    for (slot = 0; slot < 10; ++slot)
        if (monster->parent_rom->perm_mon[slot].misc == p->template_id) ++population;
    return population == 1;
}

static int template_matches(const creature *monster, const creature *base,
                             unsigned kind)
{
    const struct elite_profile *p = &profiles[kind];
    return base && base != monster && base->type == MONSTER &&
        !strncmp(base->name, p->name, sizeof base->name) &&
        !strncmp(base->key[0], p->key, sizeof base->key[0]) &&
        !strncmp(base->key[1], p->second, sizeof base->key[1]) &&
        !strncmp(base->key[2], "elite", sizeof base->key[2]) &&
        !memcmp(monster->key, base->key, sizeof base->key) &&
        base->level == p->level && base->class == 0 && base->race == 0 &&
        base->hpmax == p->hp && base->experience == p->xp &&
        base->armor == p->armor && base->thaco == p->thaco &&
        base->ndice == p->ndice && base->sdice == p->sdice && base->pdice == p->pdice &&
        monster->armor == base->armor && monster->thaco == base->thaco &&
        monster->ndice == base->ndice && monster->sdice == base->sdice &&
        monster->pdice == base->pdice;
}

static struct elite_origin *find_origin(creature *monster, int alive)
{
    unsigned i;
    for (i = 0; i < ELITE_ORIGINS; ++i)
        if (origins[i].monster == monster && identity(monster, origins[i].kind, alive))
            return &origins[i];
    return NULL;
}

void hd_elite_prepare_death(creature *monster)
{
    if (monster && monster->hpcur > 0 && find_origin(monster, 1)) monster->hpcur = 0;
}

static void cancel_target(struct elite_origin *origin)
{
    origin->target = NULL;
    origin->connection = NULL;
    origin->target_name[0] = 0;
    origin->target_fd = -1;
    origin->turns = origin->phase = ELITE_NORMAL;
    origin->ready = origin->armed = 0;
}

void hd_elite_forget(creature *monster)
{
    unsigned i;
    if (!monster) return;
    for (i = 0; i < ELITE_ORIGINS; ++i)
        if (origins[i].monster == monster) memset(&origins[i], 0, sizeof origins[i]);
}

void hd_elite_depart(creature *player)
{
    unsigned i;
    if (!player) return;
    for (i = 0; i < ELITE_ORIGINS; ++i)
        if (origins[i].monster && origins[i].target == player) cancel_target(&origins[i]);
}

void hd_elite_spawn(creature *monster, int template_id)
{
    unsigned kind, slot;
    creature *base = NULL;
    int matches;
    if (!monster) return;
    hd_elite_forget(monster);
    for (kind = 0; kind < HD_ELITE_COUNT; ++kind)
        if (profiles[kind].template_id == template_id) break;
    if (kind == HD_ELITE_COUNT || !identity(monster, kind, 1)) return;
    if (load_crt(template_id, &base) < 0 || !base) {
        if (base && base != monster) free_crt(base);
        return;
    }
    if (base == monster) return;
    matches = template_matches(monster, base, kind);
    free_crt(base);
    if (!matches) return;
    for (slot = 0; slot < ELITE_ORIGINS; ++slot) if (!origins[slot].monster) {
        origins[slot].monster = monster;
        origins[slot].kind = kind;
        cancel_target(&origins[slot]);
        return;
    }
    /* Never evict a still-live origin to make room. */
}

void hd_elite_restore_room(room *location)
{
    ctag *tag;
    unsigned count = 0, kind, slot;
    unsigned population[HD_ELITE_COUNT] = {0};
    if (!location) return;
    /* A malformed restored population must not retain earlier certification. */
    for (slot = 0; slot < ELITE_ORIGINS; ++slot)
        if (origins[slot].monster && origins[slot].monster->parent_rom == location)
            memset(&origins[slot], 0, sizeof origins[slot]);
    for (tag = location->first_mon; tag; tag = tag->next_tag) {
        if (++count > CMAX || !tag->crt) return;
        for (kind = 0; kind < HD_ELITE_COUNT; ++kind)
            if (location->rom_num == profiles[kind].room &&
                !strncmp(tag->crt->name, profiles[kind].name, sizeof tag->crt->name) &&
                ++population[kind] > 1) return;
    }
    for (tag = location->first_mon; tag; tag = tag->next_tag) {
        hd_elite_forget(tag->crt);
        if (tag->crt->parent_rom != location) continue;
        for (kind = 0; kind < HD_ELITE_COUNT; ++kind)
            if (location->rom_num == profiles[kind].room)
                hd_elite_spawn(tag->crt, profiles[kind].template_id);
    }
}

static void notice_room(const creature *monster, const char *text)
{
    int fd;
    for (fd = 0; fd < Tablesize && fd < PMAX; ++fd)
        if (Ply[fd].ply && Ply[fd].io && Ply[fd].ply->type == PLAYER &&
            Ply[fd].ply->parent_rom == monster->parent_rom)
            print(fd, "%s\n", text);
}

static int same_target(const struct elite_origin *origin, const creature *target)
{
    return origin->target == target && origin->target_fd == target->fd &&
        origin->connection == Ply[target->fd].io &&
        !strncmp(origin->target_name, target->name, sizeof origin->target_name);
}

int hd_elite_before_attack(creature *monster, creature *target, long now)
{
    struct elite_origin *origin = find_origin(monster, 1);
    int low;
    if (!origin) return 0;
    if (now <= 0 || now > ELITE_TIME_MAX - HD_ELITE_WINDUP_SECONDS ||
        !player_session(target) || target->parent_rom != monster->parent_rom) {
        cancel_target(origin);
        return 0;
    }
    if (!same_target(origin, target)) {
        cancel_target(origin);
        origin->target = target;
        origin->connection = Ply[target->fd].io;
        origin->target_fd = target->fd;
        snprintf(origin->target_name, sizeof origin->target_name, "%s", target->name);
    }
    if (origin->kind == BROODMOTHER || origin->kind == CAPTAIN) {
        low = monster->hpcur * 2 <= monster->hpmax;
        if (low && !origin->announced) {
            if (origin->kind == BROODMOTHER)
                notice_room(monster, "Guttermaw Broodmother bares her fangs in a desperate frenzy.");
            else
                notice_room(monster, "Ironbanner Captain's shield arm falters, leaving his guard open.");
        }
        origin->announced = (unsigned char)low;
        return 0;
    }
    if (origin->kind != MOATBACK) return 0;
    if (origin->phase == ELITE_WINDUP) {
        if (now < origin->ready - HD_ELITE_WINDUP_SECONDS) {
            cancel_target(origin);
            return 0;
        }
        if (now < origin->ready) return 1;
        origin->phase = ELITE_LUNGE;
        origin->armed = now;
        return 0;
    }
    /* A missed lunge is spent, not saved for a later successful hit. */
    if (origin->phase == ELITE_LUNGE) {
        origin->phase = ELITE_NORMAL;
        origin->turns = 0;
        origin->armed = 0;
    }
    if (++origin->turns < 3) return 0;
    origin->phase = ELITE_WINDUP;
    origin->ready = now + HD_ELITE_WINDUP_SECONDS;
    origin->turns = 0;
    notice_room(monster, "Old Moatback lowers his head and gathers himself for a crushing lunge.");
    return 1;
}

int hd_elite_outgoing(creature *monster, creature *target, int damage, long now)
{
    struct elite_origin *origin = find_origin(monster, 1);
    int bonus = 0;
    if (!origin || damage <= 0 || !player_session(target) ||
        target->parent_rom != monster->parent_rom) return damage;
    if (origin->kind == BROODMOTHER && monster->hpcur * 2 <= monster->hpmax) {
        bonus = damage / 4;
        if (bonus < 1) bonus = 1;
        if (bonus > 3) bonus = 3;
    } else if (origin->kind == MOATBACK && origin->phase == ELITE_LUNGE &&
               same_target(origin, target) && now == origin->armed) {
        origin->phase = ELITE_NORMAL;
        origin->armed = origin->ready = 0;
        bonus = damage / 2;
        if (bonus < 1) bonus = 1;
        if (bonus > 5) bonus = 5;
        print(target->fd, "Old Moatback's crushing lunge lands.\n");
    }
    return damage > INT_MAX - bonus ? INT_MAX : damage + bonus;
}

int hd_elite_physical(creature *monster, creature *attacker, int damage)
{
    struct elite_origin *origin = find_origin(monster, 1);
    int absorbed;
    if (!origin || origin->kind != CAPTAIN || damage <= 1 ||
        !player_session(attacker) || attacker->parent_rom != monster->parent_rom ||
        monster->hpcur * 2 <= monster->hpmax) return damage;
    absorbed = damage / 4;
    if (absorbed < 1) return damage;
    if (absorbed > 5) absorbed = 5;
    print(attacker->fd, "Ironbanner Captain braces his shield, stopping %d damage.\n", absorbed);
    return damage - absorbed;
}

static int contributed(const creature *monster, const creature *player)
{
    etag *enemy;
    unsigned count = 0;
    int found = 0;
    for (enemy = monster->first_enm; enemy; enemy = enemy->next_tag) {
        if (++count > CMAX + PMAX ||
            strnlen(enemy->enemy, sizeof enemy->enemy) == sizeof enemy->enemy) return 0;
        if (!strcmp(enemy->enemy, player->name) && enemy->damage > 0 &&
            (long long)monster->experience * enemy->damage / monster->hpmax > 0) found = 1;
    }
    return found;
}

static struct elite_origin *drop_origin(creature *monster, creature *contributor)
{
    struct elite_origin *origin = find_origin(monster, 0);
    if (!origin || origin->loot_decided || !player_session(contributor) ||
        contributor->parent_rom != monster->parent_rom || !contributed(monster, contributor))
        return NULL;
    return origin;
}

int hd_elite_drop_ready(creature *monster, creature *contributor)
{
    return drop_origin(monster, contributor) != NULL;
}

static void make_item(unsigned kind, object *out)
{
    const struct elite_item *item = &items[kind];
    memset(out, 0, sizeof *out);
    snprintf(out->name, sizeof out->name, "%s", item->name);
    snprintf(out->description, sizeof out->description, "%s", item->description);
    snprintf(out->key[0], sizeof out->key[0], "%s", item->key);
    snprintf(out->key[1], sizeof out->key[1], "%s", item->second);
    snprintf(out->key[2], sizeof out->key[2], "%s", item->mark);
    out->type = item->type;
    out->wearflag = item->slot;
    out->armor = item->armor;
    out->weight = item->weight;
    out->value = item->value;
    out->ndice = item->ndice;
    out->sdice = item->sdice;
    out->pdice = item->pdice;
    out->shotscur = out->shotsmax = 100;
    F_SET(out, ONOPRE);
}

int hd_elite_drop(creature *monster, creature *contributor, int roll, object *out)
{
    struct elite_origin *origin;
    if (!out || roll < 1 || roll > 100 || !(origin = drop_origin(monster, contributor))) return 0;
    origin->loot_decided = 1;
    if (roll > HD_ELITE_DROP_PERCENT) return 0;
    make_item(origin->kind, out);
    return 1;
}

int hd_elite_item_kind(const object *item)
{
    object expected;
    unsigned kind;
    if (!item) return -1;
    for (kind = 0; kind < HD_ELITE_COUNT; ++kind) {
        make_item(kind, &expected);
        /* Native equip/login can mark ordinary armor as worn. That transient
         * equipment flag does not change the regional item's definition. */
        if (F_ISSET(item, OWEARS)) F_SET(&expected, OWEARS);
        if (!strncmp(item->name, expected.name, sizeof item->name) &&
            !memcmp(item->key, expected.key, sizeof item->key) &&
            item->type == expected.type && item->wearflag == expected.wearflag &&
            item->armor == expected.armor && item->weight == expected.weight &&
            item->value == expected.value && item->adjustment == 0 &&
            item->ndice == expected.ndice && item->sdice == expected.sdice &&
            item->pdice == expected.pdice && item->shotsmax == expected.shotsmax &&
            item->shotscur >= 0 && item->shotscur <= item->shotsmax &&
            !item->magicpower && !item->magicrealm && !item->special && !item->questnum &&
            !memcmp(item->flags, expected.flags, sizeof item->flags)) return (int)kind;
    }
    return -1;
}
