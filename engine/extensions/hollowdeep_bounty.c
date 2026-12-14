/* Regional contracts use the same atomic snapshot as their gold/XP reward. */
#include "mstruct.h"
#include "hollowdeep_bounty.h"
#include "hollowdeep_home.h"
#include "hollowdeep_staff.h"
#include "hd_flags.h"
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

extern void print(int, const char *, ...);
extern int load_crt(int, creature **);
extern void free_crt(creature *);
extern int Tablesize;
extern struct { creature *ply; iobuf *io; extra *extr; } Ply[PMAX];

#define BOUNTY_TIME_MAX 2147483647UL
#define BOUNTY_ORIGINS (CMAX * 2)

struct bounty_contract {
    const char *id, *title, *target, *region, *tier;
    int board, room_first, room_last, monster, required, level;
    long gold, xp;
    unsigned reputation;
};

static const struct bounty_contract contracts[HD_BOUNTY_CONTRACTS] = {
    {"mansion-rats", "Rats in the Ruins", "giant rat", "Avatar mansion ruins",
     "Common", 0, 200, 239, 17, 6, 2, 30, 25, 1},
    {"sewer-sweep", "Sweep the Sewers", "sewer rat", "Brownhaven sewers",
     "Common", 0, 240, 267, 40, 6, 3, 50, 60, 1},
    {"goblin-patrol", "Break the Goblin Patrol", "goblin", "Goblin Underground",
     "Common", 1, 3010, 3065, 322, 6, 3, 50, 60, 1},
    {"goblin-guards", "Thin the Goblin Guard", "goblin guard", "Goblin Underground",
     "Uncommon", 1, 3024, 3065, 502, 4, 5, 75, 100, 2},
    {"moat-alligators", "Keep the Moat Clear", "alligator", "Kista moat",
     "Uncommon", 2, 2053, 2059, 218, 4, 5, 100, 150, 2},
    {"moat-crocodiles", "Crocodile Watch", "crocodile", "Kista moat",
     "Uncommon", 2, 2053, 2059, 219, 4, 6, 150, 200, 3},
    {"crypt-keeper", "Silence the Crypt Keeper", "the crypt keeper", "The Crypt",
     "Elite", -1, 1392, 1392, 154, 1, 9, 150, 200, 5},
    {"pirate-captain", "The Widow Maker's Captain", "pirate captain", "The Widow Maker Aft Deck",
     "Elite", -1, 967, 967, 319, 1, 10, 200, 250, 6},
    {"paranoid-wizard", "A Warrant for the Wizard", "paranoid wizard", "Wizard's Lair",
     "Elite", -1, 3088, 3088, 331, 1, 8, 150, 150, 5}
};

static const struct bounty_board {
    const char *name, *place;
    int room;
} boards[] = {
    {"Brownhaven", "Town Square", 2},
    {"Oceancrest", "Oceancrest Memorial Fountain", 1000},
    {"Kista", "Kista Stables and Exercise Yard", 2002}
};

/* These identities exist only in memory. Only the natural random/permanent
 * spawn paths register them, after placing the creature in its actual room.
 * Loading a template for staff, building, inspection or a pet grants no origin.
 * free_crt always forgets it; consuming the death hook forgets it as well. */
static struct bounty_origin {
    const creature *monster;
    int template_id;
    char original_name[80];
    unsigned char credited[(PMAX + 7) / 8];
} origins[BOUNTY_ORIGINS];

void hd_bounty_monster_forget(creature *monster)
{
    unsigned i;
    if (!monster) return;
    for (i = 0; i < BOUNTY_ORIGINS; i++)
        if (origins[i].monster == monster) memset(&origins[i], 0, sizeof(origins[i]));
}

static int monster_policy(hd_bank *bank, int template_id)
{
    char key[16];
    snprintf(key, sizeof key, "%d", template_id);
    return hd_bank_read(bank, 'M', key);
}

static unsigned elite_interval(const hd_bank *bank)
{
    if (hd_bit(bank, HD_MONSTER_NO_ELITE) || hd_bit(bank, HD_MONSTER_BOSS)) return 0;
    return hd_bit(bank, HD_MONSTER_ELITE_FREQUENT) ? 4U : 8U;
}

static void show_monster_policy(creature *player, int index)
{
    hd_bank bank;
    unsigned interval;
    if (!monster_policy(&bank, contracts[index].monster)) {
        print(player->fd, "Monster flags unavailable; elite promotion disabled until reviewed.\n");
        return;
    }
    print(player->fd, "Monster flags:%s%s%s%s\n",
          hd_bit(&bank, HD_MONSTER_NO_ELITE) ? " NO_ELITE" : "",
          hd_bit(&bank, HD_MONSTER_ELITE_FREQUENT) ? " ELITE_FREQUENT" : "",
          hd_bit(&bank, HD_MONSTER_BOSS) ? " BOSS" : "",
          !hd_bit(&bank, HD_MONSTER_NO_ELITE) && !hd_bit(&bank, HD_MONSTER_ELITE_FREQUENT) &&
              !hd_bit(&bank, HD_MONSTER_BOSS) ? " none configured" : "");
    interval = elite_interval(&bank);
    if (index >= 6) print(player->fd, "Weekly permanent target; wandering elite promotion does not apply.\n");
    else if (!interval) print(player->fd, "Elite promotion: disabled.\n");
    else print(player->fd, "Elite promotion: every %u eligible wandering spawns.\n", interval);
}

/* Only fresh, wandering daily targets can roll an elite. Permanent creatures
 * may be reloaded, so they never receive this in-memory adjustment. */
