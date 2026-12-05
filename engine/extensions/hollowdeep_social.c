/* Player clans and contribution-based monster rewards on native follow groups. */
#include "mstruct.h"
#include "hollowdeep_staff.h"
#include "hollowdeep_social.h"
#include <ctype.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

extern void print(int fd, const char *format, ...);
extern creature *find_who(char *name);

#define MAX_CLANS 24
#define MAX_MEMBERS 192
#define MAX_ROSTER 16
#define MAX_INVITES 96
#define DAILY_POINTS 20
#define INVITE_SECONDS (48UL * 3600)
#define XP_LIMIT 2147483647L
#define CLAN_FILE "clans.db"
#define NAME_BYTES 20
#define TAG_BYTES 17

struct clan {
    char tag[TAG_BYTES], leader[NAME_BYTES], successor[NAME_BYTES];
    unsigned points, today;
};
struct member { unsigned clan; char name[NAME_BYTES]; };
struct invitation { unsigned clan; char name[NAME_BYTES]; unsigned long expiry; };
struct clans {
    unsigned season, day, count, members, invites;
    struct clan clan[MAX_CLANS];
    struct member member[MAX_MEMBERS];
    struct invitation invite[MAX_INVITES];
};

static int playable(const creature *player)
{
    return player && player->type == PLAYER && player->fd >= 0 && player->class < CARETAKER;
}

static int valid_name(const char *name)
{
    size_t len = strlen(name);
    if (len < 3 || len >= NAME_BYTES || *name < 'A' || *name > 'Z') return 0;
    while (*++name) if (*name < 'a' || *name > 'z') return 0;
    return 1;
}

static int valid_tag(const char *tag)
{
    size_t len = strlen(tag);
    if (len < 3 || len >= TAG_BYTES || *tag < 'a' || *tag > 'z' ||
        !strcmp(tag, "staff") || !strcmp(tag, "hollowdeep")) return 0;
    while (*++tag) if (!(*tag >= 'a' && *tag <= 'z') && !(*tag >= '0' && *tag <= '9')) return 0;
    return 1;
}

static int clan_by_tag(const struct clans *data, const char *tag)
{
    unsigned i;
    for (i = 0; i < data->count; i++) if (!strcmp(tag, data->clan[i].tag)) return (int)i;
    return -1;
}

static int member_index(const struct clans *data, const char *name)
{
    unsigned i;
    for (i = 0; i < data->members; i++) if (!strcmp(name, data->member[i].name)) return (int)i;
    return -1;
}

static int member_clan(const struct clans *data, const char *name)
{
    int index = member_index(data, name);
    return index < 0 ? -1 : (int)data->member[index].clan;
}

static unsigned roster_size(const struct clans *data, unsigned clan)
{
    unsigned i, count = 0;
    for (i = 0; i < data->members; i++) if (data->member[i].clan == clan) count++;
    return count;
}

static int invitation_index(const struct clans *data, unsigned clan, const char *name)
{
    unsigned i;
    for (i = 0; i < data->invites; i++)
        if (data->invite[i].clan == clan && !strcmp(name, data->invite[i].name)) return (int)i;
    return -1;
}

static int valid_ledger(const struct clans *data)
{
    unsigned i, j;
    for (i = 0; i < data->count; i++) {
        const struct clan *clan = &data->clan[i];
        if (!valid_tag(clan->tag) || clan_by_tag(data, clan->tag) != (int)i ||
            !valid_name(clan->leader) || member_clan(data, clan->leader) != (int)i ||
            (strcmp(clan->successor, "-") && (!valid_name(clan->successor) ||
                member_clan(data, clan->successor) != (int)i || !strcmp(clan->successor, clan->leader))) ||
            clan->points > DAILY_POINTS * 31 || clan->today > DAILY_POINTS ||
            clan->today > clan->points || roster_size(data, i) > MAX_ROSTER) return 0;
    }
    for (i = 0; i < data->members; i++)
        if (!valid_name(data->member[i].name) || data->member[i].clan >= data->count ||
            member_index(data, data->member[i].name) != (int)i) return 0;
    for (i = 0; i < data->invites; i++) {
        const struct invitation *iv = &data->invite[i];
        if (!valid_name(iv->name) || iv->clan >= data->count || !iv->expiry ||
            iv->expiry > XP_LIMIT || member_clan(data, iv->name) >= 0) return 0;
        for (j = 0; j < i; j++)
            if (data->invite[j].clan == iv->clan && !strcmp(data->invite[j].name, iv->name)) return 0;
    }
    return 1;
}

