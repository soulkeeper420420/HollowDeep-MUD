/* Included in hollowdeep.c after the existing Chronicle journal helpers.
 * Contract IDs, room order and journal suffixes are permanent save keys.
 * No gold, XP or items are granted. Elite credit comes from native death only. */
#include "hollowdeep_staff.h"
static const struct hd_bounty_definition {
    const char *id, *title, *region, *board_name, *suffix;
    unsigned int board, count, rooms[3];
    const char *places[3];
    const char *boss;
    unsigned int reward;
} hd_bounties[] = {
    {"kista-scout", "Ridge reconnaissance", "Kista", "Kista Stables",
     "bounty-kista-scout", 2002, 2, {8940, 8946, 0},
     {"Kista trailhead", "Old Survey Lookout", NULL}, NULL, 1},
    {"oceancrest-watch", "Circle patrol", "Oceancrest", "Oceancrest Guild Registry",
     "bounty-oceancrest-watch", 8600, 3, {758, 760, 759},
     {"southeast rim", "south rim", "southwest rim"}, NULL, 1},
    {"red-dragon", "Ember hunt", "Kista", "Kista Stables",
     "bounty-red-dragon", 2002, 1, {804, 0, 0},
     {"Red Dragon's Habitat", NULL, NULL}, "red dragon", 2},
    {"adamantine-dragon", "Stone hunt", "Kista", "Kista Stables",
     "bounty-adamantine", 2002, 1, {2090, 0, 0},
     {"Adamantine Dragon's Cave", NULL, NULL}, "the Adamantine Dragon", 2},
    {"frost-giant", "Winter hunt", "Oceancrest", "Oceancrest Guild Registry",
     "bounty-frost-giant", 8600, 1, {2498, 0, 0},
     {"Great Frost Giant Throne Room", NULL, NULL}, "Brumfundl the Frost Giant", 2},
    {"blue-dragon", "Storm hunt", "Oceancrest", "Oceancrest Guild Registry",
     "bounty-blue-dragon", 8600, 1, {977, 0, 0},
     {"Annetol's Cave", NULL, NULL}, "Annetol the Blue Dragon", 2}
};
#define HD_BOUNTY_COUNT (sizeof hd_bounties / sizeof hd_bounties[0])

static int hd_repeat_command(creature *, cmd *, const char *);
static int hd_merchant_command(creature *, cmd *, const char *);
static int hd_repeat_totals(creature *, unsigned int *, unsigned int *);
static void hd_repeat_elite_defeated(creature *, creature *, unsigned int);

static int hd_bounty_load(creature *p, unsigned int i, struct hd_state *s)
{
    const struct hd_bounty_definition *b = &hd_bounties[i];
    unsigned int j;
    if (!load_journal(p, s, b->suffix, 1U) ||
        s->room_count > b->count || (!s->accepted && s->room_count) ||
        (s->claimed && s->room_count != b->count)) return 0;
    for (j = 0; j < s->room_count; ++j)
        if (s->rooms[j] != b->rooms[j]) return 0;
    return 1;
}

static const char *hd_bounty_rank_name(unsigned int points)
{
    return points >= 100 ? "Exalted" : points >= 50 ? "Champion" :
           points >= 20 ? "Guardian" : points >= 10 ? "Veteran" :
           points >= 5 ? "Warden" : points >= 3 ? "Hunter" :
           points >= 1 ? "Recognized" : "Unranked";
}

static int hd_bounty_hunter(creature *p)
{
    return p && p->type == PLAYER && p->fd >= 0 && p->fd < PMAX &&
           p->class > 0 && p->class < CARETAKER && p->hpcur > 0 &&
           hd_staff_role(p) == HD_ROLE_PLAYER;
}

/* Called only in the native monster-death branch after elemental boss
 * identity and direct contribution have been checked. Independently reject
 * invalid actors and matches; one immutable completion marker per contract. */