static void promote_elite(creature *m, int template_id)
{
    static unsigned spawns[6];
    unsigned i;
    if (F_ISSET(m, MPERMT) || F_ISSET(m, MCHARM) || F_ISSET(m, MDMFOL) ||
        F_ISSET(m, MTRADE) || F_ISSET(m, MUNKIL) || m->following ||
        m->hpcur != m->hpmax || m->hpmax < 4 || m->hpmax > 26000 ||
        m->experience < 4 || m->experience > 1000000000L) return;
    for (i = 0; i < 6; i++) {
        const struct bounty_contract *c = &contracts[i];
        if (c->monster != template_id || strcmp(m->name, c->target) ||
            m->parent_rom->rom_num < c->room_first || m->parent_rom->rom_num > c->room_last) continue;
        hd_bank bank;
        unsigned interval;
        if (!monster_policy(&bank, template_id) || !(interval = elite_interval(&bank))) return;
        if (++spawns[i] % interval) return;
        m->hpmax += m->hpmax / 4;
        m->hpcur = m->hpmax;
        m->experience += m->experience / 2;
        /* The original keys remain available for targeting. */
        strcat(m->name, " [Elite]");
        return;
    }
}

void hd_bounty_monster_origin(creature *monster, int template_id)
{
    unsigned i;
    int target = 0;
    if (!monster) return;
    hd_bounty_monster_forget(monster);
    if (monster->type != MONSTER || !monster->parent_rom || monster->hpcur <= 0 ||
        strnlen(monster->name, sizeof monster->name) == sizeof monster->name) return;
    for (i = 0; i < HD_BOUNTY_CONTRACTS; i++)
        if (contracts[i].monster == template_id) target = 1;
    if (!target) return;
    for (i = 0; i < BOUNTY_ORIGINS; i++) if (!origins[i].monster) {
        promote_elite(monster, template_id);
        origins[i].monster = monster;
        origins[i].template_id = template_id;
        memcpy(origins[i].original_name, monster->name, sizeof monster->name);
        return;
    }
    /* A full registry refuses new credit rather than evicting a live origin. */
}

static struct bounty_origin *monster_origin(creature *monster)
{
    unsigned i;
    for (i = 0; i < BOUNTY_ORIGINS; i++)
        if (origins[i].monster == monster &&
            !strncmp(origins[i].original_name, monster->name, sizeof monster->name))
            return &origins[i];
    return NULL;
}

static int monster_possessed(const creature *monster)
{
    int fd;
    for (fd = 0; fd < Tablesize && fd < PMAX; fd++)
        if (Ply[fd].extr && Ply[fd].extr->alias_crt == monster) return 1;
    return 0;
}

/* Native room eviction persists its permanent population. Restore provenance
 * only from a successfully decoded world room, against its permanent slots
 * and a fresh authoritative template. Generic creature loads and ordinary
 * staff summons do not call this boundary; saved permanent world populations
 * are trusted only after the checks below. No legacy save field is repurposed. */
void hd_bounty_restore_room(room *location)
{
    ctag *tag;
    creature *monster, *base;
    const struct bounty_contract *contract;
    unsigned count = 0, index;
    int slot, matches;
    if (!location) return;
    for (tag = location->first_mon; tag; tag = tag->next_tag)
        if (++count > CMAX || !tag->crt) return;
    for (tag = location->first_mon; tag; tag = tag->next_tag) {
        monster = tag->crt;
        hd_bounty_monster_forget(monster);
        if (monster->type != MONSTER || monster->parent_rom != location ||
            !F_ISSET(monster, MPERMT) || F_ISSET(monster, MCHARM) ||
            F_ISSET(monster, MTRADE) || F_ISSET(monster, MDMFOL) ||
            F_ISSET(monster, MUNKIL) || monster->following || monster_possessed(monster) ||
            monster->hpcur <= 0 || monster->hpmax <= 0 || monster->hpcur > monster->hpmax ||
            monster->experience <= 0) continue;
        for (index = 0; index < HD_BOUNTY_CONTRACTS; index++) {
            contract = &contracts[index];
            if (location->rom_num < contract->room_first || location->rom_num > contract->room_last ||
                strncmp(monster->name, contract->target, sizeof monster->name)) continue;
            for (slot = 0; slot < 10; slot++)
                if (location->perm_mon[slot].misc == contract->monster) break;
            if (slot == 10) continue;
            base = NULL;
            if (load_crt(contract->monster, &base) < 0 || !base) {
                if (base && base != monster) free_crt(base);
                continue;
            }
            /* load_crt returns an owned copy, never the room's live creature. */
            if (base == monster) continue;
            matches = base->type == MONSTER &&
                !strncmp(base->name, monster->name, sizeof monster->name) &&
                !memcmp(base->key, monster->key, sizeof monster->key) &&
                base->level == monster->level && base->class == monster->class &&
                base->race == monster->race && base->hpmax == monster->hpmax &&
                base->experience == monster->experience;
            if (matches) hd_bounty_monster_origin(monster, contract->monster);
            free_crt(base);
            break;
        }
    }
}

static int session(const creature *player)
{
    int fd = player ? player->fd : -1;
    size_t i, length;
    if (!player || player->type != PLAYER || fd < 0 || fd >= PMAX || fd >= Tablesize ||
        Ply[fd].ply != player || !Ply[fd].io || !Ply[fd].extr || Ply[fd].extr->alias_crt)
        return 0;
    length = strnlen(player->name, sizeof player->name);
    if (length < 3 || length >= HD_HOME_NAME_BYTES || player->name[0] < 'A' || player->name[0] > 'Z') return 0;
    for (i = 1; i < length; i++) if (player->name[i] < 'a' || player->name[i] > 'z') return 0;
    return 1;
}

static int adventurer(creature *player)
{
    return session(player) && player->class >= ASSASSIN && player->class < CARETAKER &&
        player->hpcur > 0 && !hd_home_pending_reload(player) &&
        hd_staff_role(player) == HD_ROLE_PLAYER;
}