static int load_clans(struct clans *data)
{
    int fd, ok = 0;
    FILE *file;
    unsigned i, version;
    char extra, magic[24];
    memset(data, 0, sizeof(*data));
    fd = hd_staff_open_data(CLAN_FILE);
    if (fd < 0) return fd == -1;
    if (!(file = fdopen(fd, "r"))) { close(fd); return 0; }
    if (fscanf(file, "%23s %u %u %u %u %u %u", magic, &version, &data->season,
               &data->day, &data->count, &data->members, &data->invites) != 7 ||
        strcmp(magic, "HOLLOWDEEP_CLANS") || version != 1 || data->count > MAX_CLANS ||
        data->members > MAX_MEMBERS || data->invites > MAX_INVITES ||
        data->season < 197001 || data->season > 203801 || data->season % 100 < 1 ||
        data->season % 100 > 12 || data->day > XP_LIMIT / 86400) goto finish;
    for (i = 0; i < data->count; i++) {
        struct clan *clan = &data->clan[i];
        if (fscanf(file, "%16s %19s %19s %u %u", clan->tag, clan->leader, clan->successor,
                   &clan->points, &clan->today) != 5) goto finish;
    }
    for (i = 0; i < data->members; i++)
        if (fscanf(file, "%u %19s", &data->member[i].clan, data->member[i].name) != 2) goto finish;
    for (i = 0; i < data->invites; i++)
        if (fscanf(file, "%u %19s %lu", &data->invite[i].clan, data->invite[i].name,
                   &data->invite[i].expiry) != 3) goto finish;
    ok = fscanf(file, " %c", &extra) == EOF && !ferror(file) && valid_ledger(data);
finish:
    return fclose(file) == 0 && ok;
}

static int save_clans(const struct clans *data)
{
    /* All bounded records fit well below the shared sidecar limit. */
    char buffer[16384];
    unsigned i;
    size_t used = 0;
    int size;
#define APPEND(...) do { \
    size = snprintf(buffer + used, sizeof(buffer) - used, __VA_ARGS__); \
    if (size < 0 || (size_t)size >= sizeof(buffer) - used) return 0; \
    used += (size_t)size; \
} while (0)
    if (!valid_ledger(data)) return 0;
    APPEND("HOLLOWDEEP_CLANS 1 %u %u %u %u %u\n", data->season, data->day,
           data->count, data->members, data->invites);
    for (i = 0; i < data->count; i++) {
        const struct clan *clan = &data->clan[i];
        APPEND("%s %s %s %u %u\n", clan->tag, clan->leader, clan->successor, clan->points, clan->today);
    }
    for (i = 0; i < data->members; i++)
        APPEND("%u %s\n", data->member[i].clan, data->member[i].name);
    for (i = 0; i < data->invites; i++)
        APPEND("%u %s %lu\n", data->invite[i].clan, data->invite[i].name, data->invite[i].expiry);
#undef APPEND
    return hd_staff_write_data(CLAN_FILE, buffer, used);
}

static unsigned long refresh(struct clans *data)
{
    time_t now = time(NULL);
    struct tm utc;
    unsigned season, day, i, kept = 0;
    if (now <= 0 || (unsigned long)now > XP_LIMIT || !gmtime_r(&now, &utc)) return 0;
    season = (unsigned)(utc.tm_year + 1900) * 100 + (unsigned)utc.tm_mon + 1;
    day = (unsigned)(now / 86400);
    if (day < data->day || season < data->season) return 0;
    for (i = 0; i < data->count; i++) {
        if (data->season != season) data->clan[i].points = 0;
        if (data->day != day) data->clan[i].today = 0;
    }
    data->season = season;
    data->day = day;
    for (i = 0; i < data->invites; i++)
        if (data->invite[i].expiry > (unsigned long)now)
            data->invite[kept++] = data->invite[i];
    data->invites = kept;
    return (unsigned long)now;
}

static void join_clan(struct clans *data, unsigned clan, const char *name)
{
    unsigned i, kept = 0;
    struct member *member = &data->member[data->members++];
    member->clan = clan;
    strcpy(member->name, name);
    for (i = 0; i < data->invites; i++)
        if (strcmp(data->invite[i].name, name)) data->invite[kept++] = data->invite[i];
    data->invites = kept;
}

static void remove_member(struct clans *data, int index)
{
    struct member *member = &data->member[index];
    struct clan *clan = &data->clan[member->clan];
    if (!strcmp(clan->successor, member->name)) strcpy(clan->successor, "-");
    *member = data->member[--data->members];
}