void hd_bounty_boss_defeated(creature *boss, creature *killer)
{
    const struct hd_bounty_definition *b;
    const etag *entry;
    struct hd_state state;
    unsigned int i;
    if (!boss || boss->type != MONSTER || !boss->parent_rom ||
        !killer || killer->parent_rom != boss->parent_rom ||
        !F_ISSET(boss, MPERMT) || F_ISSET(boss, MTRADE) ||
        F_ISSET(boss, MDMFOL) || boss->experience <= 0) return;
    for (i = 0; i < HD_BOUNTY_COUNT; ++i) {
        b = &hd_bounties[i];
        if (b->boss && boss->parent_rom->rom_num == (int)b->rooms[0] &&
            !strcmp(b->boss, boss->name)) break;
    }
    if (i == HD_BOUNTY_COUNT || !hd_bounty_hunter(killer)) return;
    for (entry = boss->first_enm; entry; entry = entry->next_tag)
        if (entry->damage > 0 && !strcmp(entry->enemy, killer->name)) break;
    if (!entry) return;
    hd_repeat_elite_defeated(boss, killer, i);
    if (!hd_bounty_load(killer, i, &state)) { storage_error(killer); return; }
    if (!state.accepted || state.claimed || state.room_count) return;
    state.rooms[state.room_count++] = b->rooms[0];
    if (!save_journal(killer, &state, b->suffix)) { storage_error(killer); return; }
    print(killer->fd, "Bounty target defeated: %s. Return to %s to claim.\n",
          b->boss, b->board_name);
}

static void hd_bounty_usage(int fd)
{
    print(fd, "Usage: bounty [merchant|redeem <id>|daily|weekly|active|history|rank|accept <id>|survey <id>|claim <id>]\n");
}