static unsigned long bounty_time(void)
{
#ifdef HD_BOUNTY_TEST_TIME
    extern long hd_bounty_test_now(void);
    long now = hd_bounty_test_now();
#else
    time_t now = time(NULL);
#endif
    return now > 0 && (unsigned long)now <= BOUNTY_TIME_MAX ? (unsigned long)now : 0;
}

static int board_at(const creature *player)
{
    unsigned i;
    if (!player->parent_rom) return -1;
    for (i = 0; i < sizeof boards / sizeof boards[0]; i++)
        if (player->parent_rom->rom_num == boards[i].room) return (int)i;
    return -1;
}

void hd_bounty_room_notice(creature *player)
{
    if (session(player) && board_at(player) >= 0) {
        print(player->fd, "A regional bounty board stands here. Type bounty to read it.\n");
        print(player->fd, "A Hunter's Guild desk shares the board. Type bounty services for its services.\n");
    }
}

static int contract_index(const char *id)
{
    unsigned i;
    for (i = 0; i < HD_BOUNTY_CONTRACTS; i++) if (!strcmp(id, contracts[i].id)) return (int)i;
    return -1;
}

static void monster_flags(creature *player, int words, const char *id,
                          const char *flag, const char *value)
{
    static const char *const names[] = {"NO_ELITE", "ELITE_FREQUENT", "BOSS"};
    creature *base = NULL;
    int index, i;
    char key[16];
    const struct bounty_contract *c;
    if (player->class < DM || F_ISSET(player, PALIAS)) {
        print(player->fd, "Native DM required for monster template flags.\n");
        return;
    }
    if (words != 3 && words != 5) goto usage;
    index = contract_index(id);
    if (index < 0) {
        print(player->fd, "Unknown bounty template. Use a verified contract ID.\n");
        return;
    }
    c = &contracts[index];
    if (words == 5) {
        for (i = 0; i < 3 && strcasecmp(names[i], flag); i++) {}
        if (i == 3 || (strcmp(value, "on") && strcmp(value, "off"))) goto usage;
        if (load_crt(c->monster, &base) < 0 || !base || base->type != MONSTER ||
            base->hpmax <= 0 || strnlen(base->name, sizeof base->name) == sizeof base->name ||
            strcmp(base->name, c->target)) {
            if (base) free_crt(base);
            print(player->fd, "Monster template could not be verified. No flags changed.\n");
            return;
        }
        free_crt(base);
        snprintf(key, sizeof key, "%d", c->monster);
        if (!hd_bank_update('M', key, (unsigned)i+1, !strcmp(value, "on"))) {
            print(player->fd, "Monster flags unavailable. No changes saved.\n");
            return;
        }
        print(player->fd, "Updated %s on template %d (%s).\n", names[i], c->monster, c->target);
    }
    print(player->fd, "Template %d / %s\n", c->monster, c->target);
    show_monster_policy(player, index);
    return;
usage:
    print(player->fd, "bounty monsterflags <contract-id> [NO_ELITE|ELITE_FREQUENT|BOSS on|off]\n");
}

static uint32_t contract_cycle(int index, uint32_t day)
{
    return index < 6 ? day + 1 : (day + 3) / 7 + 1;
}

static int offered(int index, uint32_t day)
{
    return index < 6 ? index % 2 == (int)(day % 2) : index == 6 + (int)(((day + 3) / 7) % 3);
}

static int clock_forward(const struct hd_bounty_record *state, uint32_t day)
{
    unsigned i;
    if (state->history_count && state->history_day[0] > day + 1) return 0;
    for (i = 0; i < HD_BOUNTY_CONTRACTS; i++)
        if (state->last_claim[i] > contract_cycle((int)i, day)) return 0;
    return !state->active_id || state->active_cycle <= contract_cycle((int)state->active_id - 1, day);
}

static const char *rank_name(uint32_t reputation)
{
    if (reputation >= 150) return "Warden";
    if (reputation >= 75) return "Veteran";
    if (reputation >= 30) return "Hunter";
    if (reputation >= 10) return "Tracker";
    return "Novice";
}

static int bounty_progress_alerts(const creature *player)
{
    hd_bank preferences;
    /* An unreadable preference never hides progress or a save failure. */
    return !hd_bank_read(&preferences, 'P', player->name) ||
           !hd_bit(&preferences, HD_MUTE_BOUNTY_PROGRESS);
}

static void bounty_alerts(creature *player, int words, const char *argument)
{
    hd_bank preferences;
    if (words == 3 && strcmp(argument, "on") && strcmp(argument, "off")) {
        print(player->fd, "Use bounty alerts [on|off].\n");
        return;
    }
    if ((words == 3 && !hd_bank_update('P', player->name, HD_MUTE_BOUNTY_PROGRESS,
                                      !strcmp(argument, "off"))) ||
        !hd_bank_read(&preferences, 'P', player->name)) {
        print(player->fd, "Bounty alert preferences unavailable. Progress and rewards are unchanged.\n");
        return;
    }
    print(player->fd, "Bounty progress alerts %s. Completion and save warnings remain visible.\n",
          hd_bit(&preferences, HD_MUTE_BOUNTY_PROGRESS) ? "off" : "on");
}