static void disband_clan(struct clans *data, unsigned clan)
{
    unsigned i, kept = 0;
    for (i = 0; i < data->invites; i++) if (data->invite[i].clan != clan) {
        if (data->invite[i].clan > clan) data->invite[i].clan--;
        data->invite[kept++] = data->invite[i];
    }
    data->invites = kept;
    for (i = 0; i < data->members; i++) if (data->member[i].clan > clan) data->member[i].clan--;
    for (i = clan + 1; i < data->count; i++) data->clan[i - 1] = data->clan[i];
    memset(&data->clan[--data->count], 0, sizeof(data->clan[0]));
}

static int clan_rank(const struct clans *data, unsigned clan)
{
    const struct clan *entry = &data->clan[clan];
    unsigned i;
    int rank = 1;
    if (!entry->points) return 0;
    for (i = 0; i < data->count; i++)
        if (data->clan[i].points > entry->points || (data->clan[i].points == entry->points &&
            strcmp(data->clan[i].tag, entry->tag) < 0)) rank++;
    return rank;
}

static void display_rankings(creature *player, const struct clans *data)
{
    static const char *banner[] = {"Gold Banner (+3%)", "Silver Banner (+2%)", "Bronze Banner (+1%)"};
    int order[MAX_CLANS], rank;
    unsigned i, count = 0;
    for (i = 0; i < data->count; i++)
        if ((rank = clan_rank(data, i)) > 0) { order[rank - 1] = (int)i; count++; }
    print(player->fd, "CLAN RANKINGS (%04u-%02u UTC)\n", data->season / 100, data->season % 100);
    if (!count) print(player->fd, "No clan has scored this month.\n");
    for (i = 0; i < count; i++)
        print(player->fd, "%u. %s - %u points%s%s\n", i + 1, data->clan[order[i]].tag,
              data->clan[order[i]].points, i < 3 ? " - " : "", i < 3 ? banner[i] : "");
}

static int saved(creature *player, const char *name)
{
    char canonical[NAME_BYTES];
    if (hd_staff_saved_name(name, canonical) && !strcmp(canonical, player->name)) return 1;
    print(player->fd, "Save your character before founding or joining a clan.\n");
    return 0;
}

static int clan_chat(creature *player, const struct clans *data, unsigned clan, const char *text)
{
    const char *cursor = text;
    char lead[25], verb[25];
    int skipped = 0;
    unsigned i;
    creature *recipient;
    if (sscanf(text, "%24s %24s%n", lead, verb, &skipped) != 2 || !skipped) return 0;
    cursor += skipped;
    while (*cursor == ' ') cursor++;
    text = cursor;
    if (!*text || strlen(text) > 160) return 0;
    for (; *cursor; cursor++) if ((unsigned char)*cursor < 32 || (unsigned char)*cursor > 126) return 0;
    if (!hd_staff_can_chat(player)) return 1;
    for (i = 0; i < data->members; i++) {
        if (data->member[i].clan != clan) continue;
        recipient = find_who((char *)data->member[i].name);
        if (!recipient || recipient->fd < 0 || (recipient != player && F_ISSET(recipient, PIGNOR))) continue;
        print(recipient->fd, "[Clan %s] %s: %s\n", data->clan[clan].tag, player->name, text);
    }
    return 1;
}