int hd_bounty(creature *p, cmd *c)
{
    struct hd_state states[HD_BOUNTY_COUNT];
    struct hd_state *s;
    const struct hd_bounty_definition *b;
    const char *action;
    unsigned int i, j, points, shown = 0, total = 0, kista = 0, ocean = 0;
    int here, fd;
    if (!p || p->type != PLAYER || (fd = p->fd) < 0 || fd >= PMAX || !c) return 0;
    action = c->num > 1 ? c->str[1] : "list";
    if (c->num < 1 || c->num > 3) { hd_bounty_usage(fd); return 0; }
    for (i = 0; i < (unsigned int)c->num; ++i) {
        if (c->val[i] != 1) { hd_bounty_usage(fd); return 0; }
    }
    if (!strcmp(action, "merchant") || !strcmp(action, "redeem"))
        return hd_merchant_command(p, c, action);
    if (hd_repeat_command(p, c, action)) return 0;
    if ((c->num == 1 || c->num == 2) &&
        (!strcmp(action, "list") || !strcmp(action, "active") ||
         !strcmp(action, "history") || !strcmp(action, "rank"))) {
        /* Validate every record before presenting derived reputation. */
        for (i = 0; i < HD_BOUNTY_COUNT; ++i) {
            if (!hd_bounty_load(p, i, &states[i])) { storage_error(p); return 0; }
        }
        if (!strcmp(action, "rank") && !hd_repeat_totals(p, &kista, &ocean)) {
            print(fd, "Repeatable contract ledger unavailable; check bounty status before retrying.\n"); return 0;
        }
        total = kista + ocean;
        print(fd, "REGIONAL BOUNTY BOARDS\n");
        if (!strcmp(action, "list")) print(fd, "Repeatable boards: bounty daily | bounty weekly\nMerchant rewards: bounty merchant\n");
        for (i = 0; i < HD_BOUNTY_COUNT; ++i) {
            s = &states[i]; b = &hd_bounties[i];
            if (s->claimed) total += b->reward;
            if (!strcmp(action, "rank")) {
                for (j = 0; j < i; ++j)
                    if (!strcmp(b->region, hd_bounties[j].region)) break;
                if (j != i) continue;
                points = !strcmp(b->region, "Kista") ? kista : ocean;
                for (j = i; j < HD_BOUNTY_COUNT; ++j)
                    if (states[j].claimed && !strcmp(b->region, hd_bounties[j].region))
                        points += hd_bounties[j].reward;
                print(fd, "  %s: %u reputation - %s\n", b->region, points,
                      hd_bounty_rank_name(points));
                continue;
            }
            if (!strcmp(action, "active") && (!s->accepted || s->claimed)) continue;
            if (!strcmp(action, "history") && !s->claimed) continue;
            ++shown;
            print(fd, "%s - %s (%s) [%s]\n", b->id, b->title, b->region,
                  s->claimed ? "claimed" : !s->accepted ? "available" :
                  s->room_count == b->count ? "ready to claim" : "active");
            print(fd, "  %u/%u %s | Board: %s | Reward: %u reputation\n",
                  s->room_count, b->count, b->boss ? "boss defeats" : "checkpoints",
                  b->board_name, b->reward);
            if (b->boss) print(fd, "  Target: %s (%s)\n", b->boss, b->places[0]);
            else if (s->accepted && !s->claimed && s->room_count < b->count)
                print(fd, "  Next: %s\n", b->places[s->room_count]);
        }
        if (!strcmp(action, "rank")) print(fd, "Total regional reputation: %u\n", total);
        else if (!shown) print(fd, "No matching contracts.\n");
        return 0;
    }
    if (c->num != 3 || (strcmp(action, "accept") && strcmp(action, "survey") &&
        strcmp(action, "claim"))) { hd_bounty_usage(fd); return 0; }
    for (i = 0; i < HD_BOUNTY_COUNT; ++i)
        if (!strcmp(c->str[2], hd_bounties[i].id)) break;
    if (i == HD_BOUNTY_COUNT) { print(fd, "Unknown contract ID. Use bounty.\n"); return 0; }
    b = &hd_bounties[i]; s = &states[i];
    if (b->boss && !hd_bounty_hunter(p)) {
        print(fd, "Elite contracts require a living non-staff adventurer.\n"); return 0;
    }
    if (!hd_bounty_load(p, i, s)) { storage_error(p); return 0; }
    if (s->claimed) { print(fd, "Contract already claimed.\n"); return 0; }
    here = p->parent_rom ? p->parent_rom->rom_num : 0;
    if (!strcmp(action, "accept")) {
        if (s->accepted) { print(fd, "Contract already accepted.\n"); return 0; }
        if (here != (int)b->board) { print(fd, "Visit the board at %s.\n", b->board_name); return 0; }
        s->accepted = 1;
        if (!save_journal(p, s, b->suffix)) { storage_error(p); return 0; }
        if (b->boss) print(fd, "Accepted: %s. Defeat %s at %s.\n", b->title, b->boss, b->places[0]);
        else print(fd, "Accepted: %s. Next: %s.\n", b->title, b->places[0]);
    } else if (!s->accepted) {
        print(fd, "Accept this contract first.\n");
    } else if (!strcmp(action, "survey")) {
        if (b->boss) { print(fd, "Elite contracts require a native boss defeat, not a survey.\n"); return 0; }
        if (s->room_count == b->count) { print(fd, "All checkpoints complete. Return to %s.\n", b->board_name); return 0; }
        if (here != (int)b->rooms[s->room_count]) {
            print(fd, "Current checkpoint: %s.\n", b->places[s->room_count]); return 0;
        }
        s->rooms[s->room_count++] = (unsigned int)here;
        if (!save_journal(p, s, b->suffix)) { storage_error(p); return 0; }
        print(fd, "Checkpoint recorded: %u/%u.\n", s->room_count, b->count);
        if (s->room_count == b->count) print(fd, "Return to %s to claim.\n", b->board_name);
        else print(fd, "Next: %s.\n", b->places[s->room_count]);
    } else {
        if (here != (int)b->board) { print(fd, "Visit the board at %s.\n", b->board_name); return 0; }
        if (s->room_count != b->count) { print(fd, "Contract incomplete: %u/%u.\n", s->room_count, b->count); return 0; }
        s->claimed = 1;
        if (!save_journal(p, s, b->suffix)) { storage_error(p); return 0; }
        print(fd, "Contract complete: %s. Earned %u %s reputation.\n", b->title, b->reward, b->region);
    }
    return 0;
}