static void help(creature *player)
{
    print(player->fd, "BOUNTY BOARDS / Regional contracts\nbounty guild | bounty elite | hquest journal\n");
    print(player->fd, "bounty | bounty board | bounty list\n");
    print(player->fd, "bounty info <id> | bounty accept <id>\n");
    print(player->fd, "bounty active | bounty claim | bounty abandon\n");
    print(player->fd, "bounty alerts [on|off] - routine progress notifications\n");
    print(player->fd, "bounty history | bounty rank\nbounty merchant | bounty redeem <key>\n");
    print(player->fd, "bounty services | bounty dossier <id>\n");
    print(player->fd, "Tracker (10 reputation) unlocks verified dossiers at any regional Guild desk.\n");
    print(player->fd, "Accept and claim at the contract's board; weekly hunts use any board.\n");
    print(player->fd, "One active contract. Accepted work never expires at a board refresh.\n");
    print(player->fd, "Daily boards: 00:00 UTC. Weekly hunt: Monday 00:00 UTC.\n");
    print(player->fd, "Each contract pays once per posted day or week, for each character.\n");
    print(player->fd, "Contribute damage in the target's room; idle followers earn no credit.\n");
    print(player->fd, "Pets, charmed creatures and ordinary staff summons do not count.\n");
    print(player->fd, "Abandoning discards only the active contract's progress.\n");
}

static void show_detail(creature *player, int index)
{
    const struct bounty_contract *c = &contracts[index];
    print(player->fd, "%s [%s %s]\n", c->title, c->tier, index < 6 ? "daily" : "weekly");
    print(player->fd, "ID: %s | Minimum level: %d\n", c->id, c->level);
    print(player->fd, "Defeat %d x %s in %s.\n", c->required, c->target, c->region);
    print(player->fd, "Reward: %ld gold, %ld XP, %u hunter reputation.\n", c->gold, c->xp, c->reputation);
    if (c->board < 0) print(player->fd, "Accept and claim: any regional bounty board.\n");
    else print(player->fd, "Accept and claim: %s, %s.\n", boards[c->board].place, boards[c->board].name);
    print(player->fd, "Contract rewards are fixed; monster XP/gold events do not multiply them.\n");
}

static void show_active(creature *player, const struct hd_bounty_record *state)
{
    const struct bounty_contract *c;
    if (!state->active_id) {
        print(player->fd, "No active bounty. Visit a board and use bounty accept <id>.\n");
        return;
    }
    c = &contracts[state->active_id - 1];
    print(player->fd, "ACTIVE BOUNTY / %s\n", c->title);
    print(player->fd, "%s: %u/%d | %s\n", c->id, state->progress, c->required,
          state->progress == (unsigned)c->required ? "READY TO CLAIM" : "In progress");
    print(player->fd, "Target: %s in %s.\n", c->target, c->region);
    print(player->fd, "Reward: %ld gold, %ld XP, %u reputation.\n", c->gold, c->xp, c->reputation);
    if (c->board < 0) print(player->fd, "Claim at any regional bounty board.\n");
    else print(player->fd, "Claim at %s in %s.\n", boards[c->board].place, boards[c->board].name);
    print(player->fd, "This accepted contract remains yours when the board refreshes.\n");
}

static void show_offer(creature *player, const struct hd_bounty_record *state, int index, uint32_t day)
{
    const struct bounty_contract *c = &contracts[index];
    const char *status = state->last_claim[index] >= contract_cycle(index, day) ? "Claimed" :
        state->active_id == (unsigned)(index + 1) ? "Accepted" : player->level < c->level ? "Level locked" : "Available";
    print(player->fd, "  %s | Level %d+ | %s\n", c->id, c->level, status);
    print(player->fd, "  %d x %s | %ld gold / %ld XP / %u reputation\n",
          c->required, c->target, c->gold, c->xp, c->reputation);
}

static void regional_board(creature *player, const struct hd_bounty_record *state,
                           int region, uint32_t day)
{
    int i, index = region * 2 + (int)(day % 2);
    unsigned standing = state->local.earned[region];
    print(player->fd, "%s / %s | Standing %u\n", boards[region].name, boards[region].place, standing);
    show_offer(player, state, index, day);
    print(player->fd, "Hunt in %s. Return here to claim.\n", contracts[index].region);
    for (i = region * 2; i < region * 2 + 2; i++) {
        const struct hd_service_reward *item = &hd_service_catalog()[i];
        if (state->redeemed & (1U << i)) print(player->fd, "%s - collected\n", item->name);
        else if (standing >= item->points)
            print(player->fd, "%s - bounty redeem %s\n", item->name, item->key);
        else print(player->fd, "%s - %u more standing\n", item->name, item->points - standing);
    }
    if (state->active_id && contracts[state->active_id - 1].board == region) show_active(player, state);
}

static void elite_hunts(creature *player, const struct hd_bounty_record *state, uint32_t day)
{
    int i;
    print(player->fd, "ELITE HUNTS / Weekly trophies\n");
    for (i = 6; i < (int)HD_BOUNTY_CONTRACTS; ++i) {
        print(player->fd, "%s | %s | %s%s\n", contracts[i].title, contracts[i].region,
              state->last_claim[i] ? "Trophy earned" : "Unclaimed trophy",
              offered(i, day) ? " [Posted]" : "");
        if (offered(i, day)) show_offer(player, state, i, day);
    }
    if (state->active_id > 6) show_active(player, state);
    print(player->fd, "Claim weekly hunts at any board. A refresh keeps your accepted hunt.\n");
    print(player->fd, "Wandering [Elite] daily targets have 25%% more HP and 50%% more base XP.\n");
    print(player->fd, "Template flags may change the usual elite spawn frequency. See Guild dossiers.\n");
    print(player->fd, "They count once for the matching daily hunt, never for a weekly trophy.\n");
}