int hclan(creature *player, cmd *command)
{
    struct clans data;
    struct clan *clan;
    char verb[25], action[25], arg[25], extra, canonical[NAME_BYTES];
    const char *notice = NULL;
    int words, id, target, member, leader;
    unsigned i;
    unsigned long now;
    if (strnlen(command->fullstr, sizeof(command->fullstr)) == sizeof(command->fullstr)) return 0;
    words = sscanf(command->fullstr, "%24s %24s %24s %c", verb, action, arg, &extra);
    if (!load_clans(&data) || !(now = refresh(&data))) {
        print(player->fd, "Clan data is unavailable; no change was made.\n"); return 0;
    }
    member = member_index(&data, player->name);
    id = member < 0 ? -1 : (int)data.member[member].clan;
    clan = id < 0 ? NULL : &data.clan[id];
    leader = clan && !strcmp(clan->leader, player->name);

    if (words == 2 && !strcmp(action, "rankings")) { display_rankings(player, &data); return 0; }
    if (words == 1 || (words == 2 && (!strcmp(action, "status") || !strcmp(action, "roster")))) {
        if (!clan) {
            print(player->fd, "You are not in a clan. See help hclan.\n");
            for (i = 0; i < data.invites; i++) if (!strcmp(data.invite[i].name, player->name))
                print(player->fd, "Invitation: hclan accept %s\n", data.clan[data.invite[i].clan].tag);
        } else {
            print(player->fd, "CLAN %s | Leader %s | %u/%d points today | %u this month\n",
                  clan->tag, clan->leader, clan->today, DAILY_POINTS, clan->points);
            for (i = 0; i < data.members; i++) if (data.member[i].clan == (unsigned)id)
                print(player->fd, "  %s%s\n", data.member[i].name,
                      !strcmp(clan->leader, data.member[i].name) ? " (Leader)" : "");
            if (!strcmp(clan->successor, player->name))
                print(player->fd, "Leadership offered. Accept with hclan lead %s.\n", clan->tag);
        }
        return 0;
    }
    if (!playable(player)) { print(player->fd, "Player clans are for adventurers.\n"); return 0; }
    if (words == 3 && !strcmp(action, "found")) {
        if (clan || player->level < 5 || !valid_tag(arg) || clan_by_tag(&data, arg) >= 0 ||
            data.count >= MAX_CLANS || data.members >= MAX_MEMBERS) {
            print(player->fd, "Founding requires level 5, no clan, space, and an unused 3-16 character lowercase tag.\n");
            return 0;
        }
        if (!saved(player, player->name)) return 0;
        clan = &data.clan[data.count];
        strcpy(clan->tag, arg); strcpy(clan->leader, player->name); strcpy(clan->successor, "-");
        join_clan(&data, data.count++, player->name);
        notice = "Clan founded.";
    } else if (words == 3 && !strcmp(action, "accept")) {
        target = clan_by_tag(&data, arg);
        if (clan || target < 0 || invitation_index(&data, target, player->name) < 0 ||
            data.members >= MAX_MEMBERS || roster_size(&data, target) >= MAX_ROSTER) {
            print(player->fd, "You need an unexpired invitation, an open roster spot, and no current clan.\n");
            return 0;
        }
        if (!saved(player, player->name)) return 0;
        join_clan(&data, target, player->name);
        notice = "You joined the clan.";
    } else if (!clan) {
        print(player->fd, "You need to join a clan first. See help hclan.\n"); return 0;
    } else if (words >= 2 && !strcmp(action, "say")) {
        if (!clan_chat(player, &data, id, command->fullstr))
            print(player->fd, "Use hclan say <1-160 printable characters>.\n");
        return 0;
    } else if (words == 3 && leader && !strcmp(action, "disband") && !strcmp(arg, "confirm") &&
               roster_size(&data, id) == 1) {
        remove_member(&data, member);
        disband_clan(&data, id);
        notice = "Clan disbanded and its ranking score forfeited.";
    } else if (words == 2 && !strcmp(action, "leave")) {
        if (leader) { print(player->fd, "Offer leadership before leaving, or use hclan disband confirm if you are the only member.\n"); return 0; }
        remove_member(&data, member);
        notice = "You left the clan.";
    } else if (words == 3 && !strcmp(action, "lead") && !strcmp(arg, clan->tag) &&
               !strcmp(clan->successor, player->name)) {
        strcpy(clan->leader, player->name); strcpy(clan->successor, "-");
        notice = "You accepted clan leadership.";
    } else if (words == 3 && leader && !strcmp(action, "invite")) {
        if (!hd_staff_saved_name(arg, canonical) || member_clan(&data, canonical) >= 0 ||
            roster_size(&data, id) >= MAX_ROSTER || now > XP_LIMIT - INVITE_SECONDS) {
            print(player->fd, "Invite a saved adventurer with no clan when your roster has space.\n");
            return 0;
        }
        target = invitation_index(&data, id, canonical);
        if (target < 0) {
            if (data.invites >= MAX_INVITES) { print(player->fd, "No invitation space is available.\n"); return 0; }
            target = (int)data.invites++;
        }
        data.invite[target].clan = id;
        data.invite[target].expiry = now + INVITE_SECONDS;
        strcpy(data.invite[target].name, canonical);
        notice = "Invitation saved for 48 hours. The recipient can view it with hclan.";
    } else if (words == 3 && leader && (!strcmp(action, "kick") || !strcmp(action, "transfer")) &&
               hd_staff_saved_name(arg, canonical) && strcmp(canonical, player->name) &&
               member_clan(&data, canonical) == id) {
        if (!strcmp(action, "kick")) {
            remove_member(&data, member_index(&data, canonical));
            notice = "Clan member removed.";
        } else {
            strcpy(clan->successor, canonical);
            notice = "Leadership offered. The member must accept with hclan lead.";
        }
    } else {
        print(player->fd, "See help hclan for clan commands and permissions.\n"); return 0;
    }
    print(player->fd, "%s\n", save_clans(&data) ? notice : "Clan change could not be saved.");
    return 0;
}