static void guild_record(creature *player, const struct hd_bounty_record *state, uint32_t day)
{
    int i, best = -1, seals = 0, trophies = 0;
    print(player->fd, "HUNTER'S GUILD / %s\n", player->name);
    if (!state->completed) print(player->fd, "Applicant - claim any contract for your charter.\n");
    else print(player->fd, "Chartered %s | %u reputation | %u claims\n",
               rank_name(state->reputation), state->reputation, state->completed);
    for (i = 0; i < 3; ++i) {
        int n = !!state->last_claim[2*i] + !!state->last_claim[2*i+1];
        seals += n == 2;
        print(player->fd, "%s seal %d/2%s\n", boards[i].name, n, n == 2 ? " - earned" : "");
    }
    for (i = 6; i < (int)HD_BOUNTY_CONTRACTS; ++i) trophies += !!state->last_claim[i];
    print(player->fd, "Elite trophies %d/3 | bounty elite\n", trophies);
    if (seals == 3) print(player->fd, "Honor: Three Roads\n");
    if (trophies == 3) print(player->fd, "Honor: Crown of the Hunt\n");
    if (seals == 3 && trophies == 3) print(player->fd, "Guild distinction: Master of the Nine\n");
    print(player->fd, "Guild desks: bounty services | bounty dossier <id> (Tracker, at any regional board)\n");
    if (state->active_id) { show_active(player, state); return; }
    /* Prefer a missing seal or trophy, then the highest reputation. */
    for (i = 0; i < (int)HD_BOUNTY_CONTRACTS; ++i) {
        if (!offered(i, day) || player->level < contracts[i].level ||
            state->last_claim[i] >= contract_cycle(i, day)) continue;
        if (best < 0 || (!state->last_claim[i] && state->last_claim[best]) ||
            (!!state->last_claim[i] == !!state->last_claim[best] &&
             contracts[i].reputation > contracts[best].reputation)) best = i;
    }
    if (best < 0) print(player->fd, "No eligible postings remain. Check bounty after refresh.\n");
    else {
        int board = contracts[best].board;
        print(player->fd, "Guild dispatch: bounty accept %s at %s.\n", contracts[best].id,
              board < 0 ? "any regional board" : boards[board].place);
    }
}

static void show_boards(creature *player, const struct hd_bounty_record *state, uint32_t day)
{
    int i, here = board_at(player);
    print(player->fd, "HOLLOWDEEP / REGIONAL BOUNTY BOARDS\n");
    for (i = 0; i < 3; i++) {
        print(player->fd, "%s - %s%s\n", boards[i].name, boards[i].place, here == i ? " [You are here]" : "");
        show_offer(player, state, i * 2 + (int)(day % 2), day);
    }
    print(player->fd, "bounty brownhaven | bounty oceancrest | bounty kista\nRegional rewards: bounty rank | bounty merchant | bounty redeem <key>\n");
    print(player->fd, "bounty guild | bounty elite\nWEEKLY ELITE HUNT - accepted at any board\n");
    show_offer(player, state, 6 + (int)(((day + 3) / 7) % 3), day);
    print(player->fd, "Daily refresh: 00:00 UTC. Weekly refresh: Monday 00:00 UTC.\n");
    print(player->fd, "bounty info <id> | bounty accept <id> | bounty active\n");
    print(player->fd, "Guild desks: bounty services | bounty dossier <id>\n");
    if (state->active_id) print(player->fd, "You have an active contract; finish or abandon it before accepting another.\n");
}

static void show_rank(creature *player, const struct hd_bounty_record *state)
{
    unsigned next = state->reputation < 10 ? 10 : state->reputation < 30 ? 30 :
        state->reputation < 75 ? 75 : state->reputation < 150 ? 150 : 0;
    print(player->fd, "HUNTER RECORD / %s\n", player->name);
    print(player->fd, "Rank: %s | Reputation: %u | Contracts claimed: %u\n",
          rank_name(state->reputation), state->reputation, state->completed);
    if (next) print(player->fd, "Next rank: %s at %u reputation (%u more).\n", rank_name(next), next, next - state->reputation);
    else print(player->fd, "You hold the highest current hunter rank.\n");
    {
        unsigned i;
        for (i=0; i<3; ++i)
            print(player->fd, "%s standing: %u\n", boards[i].name,state->local.earned[i]);
        print(player->fd, "Daily claims build local standing. See bounty merchant for rewards.\n");
    }
    print(player->fd, "Hunter rank is an earned honor; it does not change your staff title.\n");
}

static void show_merchant(creature *player, const struct hd_bounty_record *state)
{
    unsigned i;
    print(player->fd, "Regional outfitters | bounty redeem <key> at the issuing board\n");
    for (i = 0; i < 6; ++i) {
        const struct hd_service_reward *r = &hd_service_catalog()[i];
        if (!(i % 2)) print(player->fd, "%s | %s | %u standing\n", boards[i / 2].name,
            boards[i / 2].place, state->local.earned[i / 2]);
        print(player->fd, "  %s [%s] %u required - %s\n", r->name, r->key, r->points,
            state->redeemed & (1U << i) ? "claimed" :
            state->local.earned[i / 2] >= r->points ? "available" : "locked");
    }
}

static void show_guild_desks(creature *player)
{
    unsigned i;
    int here = board_at(player);
    for (i = 0; i < sizeof boards / sizeof boards[0]; ++i)
        print(player->fd, "  %s - %s%s\n", boards[i].name, boards[i].place,
              here == (int)i ? " [You are here]" : "");
}

static void show_guild_services(creature *player, const struct hd_bounty_record *state)
{
    int here = board_at(player);
    print(player->fd, "HUNTER'S GUILD / SERVICES\n");
    if (!state->completed)
        print(player->fd, "Dossiers: locked until your first successful bounty claim earns a Guild charter.\n");
    else if (state->reputation < 10)
        print(player->fd, "Dossiers: locked until Tracker (10 reputation; %u more needed).\n",
              10 - state->reputation);
    else if (here < 0)
        print(player->fd, "Dossiers: unlocked. Visit a Guild desk at any regional bounty board.\n");
    else
        print(player->fd, "Dossiers: ready at the %s Guild desk.\n", boards[here].name);
    print(player->fd, "Use bounty dossier <id> for any of the nine contracts, including unposted offers.\n");
    print(player->fd, "Guild desks share the regional bounty boards:\n");
    show_guild_desks(player);
    print(player->fd, "Reading a dossier leaves your current contract unchanged.\n");
    show_merchant(player, state);
    print(player->fd, "Outfitters keep their local-standing requirements. Redemption does not spend standing.\n");
}

static void show_guild_dossier(creature *player, const struct hd_bounty_record *state, int index)
{
    static const struct { int flag; const char *label; } traits[] = {
        {MAGGRE, "aggressive"}, {MGAGGR, "aggressive toward good characters"},
        {MEAGGR, "aggressive toward evil characters"}, {MFOLLO, "pursues attackers"},
        {MFLEER, "may flee"}, {MPOISS, "poisoning attacks"}, {MUNDED, "undead"},
        {MMAGIC, "spellcasting"}, {MBRETH, "breath weapon"},
        {MMGONL, "unharmed by weapon attacks"}, {MENONL, "requires enchanted weapons for weapon damage"},
        {MDINVI, "detects invisibility"}, {MRMAGI, "magic resistance"},
        {MENEDR, "energy drain"}, {MDISEA, "disease attacks"},
        {MDISIT, "dissolves equipment"}, {MRBEFD, "stun resistance"},
        {MNOCIR, "resists circling"}, {MBLNDR, "blinding attacks"}, {MUNKIL, "cannot be harmed"}
    };
    const struct bounty_contract *c = &contracts[index];
    creature *base = NULL;
    unsigned i, shown = 0;
    if (!state->completed) {
        print(player->fd, "Claim your first bounty to earn a Hunter's Guild charter before requesting a dossier.\n");
        return;
    }
    if (state->reputation < 10) {
        print(player->fd, "Guild dossiers require Tracker (10 reputation; %u more needed).\n",
              10 - state->reputation);
        return;
    }
    if (board_at(player) < 0) {
        print(player->fd, "Visit a Hunter's Guild desk at any regional bounty board to read a dossier:\n");
        show_guild_desks(player);
        return;
    }
    /* load_crt supplies an owned template copy. Inspect no live encounter,
     * register no spawn provenance, and release the copy on every path. */
    if (load_crt(c->monster, &base) < 0 || !base) {
        if (base) free_crt(base);
        print(player->fd, "The Guild cannot verify that target's template right now. Try again later.\n");
        return;
    }
    if (base->type != MONSTER || base->level <= 0 || base->hpmax <= 0 ||
        strnlen(base->name, sizeof base->name) == sizeof base->name || strcmp(base->name, c->target)) {
        free_crt(base);
        print(player->fd, "The Guild cannot verify that target's template. Ask staff to check the dossier.\n");
        return;
    }
    print(player->fd, "HUNTER'S GUILD / DOSSIER\n");
    print(player->fd, "%s [%s]\nTarget: %s in %s.\n", c->title, c->id, base->name, c->region);
    print(player->fd, "Template level: %d | Maximum HP: %d\n", (int)base->level, (int)base->hpmax);
    print(player->fd, "Recorded combat traits: ");
    for (i = 0; i < sizeof traits / sizeof traits[0]; ++i) if (F_ISSET(base, traits[i].flag)) {
        print(player->fd, "%s%s", shown ? "; " : "", traits[i].label);
        ++shown;
    }
    if (!shown) print(player->fd, "no listed combat flags are set");
    print(player->fd, ".\n");
    free_crt(base);
    show_monster_policy(player, index);
    print(player->fd, "Guild records describe the base creature. Conditions during an encounter may differ.\n");
    print(player->fd, "Use bounty info %s for contract requirements and rewards.\n", c->id);
}

static void show_history(creature *player, const struct hd_bounty_record *state)
{
    unsigned i;
    print(player->fd, "BOUNTY HISTORY / %u lifetime claims\n", state->completed);
    if (!state->history_count) print(player->fd, "No bounties claimed yet.\n");
    for (i = 0; i < state->history_count; i++) {
        time_t when = (time_t)((state->history_day[i] - 1) * 86400UL);
        struct tm *date = gmtime(&when);
        char stamp[20] = "unknown date";
        if (date) strftime(stamp, sizeof stamp, "%Y-%m-%d", date);
        print(player->fd, "%s UTC - %s\n", stamp, contracts[state->history_id[i] - 1].title);
    }
    print(player->fd, "The five most recent successful claims are shown.\n");
}

static int save_change(creature *player, const struct hd_bounty_record *old,
                       const struct hd_bounty_record *next, long gold, long xp)
{
    int result = hd_bounty_update(player, old, next, gold, xp);
    if (result == HD_HOME_UNCERTAIN || result == HD_HOME_CONFLICT) {
        hd_bounty_reload(player);
        return DISCONNECT;
    }
    if (result != HD_HOME_OK) {
        print(player->fd, "The bounty change could not be saved. Your contract and rewards are unchanged.\n");
        return -1;
    }
    return 0;
}