static creature *leader_of(creature *player)
{
    return playable(player->following) ? player->following : player;
}

int hparty(creature *player, cmd *command)
{
    creature *leader = leader_of(player);
    char verb[25], extra;
    if (strnlen(command->fullstr, sizeof(command->fullstr)) != sizeof(command->fullstr) &&
        sscanf(command->fullstr, "%24s %c", verb, &extra) == 1) {
        print(player->fd, "PARTY LEADER: %s\n", leader->name);
        print(player->fd, "Monster XP bonus: 2 contributors +5%%, 3 +10%%, 4 or more +15%%.\n");
        print(player->fd, "Use follow <player>. Each contributor must be in the monster's room and earn XP.\n");
        print(player->fd, "Two clanmates earning XP together can score one clan point per monster.\n");
    } else print(player->fd, "Use hparty or see help hparty.\n");
    return 0;
}

long hd_party_base_xp(creature *monster, etag *enemy)
{
    long long award;
    if (monster->experience <= 0 || enemy->damage <= 0) return 0;
    award = (long long)monster->experience * enemy->damage / MAX(monster->hpmax, 1);
    return award < monster->experience ? (long)award : monster->experience;
}

static void clan_kill_rewards(struct hd_party_rewards *party)
{
    struct clans data;
    int i, j, clan, rank, members[PMAX], ranks[MAX_CLANS], changed = 0;
    unsigned char scored[MAX_CLANS] = {0};
    if (party->count < 2 || !load_clans(&data) || !data.count || !refresh(&data)) return;
    for (i = 0; i < (int)data.count; i++) ranks[i] = clan_rank(&data, i);
    for (i = 0; i < party->count; i++) members[i] = member_clan(&data, party->players[i]->name);
    for (i = 0; i < party->count; i++) {
        clan = members[i];
        if (clan < 0) continue;
        for (j = 0; j < party->count; j++)
            if (j != i && members[j] == clan && party->leaders[i] == party->leaders[j]) {
                rank = ranks[clan];
                if (rank > 0 && rank <= 3) party->percent[i] += (unsigned char)(4 - rank);
                if (!scored[clan] && data.clan[clan].today < DAILY_POINTS) {
                    scored[clan] = 1;
                    data.clan[clan].today++;
                    data.clan[clan].points++;
                    changed = 1;
                }
                break;
            }
    }
    if (changed) (void)save_clans(&data);
}

void hd_party_begin(creature *monster, struct hd_party_rewards *party)
{
    creature *player, *leader;
    etag *enemy;
    int i, j, count;
    party->count = 0;
    if (!monster->parent_rom || monster->experience <= 0 ||
        F_ISSET(monster, MTRADE) || F_ISSET(monster, MDMFOL)) return;
    for (enemy = monster->first_enm; enemy && party->count < PMAX; enemy = enemy->next_tag) {
        player = find_who(enemy->enemy);
        if (!playable(player) || player->parent_rom != monster->parent_rom ||
            player->hpcur <= 0 || !hd_party_base_xp(monster, enemy)) continue;
        leader = leader_of(player);
        for (i = 0; i < party->count; i++) if (party->players[i] == player) break;
        if (i < party->count) continue;
        party->players[i] = player;
        party->leaders[i] = leader;
        party->count++;
    }
    for (i = 0; i < party->count; i++) {
        count = 0;
        for (j = 0; j < party->count; j++) if (party->leaders[i] == party->leaders[j]) count++;
        party->percent[i] = count > 3 ? 15 : (count - 1) * 5;
    }
    clan_kill_rewards(party);
}

long hd_party_xp(const struct hd_party_rewards *party, creature *player, long base, long event)
{
    long long total, limit;
    int i;
    for (i = 0; i < party->count; i++) if (party->players[i] == player) break;
    if (i == party->count || !party->percent[i] || base <= 0 || player->experience < 0) return event;
    total = event + (long long)base * party->percent[i] / 100;
    limit = MIN((long long)base * 20, (long long)XP_LIMIT - player->experience);
    return (long)MIN(total, limit);
}