int hd_bounty(creature *player, cmd *command)
{
    struct hd_bounty_record state, next;
    char verb[25], action[25] = "board", argument[25] = "", flag[25] = "", value[25] = "", tail;
    int words, index, here, result;
    unsigned i;
    unsigned long now;
    uint32_t day;
    const struct bounty_contract *c;
    if (!session(player) || !command) return 0;
    if (hd_home_pending_reload(player)) return hd_bounty_reload(player);
    if (strnlen(command->fullstr, sizeof command->fullstr) == sizeof command->fullstr) goto usage;
    words = sscanf(command->fullstr, "%24s %24s %24s %24s %24s %c", verb, action, argument, flag, value, &tail);
    if (words < 1 || words > 5 || (strcmp(verb, "bounty") && strcmp(verb, "bounties"))) goto usage;
    if (words >= 2 && !strcmp(action, "monsterflags")) {
        monster_flags(player, words, argument, flag, value);
        return 0;
    }
    if (words > 3) goto usage;
    if ((words == 2 && !strcmp(action, "help"))) goto usage;
    if (words >= 2 && !strcmp(action, "alerts")) {
        bounty_alerts(player, words, argument);
        return 0;
    }
    if (!hd_bounty_read(player->name, &state)) {
        print(player->fd, "Your bounty record could not be read. Save your character and try again; ask staff if it persists.\n");
        return 0;
    }
    if (!hd_bounty_record_valid(&state)) {
        print(player->fd, "Your bounty record needs a host check. No progress or reward was changed.\n");
        return 0;
    }
    if (words == 2 && !strcmp(action, "active")) { show_active(player, &state); return 0; }
    if (words == 2 && !strcmp(action, "history")) { show_history(player, &state); return 0; }
    if (words == 2 && !strcmp(action, "rank")) { show_rank(player, &state); return 0; }
    if (words == 2 && !strcmp(action, "services")) { show_guild_services(player, &state); return 0; }
    if (words == 3 && !strcmp(action, "dossier")) {
        index = contract_index(argument);
        if (index < 0) goto unknown;
        show_guild_dossier(player, &state, index);
        return 0;
    }
    if (words == 2 && !strcmp(action,"merchant")) {
        show_merchant(player, &state);
        return 0;
    }
    if (words == 3 && !strcmp(action,"redeem")) {
        const struct hd_service_reward *items=hd_service_catalog();
        for (i=0;i<6 && strcmp(argument,items[i].key);++i) {}
        if (i==6) print(player->fd,"Unknown item. See bounty merchant.\n");
        else if (!adventurer(player)) print(player->fd,"Only living non-staff adventurers may redeem gear.\n");
        else if (board_at(player)!=(int)(i/2)) print(player->fd,"Visit %s in %s.\n",boards[i/2].place,boards[i/2].name);
        else if (state.redeemed & (1U<<i)) print(player->fd,"You already redeemed that reward.\n");
        else if (state.local.earned[i/2]<items[i].points)
            print(player->fd,"You need %u local standing for that reward.\n",items[i].points);
        else {
            next=state;
            next.redeemed |= 1U<<i;
            result=save_change(player,&state,&next,0,0);
            if (result==DISCONNECT) return DISCONNECT;
            if (!result) print(player->fd,"You receive %s. Your standing is unchanged.\n",items[i].name);
            else print(player->fd,"Check your inventory space and carrying capacity.\n");
        }
        return 0;
    }
    if (words == 3 && !strcmp(action, "info")) {
        index = contract_index(argument);
        if (index < 0) goto unknown;
        show_detail(player, index);
        return 0;
    }
    now = bounty_time();
    if (!now) { print(player->fd, "The bounty board's clock is unavailable. Try again later.\n"); return 0; }
    day = (uint32_t)(now / 86400UL);
    if (words == 2 && !strcmp(action, "elite")) {
        elite_hunts(player, &state, day);
        return 0;
    }
    if (words == 2 && !strcmp(action, "guild")) {
        guild_record(player, &state, day);
        return 0;
    }
    if (words == 2) {
        static const char *towns[] = {"brownhaven", "oceancrest", "kista"};
        for (i = 0; i < 3; i++) if (!strcmp(action, towns[i])) {
            regional_board(player, &state, i, day);
            return 0;
        }
    }
    if (words == 1 || (words == 2 && (!strcmp(action, "board") || !strcmp(action, "list")))) {
        show_boards(player, &state, day);
        return 0;
    }
    if ((words != 3 || strcmp(action, "accept")) &&
        (words != 2 || (strcmp(action, "claim") && strcmp(action, "abandon")))) goto usage;
    if (!adventurer(player)) {
        print(player->fd, "Bounty contracts require a living adventuring character without staff privileges.\n");
        return 0;
    }
    if (!clock_forward(&state, day)) {
        print(player->fd, "The board's clock predates your saved record. Your accepted work is safe; try again later.\n");
        return 0;
    }
    next = state;
    here = board_at(player);
    if (!strcmp(action, "accept")) {
        index = contract_index(argument);
        if (index < 0) goto unknown;
        c = &contracts[index];
        if (state.active_id) { print(player->fd, "You already have an active bounty. Finish or abandon it first.\n"); return 0; }
        if (here < 0 || (c->board >= 0 && here != c->board)) {
            if (c->board < 0) print(player->fd, "Visit a regional bounty board to accept this weekly hunt.\n");
            else print(player->fd, "Accept this contract at %s in %s.\n", boards[c->board].place, boards[c->board].name);
            return 0;
        }
        if (!offered(index, day)) { print(player->fd, "That contract is not currently posted. Use bounty to see this rotation.\n"); return 0; }
        if (state.last_claim[index] >= contract_cycle(index, day)) {
            print(player->fd, "You already claimed that contract for this posted cycle.\n"); return 0;
        }
        if (player->level < c->level) { print(player->fd, "This contract requires level %d.\n", c->level); return 0; }
        next.active_id = (uint32_t)index + 1;
        next.active_cycle = contract_cycle(index, day);
        next.progress = 0;
        result = save_change(player, &state, &next, 0, 0);
        if (result) return result == DISCONNECT ? DISCONNECT : 0;
        print(player->fd, "Bounty accepted: %s.\n", c->title);
        print(player->fd, "Defeat %d x %s in %s.\n", c->required, c->target, c->region);
        print(player->fd, "Use bounty active to check progress. Accepted work survives refreshes and reconnects.\n");
        return 0;
    }
    if (!state.active_id) { print(player->fd, "No active bounty to %s.\n", action); return 0; }
    index = (int)state.active_id - 1;
    c = &contracts[index];
    if (!strcmp(action, "abandon")) {
        next.active_id = next.active_cycle = next.progress = 0;
        result = save_change(player, &state, &next, 0, 0);
        if (result) return result == DISCONNECT ? DISCONNECT : 0;
        print(player->fd, "Bounty abandoned: %s. Your claimed rewards and hunter record remain.\n", c->title);
        return 0;
    }
    if (state.progress != (unsigned)c->required) {
        print(player->fd, "This bounty is not ready: %u/%d targets defeated.\n", state.progress, c->required); return 0;
    }
    if (here < 0 || (c->board >= 0 && here != c->board)) {
        if (c->board < 0) print(player->fd, "Return to a regional bounty board to claim this weekly hunt.\n");
        else print(player->fd, "Return to %s in %s to claim this bounty.\n", boards[c->board].place, boards[c->board].name);
        return 0;
    }
    if (state.last_claim[index] >= state.active_cycle || state.completed == UINT32_MAX ||
        state.reputation > UINT32_MAX - c->reputation || player->gold < 0 || player->experience < 0 ||
        (unsigned long long)player->gold + c->gold > HD_BOUNTY_REWARD_LIMIT ||
        (unsigned long long)player->experience + c->xp > HD_BOUNTY_REWARD_LIMIT) {
        print(player->fd, "The full bounty reward cannot be added safely. Your ready contract remains unclaimed.\n");
        return 0;
    }
    next.last_claim[index] = state.active_cycle;
    next.completed++;
    next.reputation += c->reputation;
    for (i = HD_BOUNTY_HISTORY - 1; i; i--) {
        next.history_id[i] = state.history_id[i - 1];
        next.history_day[i] = state.history_day[i - 1];
    }
    next.history_id[0] = state.active_id;
    next.history_day[0] = day + 1;
    if (next.history_count < HD_BOUNTY_HISTORY) next.history_count++;
    next.active_id = next.active_cycle = next.progress = 0;
    result = save_change(player, &state, &next, c->gold, c->xp);
    if (result) return result == DISCONNECT ? DISCONNECT : 0;
    print(player->fd, "Bounty claimed: %s.\n", c->title);
    print(player->fd, "Received %ld gold, %ld XP and %u hunter reputation.\n", c->gold, c->xp, c->reputation);
    if (!state.completed) print(player->fd, "Hunter's Guild charter earned! Type bounty guild.\n");
    if (!state.last_claim[index]) {
        if (index >= 6) print(player->fd, "Elite trophy earned: %s.\n", c->title);
        else if (state.last_claim[index ^ 1]) print(player->fd, "%s seal earned!\n", boards[c->board].name);
    }
    if (strcmp(rank_name(state.reputation), rank_name(next.reputation)))
        print(player->fd, "Hunter rank gained: %s!\n", rank_name(next.reputation));
    return 0;
unknown:
    print(player->fd, "Unknown contract ID. Use bounty to see the posted contracts.\n");
    return 0;
usage:
    help(player);
    return 0;
}

void hd_bounty_kill(creature *player, creature *monster)
{
    struct bounty_origin *origin;
    struct hd_bounty_record state, next;
    const struct bounty_contract *c;
    etag *enemy;
    int result, slot, room_id, contributed = 0;
    unsigned visited = 0;
    if (!monster || monster->type != MONSTER || !monster->parent_rom || monster->hpcur > 0 ||
        monster->experience <= 0 || monster->hpmax <= 0 || F_ISSET(monster, MTRADE) ||
        F_ISSET(monster, MCHARM) || F_ISSET(monster, MDMFOL) || F_ISSET(monster, MUNKIL) ||
        monster->following || !adventurer(player) || player->parent_rom != monster->parent_rom ||
        !(origin = monster_origin(monster))) return;
    if (monster_possessed(monster)) return;
    for (enemy = monster->first_enm; enemy; enemy = enemy->next_tag) {
        if (++visited > CMAX + PMAX) return;
        if (strnlen(enemy->enemy, sizeof enemy->enemy) == sizeof enemy->enemy) return;
        if (!strcmp(enemy->enemy, player->name) && enemy->damage > 0 &&
            (long long)monster->experience * enemy->damage / monster->hpmax > 0) contributed = 1;
    }
    if (!contributed || (origin->credited[player->fd / 8] & (1U << (player->fd % 8)))) return;
    origin->credited[player->fd / 8] |= (unsigned char)(1U << (player->fd % 8));
    if (!hd_bounty_read(player->name, &state) || !hd_bounty_record_valid(&state)) {
        print(player->fd, "Bounty progress could not be read. Ask staff to check your saved record.\n");
        return;
    }
    if (!state.active_id) return;
    c = &contracts[state.active_id - 1];
    room_id = monster->parent_rom->rom_num;
    if (origin->template_id != c->monster || room_id < c->room_first || room_id > c->room_last ||
        state.progress >= (unsigned)c->required) return;
    if (state.active_id > 6) {
        if (!F_ISSET(monster, MPERMT)) return;
        for (slot = 0; slot < 10; slot++)
            if (monster->parent_rom->perm_mon[slot].misc == c->monster) break;
        if (slot == 10) return;
    }
    next = state;
    next.progress++;
    result = hd_bounty_update(player, &state, &next, 0, 0);
    if (result == HD_HOME_UNCERTAIN || result == HD_HOME_CONFLICT) {
        hd_bounty_fence(player);
        print(player->fd, "Bounty progress needs a reconnect to confirm its saved state.\n");
    } else if (result != HD_HOME_OK) {
        print(player->fd, "This bounty progress could not be saved. Your previous progress remains.\n");
    } else if (next.progress == (unsigned)c->required || bounty_progress_alerts(player)) {
        print(player->fd, "Bounty: %s %u/%d%s\n", c->id, next.progress, c->required,
              next.progress == (unsigned)c->required ? " - READY TO CLAIM" : "");
    }
}
