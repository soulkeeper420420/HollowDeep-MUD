/* Player clans and contribution-based monster rewards on native follow groups. */
#include "mstruct.h"
#include "hollowdeep_staff.h"
#include "hollowdeep_social.h"
#include "hollowdeep_bonus.h"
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
#define MAX_DEED_HOLDERS 512
#define DAILY_POINTS 20
#define INVITE_SECONDS (48UL * 3600)
#define XP_LIMIT 2147483647L
#define CLAN_FILE "clans.db"
#define NAME_BYTES 20
#define TAG_BYTES 17
#define HALL_NOTICE_BYTES 121
#ifdef HD_CLAN_EXPEDITIONS
#define WARDENS_RENOWN 3U
#define WARDENS_BASE_XP_PERCENT 10
#include "hd_home_store.h"
#define VAULT_HISTORY 6
#define VAULT_CAP 10000000UL

struct vault_entry {
    char actor[NAME_BYTES];
    long delta;
    unsigned long balance, time;
    unsigned kind;
};
struct vault_pending { char actor[NAME_BYTES]; unsigned clan; long delta; unsigned long serial, time; };
#endif

struct clan {
    char tag[TAG_BYTES], leader[NAME_BYTES], successor[NAME_BYTES];
    unsigned points, today;
    unsigned hall_plot;
    char hall_notice[HALL_NOTICE_BYTES];
#ifdef HD_CLAN_EXPEDITIONS
    unsigned week, checkpoint, renown, activity_count;
    unsigned upgrades;
    unsigned long vault_gold;
    struct vault_entry activity[VAULT_HISTORY];
#endif
};
struct member { unsigned clan; char name[NAME_BYTES]; };
struct invitation { unsigned clan; char name[NAME_BYTES]; unsigned long expiry; };
struct deed_use { char name[NAME_BYTES]; unsigned long serial; };
struct clans {
    unsigned season, day, count, members, invites, deed_uses;
    struct clan clan[MAX_CLANS];
    struct member member[MAX_MEMBERS];
    struct invitation invite[MAX_INVITES];
    struct deed_use deed[MAX_DEED_HOLDERS];
#ifdef HD_CLAN_EXPEDITIONS
    struct vault_pending pending;
#endif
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

static int deed_index(const struct clans *data, const char *name)
{
    unsigned i;
    for (i = 0; i < data->deed_uses; i++) if (!strcmp(name, data->deed[i].name)) return (int)i;
    return -1;
}

/* Encode notice text as a single bounded token in the clan ledger. */
static int notice_decode(char text[HALL_NOTICE_BYTES], const char *encoded)
{
    static const char hex[] = "0123456789abcdef";
    size_t i, length = strlen(encoded);
    if (!strcmp(encoded, "-")) return 1;
    if (!length || length % 2 || length / 2 >= HALL_NOTICE_BYTES) return 0;
    for (i = 0; i < length; i += 2) {
        const char *high = strchr(hex, encoded[i]), *low = strchr(hex, encoded[i + 1]);
        int byte;
        if (!high || !low) return 0;
        byte = (int)(high - hex) * 16 + (int)(low - hex);
        if (byte < 32 || byte > 126) return 0;
        text[i / 2] = (char)byte;
    }
    return 1;
}

static void notice_encode(char encoded[2 * HALL_NOTICE_BYTES], const char *text)
{
    static const char hex[] = "0123456789abcdef";
    if (!*text) *encoded++ = '-';
    for (; *text; ++text) {
        unsigned byte = (unsigned char)*text;
        *encoded++ = hex[byte / 16];
        *encoded++ = hex[byte % 16];
    }
    *encoded = '\0';
}

#ifdef HD_CLAN_EXPEDITIONS
static int valid_transfer(long delta)
{
    return delta && delta >= -(long)VAULT_CAP && delta <= (long)VAULT_CAP;
}

/* Positive delta adds gold to the clan vault and removes it from the player. */
static int valid_vault_change(unsigned long balance, long delta)
{
    return valid_transfer(delta) && (long long)balance + delta >= 0 &&
        (long long)balance + delta <= (long long)VAULT_CAP;
}

enum { HALL_TRANSFER, HALL_WORKSHOP, HALL_SANCTUARY };
struct hall_amenity { const char *verb, *name; unsigned renown; long price; };
static const struct hall_amenity amenities[] = {
    {NULL, NULL, 0, 0},
    {"workshop", "Quartermaster Workshop", 5, 150000},
    {"sanctuary", "Warden's Sanctuary", 8, 300000}
};

static unsigned hall_bit(unsigned kind)
{
    return 1U << (kind - 1);
}

static int valid_clan_progress(const struct clan *clan, unsigned day)
{
    unsigned i;
    if (clan->week > (day + 3) / 7 + 1 || clan->checkpoint > 4 ||
        (clan->checkpoint && !clan->week) || clan->renown > clan->week ||
        clan->vault_gold > VAULT_CAP || clan->activity_count > VAULT_HISTORY ||
        (!clan->hall_plot && clan->week) ||
        (!clan->renown && (clan->vault_gold || clan->activity_count)) ||
        (clan->upgrades & ~3U) ||
        ((clan->upgrades & hall_bit(HALL_WORKSHOP)) && clan->renown < amenities[HALL_WORKSHOP].renown) ||
        ((clan->upgrades & hall_bit(HALL_SANCTUARY)) &&
         (!(clan->upgrades & hall_bit(HALL_WORKSHOP)) ||
          clan->renown < amenities[HALL_SANCTUARY].renown))) return 0;
    for (i = 0; i < clan->activity_count; i++) {
        const struct vault_entry *entry = &clan->activity[i];
        if (!valid_name(entry->actor) || !valid_transfer(entry->delta) ||
            entry->balance > VAULT_CAP || !entry->time || entry->time > XP_LIMIT ||
            entry->kind > HALL_SANCTUARY ||
            (entry->kind && (!(clan->upgrades & hall_bit(entry->kind)) ||
                             entry->delta != -amenities[entry->kind].price)) ||
            (i && (long long)clan->activity[i - 1].balance + entry->delta != (long long)entry->balance)) return 0;
    }
    return !clan->activity_count || clan->activity[clan->activity_count - 1].balance == clan->vault_gold;
}
#endif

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
            clan->today > clan->points || roster_size(data, i) > MAX_ROSTER ||
            clan->hall_plot > HD_CLAN_HALL_PLOTS || (!clan->hall_plot && *clan->hall_notice)) return 0;
#ifdef HD_CLAN_EXPEDITIONS
        if (!valid_clan_progress(clan, data->day)) return 0;
#endif
        for (j = 0; clan->hall_plot && j < i; j++)
            if (data->clan[j].hall_plot == clan->hall_plot) return 0;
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
    for (i = 0; i < data->deed_uses; i++)
        if (!valid_name(data->deed[i].name) || !data->deed[i].serial ||
            data->deed[i].serial > HD_CLAN_DEED_LIMIT ||
            deed_index(data, data->deed[i].name) != (int)i) return 0;
#ifdef HD_CLAN_EXPEDITIONS
    if (*data->pending.actor && (!valid_name(data->pending.actor) ||
        data->pending.clan >= data->count || !data->clan[data->pending.clan].renown ||
        member_clan(data, data->pending.actor) != (int)data->pending.clan ||
        data->pending.serial >= HD_CLAN_VAULT_LIMIT || !data->pending.time ||
        data->pending.time > XP_LIMIT ||
        !valid_vault_change(data->clan[data->pending.clan].vault_gold, data->pending.delta))) return 0;
#endif
    return 1;
}

static int load_clans(struct clans *data)
{
    int fd, ok = 0;
    FILE *file;
    unsigned i, version, max_version = 3;
#ifdef HD_CLAN_EXPEDITIONS
    max_version = 5;
#endif
    char extra, magic[24];
    memset(data, 0, sizeof(*data));
    fd = hd_staff_open_data(CLAN_FILE);
    if (fd < 0) return fd == -1;
    if (!(file = fdopen(fd, "r"))) { close(fd); return 0; }
    if (fscanf(file, "%23s %u %u %u %u %u %u", magic, &version, &data->season,
               &data->day, &data->count, &data->members, &data->invites) != 7 ||
        strcmp(magic, "HOLLOWDEEP_CLANS") || (version < 1 || version > max_version) || data->count > MAX_CLANS ||
        data->members > MAX_MEMBERS || data->invites > MAX_INVITES ||
        data->season < 197001 || data->season > 203801 || data->season % 100 < 1 ||
        data->season % 100 > 12 || data->day > XP_LIMIT / 86400) goto finish;
    if (version >= 2 && (fscanf(file, "%u", &data->deed_uses) != 1 ||
                        data->deed_uses > MAX_DEED_HOLDERS)) goto finish;
    for (i = 0; i < data->count; i++) {
        struct clan *clan = &data->clan[i];
        if (fscanf(file, "%16s %19s %19s %u %u", clan->tag, clan->leader, clan->successor,
                   &clan->points, &clan->today) != 5) goto finish;
        if (version >= 3) {
            char encoded[2 * HALL_NOTICE_BYTES];
            if (fscanf(file, "%u %240s", &clan->hall_plot, encoded) != 2 ||
                !notice_decode(clan->hall_notice, encoded)) goto finish;
        }
    }
    for (i = 0; i < data->members; i++)
        if (fscanf(file, "%u %19s", &data->member[i].clan, data->member[i].name) != 2) goto finish;
    for (i = 0; i < data->invites; i++)
        if (fscanf(file, "%u %19s %lu", &data->invite[i].clan, data->invite[i].name,
                   &data->invite[i].expiry) != 3) goto finish;
    for (i = 0; i < data->deed_uses; i++)
        if (fscanf(file, "%19s %lu", data->deed[i].name, &data->deed[i].serial) != 2) goto finish;
#ifdef HD_CLAN_EXPEDITIONS
    if (version >= 4) {
        char pending[NAME_BYTES];
        for (i = 0; i < data->count; i++) {
            unsigned j;
            struct clan *clan = &data->clan[i];
            if (fscanf(file, "%u %u %u %lu %u", &clan->week, &clan->checkpoint,
                       &clan->renown, &clan->vault_gold, &clan->activity_count) != 5 ||
                clan->activity_count > VAULT_HISTORY) goto finish;
            if (version >= 5 && fscanf(file, "%u", &clan->upgrades) != 1) goto finish;
            for (j = 0; j < clan->activity_count; j++) {
                struct vault_entry *entry = &clan->activity[j];
                if (fscanf(file, "%19s %ld %lu %lu", entry->actor, &entry->delta,
                           &entry->balance, &entry->time) != 4) goto finish;
                if (version >= 5 && fscanf(file, "%u", &entry->kind) != 1) goto finish;
            }
        }
        if (fscanf(file, "%19s", pending) != 1) goto finish;
        if (strcmp(pending, "-")) {
            strcpy(data->pending.actor, pending);
            if (fscanf(file, "%u %ld %lu %lu", &data->pending.clan, &data->pending.delta,
                       &data->pending.serial, &data->pending.time) != 4) goto finish;
        }
    }
#endif
    ok = fscanf(file, " %c", &extra) == EOF && !ferror(file) && valid_ledger(data);
finish:
    return fclose(file) == 0 && ok;
}

static int save_clans(const struct clans *data)
{
    /* All bounded records fit well below the shared sidecar limit. */
    char buffer[HD_CLAN_LEDGER_BYTES];
    unsigned i, version = 2;
    size_t used = 0;
    int size;
#define APPEND(...) do { \
    size = snprintf(buffer + used, sizeof(buffer) - used, __VA_ARGS__); \
    if (size < 0 || (size_t)size >= sizeof(buffer) - used) return 0; \
    used += (size_t)size; \
} while (0)
    if (!valid_ledger(data)) return 0;
    for (i = 0; i < data->count; i++) if (data->clan[i].hall_plot) version = 3;
#ifdef HD_CLAN_EXPEDITIONS
    for (i = 0; i < data->count; i++) if (data->clan[i].week) version = 4;
    for (i = 0; i < data->count; i++) if (data->clan[i].upgrades) version = 5;
#endif
    APPEND("HOLLOWDEEP_CLANS %u %u %u %u %u %u %u\n", version, data->season, data->day,
           data->count, data->members, data->invites, data->deed_uses);
    for (i = 0; i < data->count; i++) {
        const struct clan *clan = &data->clan[i];
        APPEND("%s %s %s %u %u", clan->tag, clan->leader, clan->successor, clan->points, clan->today);
        if (version >= 3) {
            char encoded[2 * HALL_NOTICE_BYTES];
            notice_encode(encoded, clan->hall_notice);
            APPEND(" %u %s", clan->hall_plot, encoded);
        }
        APPEND("\n");
    }
    for (i = 0; i < data->members; i++)
        APPEND("%u %s\n", data->member[i].clan, data->member[i].name);
    for (i = 0; i < data->invites; i++)
        APPEND("%u %s %lu\n", data->invite[i].clan, data->invite[i].name, data->invite[i].expiry);
    for (i = 0; i < data->deed_uses; i++) APPEND("%s %lu\n", data->deed[i].name, data->deed[i].serial);
#ifdef HD_CLAN_EXPEDITIONS
    if (version >= 4) {
        for (i = 0; i < data->count; i++) {
            unsigned j;
            const struct clan *clan = &data->clan[i];
            APPEND("%u %u %u %lu %u", clan->week, clan->checkpoint, clan->renown,
                   clan->vault_gold, clan->activity_count);
            if (version >= 5) APPEND(" %u", clan->upgrades);
            APPEND("\n");
            for (j = 0; j < clan->activity_count; j++) {
                const struct vault_entry *entry = &clan->activity[j];
                APPEND("%s %ld %lu %lu", entry->actor, entry->delta, entry->balance, entry->time);
                if (version >= 5) APPEND(" %u", entry->kind);
                APPEND("\n");
            }
        }
        if (*data->pending.actor) APPEND("%s %u %ld %lu %lu\n", data->pending.actor,
            data->pending.clan, data->pending.delta, data->pending.serial, data->pending.time);
        else APPEND("-\n");
    }
#endif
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
    static const char *banner[] = {"Gold Banner (+15% base XP)", "Silver Banner (+10% base monster gold)", "Bronze Banner (+3 HP after a kill)"};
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

static int active_deed(creature *player, const struct clans *data, unsigned long *serial,
                       unsigned long *spent)
{
#ifdef HD_CLAN_NATIVE_DEEDS
    int index = deed_index(data, player->name);
    *spent = index < 0 ? 0 : data->deed[index].serial;
    return hd_clan_deed_read(player->name, serial);
#else
    (void)player; (void)data; (void)serial; (void)spent;
    return 0;
#endif
}

static void buy_deed(creature *player, const struct clans *data, int buy)
{
    unsigned long serial, spent;
    if (player->level < 5 || member_clan(data, player->name) >= 0) {
        print(player->fd, "Clan deeds require a saved level 5 adventurer with no clan.\n"); return;
    }
    if (!saved(player, player->name)) return;
    if (!active_deed(player, data, &serial, &spent)) {
        print(player->fd, "Clan deed storage is unavailable.\n"); return;
    }
    if (serial > spent) {
        print(player->fd, "You already hold a Clan Deed. Use hclan found <tag>.\n"); return;
    }
    if (!buy) {
        print(player->fd, "Clan Deed: 100,000 gold. Use hclan deed buy.\n"); return;
    }
    if (player->gold < HD_CLAN_DEED_PRICE) {
        print(player->fd, "You need 100,000 gold to buy a Clan Deed.\n"); return;
    }
#ifdef HD_CLAN_NATIVE_DEEDS
    if (spent >= HD_CLAN_DEED_LIMIT || (deed_index(data, player->name) < 0 && data->deed_uses >= MAX_DEED_HOLDERS)) {
        print(player->fd, "Clan deed capacity is unavailable.\n"); return;
    }
    if (hd_clan_deed_purchase(player, serial, spent + 1) == 1)
        print(player->fd, "Clan Deed purchased for 100,000 gold. Use hclan found <tag>.\n");
    else
        print(player->fd, "Clan deed purchase could not be confirmed. Check hclan deed before retrying.\n");
#endif
}

static int redeem_deed(creature *player, struct clans *data)
{
    unsigned long serial, spent;
    int index = deed_index(data, player->name);
    if (!active_deed(player, data, &serial, &spent)) {
        print(player->fd, "Clan deed storage is unavailable.\n"); return 0;
    }
    if (!serial || serial <= spent) {
        print(player->fd, "You need an unused Clan Deed. Use hclan deed buy.\n"); return 0;
    }
    if (index < 0) {
        if (data->deed_uses >= MAX_DEED_HOLDERS) {
            print(player->fd, "Clan deed capacity is unavailable.\n"); return 0;
        }
        index = (int)data->deed_uses++;
        strcpy(data->deed[index].name, player->name);
    }
    data->deed[index].serial = serial;
    return 1;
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

#ifdef HD_CLAN_HALLS
int hd_clan_hall_room(int number)
{
    return number >= HD_CLAN_HALL_FIRST && number < HD_CLAN_HALL_END;
}

static int hall_entry(unsigned plot)
{
    return HD_CLAN_HALL_FIRST + (int)(plot - 1) * HD_CLAN_HALL_WINGS;
}

int hd_clan_hall_member(const creature *player, int number)
{
    struct clans data;
    int clan;
    if (!playable(player) || !hd_clan_hall_room(number) || !load_clans(&data)) return 0;
    clan = member_clan(&data, player->name);
    return clan >= 0 && data.clan[clan].hall_plot ==
        (unsigned)((number - HD_CLAN_HALL_FIRST) / HD_CLAN_HALL_WINGS + 1);
}

#ifdef HD_CLAN_EXPEDITIONS
static creature *leader_of(creature *player);

static int expedition_partner(creature *player, const struct clans *data, unsigned clan, int grouped)
{
    unsigned i;
    for (i = 0; i < data->members; i++) {
        creature *partner;
        char name[NAME_BYTES];
        const struct member *member = &data->member[i];
        if (member->clan != clan || !strcmp(member->name, player->name)) continue;
        strcpy(name, member->name);
        partner = find_who(name);
        if (playable(partner) && !strcmp(partner->name, member->name) &&
            partner->hpcur > 0 && partner->parent_rom == player->parent_rom &&
            partner->rom_num == player->rom_num && (!grouped || leader_of(player) == leader_of(partner))) return 1;
    }
    return 0;
}
#endif

#ifdef HD_CLAN_EXPEDITIONS
static void vault_record(struct clan *clan, const char *actor, long delta,
                         unsigned long now, unsigned kind)
{
    struct vault_entry *entry;
    if (clan->activity_count == VAULT_HISTORY) {
        memmove(clan->activity, clan->activity + 1, (VAULT_HISTORY - 1) * sizeof(*entry));
        clan->activity_count--;
    }
    clan->vault_gold = (unsigned long)((long long)clan->vault_gold + delta);
    entry = &clan->activity[clan->activity_count++];
    strcpy(entry->actor, actor);
    entry->delta = delta;
    entry->balance = clan->vault_gold;
    entry->time = now;
    entry->kind = kind;
}

/* A vault intent is durable before changing a player's gold. After restart,
 * the next clan command settles it exactly once using the player receipt. */
static int settle_vault(struct clans *data)
{
    struct vault_pending *pending = &data->pending;
    unsigned long serial;
    struct clan *clan;
    if (!*pending->actor) return 1;
    if (!hd_clan_vault_receipt(pending->actor, &serial) ||
        (serial != pending->serial && serial != pending->serial + 1)) return 0;
    if (serial == pending->serial + 1) {
        clan = &data->clan[pending->clan];
        vault_record(clan, pending->actor, pending->delta, pending->time, HALL_TRANSFER);
    }
    memset(pending, 0, sizeof(*pending));
    return save_clans(data) && hd_staff_sync_data();
}

static long vault_amount(const char *text)
{
    unsigned long amount = 0;
    if (!*text) return 0;
    for (; *text; text++) {
        if (*text < '0' || *text > '9') return 0;
        amount = 10 * amount + (unsigned)(*text - '0');
        if (amount > VAULT_CAP) return 0;
    }
    return (long)amount;
}

static int clan_vault(creature *player, struct clans *data, struct clan *clan,
                      int leader, unsigned long now, const char *tail)
{
    char action[25], amount[25], extra;
    int words = sscanf(tail, "%24s %24s %c", action, amount, &extra), i, result;
    long value, delta;
    unsigned long serial;
    if (!clan->hall_plot || !player->parent_rom ||
        player->rom_num != hall_entry(clan->hall_plot) + 1 ||
        player->parent_rom->rom_num != player->rom_num) {
        print(player->fd, "Use the guild vault in your hall's commons.\n"); return 0;
    }
    if (!clan->renown) {
        print(player->fd, "Complete Oceancrest's Lantern Watch expedition to unlock the guild vault.\n"); return 0;
    }
    if (words == EOF || (words == 1 && !strcmp(action, "status"))) {
        print(player->fd, "GUILD VAULT | %lu gold | Renown %u\n", clan->vault_gold, clan->renown);
        print(player->fd, "hclan vault deposit <gold> | withdraw <gold> (leader) | history\n");
        return 0;
    }
    if (words == 1 && !strcmp(action, "history")) {
        print(player->fd, "GUILD VAULT HISTORY (newest first)\n");
        for (i = (int)clan->activity_count - 1; i >= 0; i--) {
            const struct vault_entry *entry = &clan->activity[i];
            char date[24];
            time_t stamp = (time_t)entry->time;
            struct tm utc;
            if (!gmtime_r(&stamp, &utc) || !strftime(date, sizeof date, "%Y-%m-%d %H:%M UTC", &utc))
                strcpy(date, "Unknown date");
            if (entry->kind)
                print(player->fd, "%s: %s bought %s for %ld gold (%lu balance)\n",
                      date, entry->actor, amenities[entry->kind].name, -entry->delta, entry->balance);
            else
                print(player->fd, "%s: %s %+ld gold (%lu balance)\n", date, entry->actor, entry->delta, entry->balance);
        }
        if (!clan->activity_count) print(player->fd, "No transfers recorded.\n");
        return 0;
    }
    if (words != 2 || (strcmp(action, "deposit") && strcmp(action, "withdraw")) ||
        !(value = vault_amount(amount))) {
        print(player->fd, "Use hclan vault deposit <gold>, withdraw <gold> or history.\n"); return 0;
    }
    if (action[0] == 'w' && !leader) {
        print(player->fd, "Only the current clan leader can withdraw gold.\n"); return 0;
    }
    delta = action[0] == 'd' ? value : -value;
    if (player->hpcur <= 0 || player->gold < 0 || !valid_vault_change(clan->vault_gold, delta) ||
        (long long)player->gold - delta < 0 || (long long)player->gold - delta > (long long)HD_CLAN_VAULT_LIMIT) {
        print(player->fd, "Transfer exceeds available gold or the balance limit.\n"); return 0;
    }
    if (!hd_clan_vault_receipt(player->name, &serial) || serial >= HD_CLAN_VAULT_LIMIT) {
        print(player->fd, "Your saved vault receipt is unavailable.\n"); return 0;
    }
    data->pending.clan = (unsigned)(clan - data->clan);
    data->pending.serial = serial;
    data->pending.delta = delta;
    data->pending.time = now;
    strcpy(data->pending.actor, player->name);
    if (!save_clans(data) || !hd_staff_sync_data()) {
        print(player->fd, "Could not confirm the vault intent. No carried gold was moved.\n"); return 0;
    }
    result = hd_clan_vault_gold(player, serial, -delta);
    if (result == HD_HOME_UNCERTAIN || result == HD_HOME_CONFLICT) return hd_clan_vault_reload(player);
    if (!settle_vault(data)) {
        print(player->fd, "Vault settlement is pending. Check the history before retrying.\n"); return 0;
    }
    if (result != HD_HOME_OK) {
        print(player->fd, "Transfer could not be saved. Your carried gold is unchanged.\n"); return 0;
    }
    print(player->fd, "Transfer recorded. Guild vault balance: %lu gold.\n", clan->vault_gold);
    return 0;
}

static int clan_expedition(creature *player, struct clans *data, struct clan *clan,
                           int leader, const char *action)
{
    static const int survey_rooms[] = {758, 760, 759};
    static const char *const checkpoints[] = {
        "the southeast rim of Oceancrest Circle",
        "the southern rim of Oceancrest Circle",
        "the southwest rim of Oceancrest Circle"
    };
    unsigned week = (data->day + 3) / 7 + 1;
    unsigned step = clan->week == week ? clan->checkpoint : 0;
    int meeting, required;
    if (!clan->hall_plot) {
        print(player->fd, "Claim an Oceancrest hall to start Lantern Watch.\n"); return 0;
    }
    meeting = hall_entry(clan->hall_plot) + 2;
    if (!*action || !strcmp(action, "status")) {
        print(player->fd, "LANTERN WATCH | Clan renown: %u\n", clan->renown);
        if (step && step <= 3) print(player->fd, "Survey %s with a clanmate.\n", checkpoints[step - 1]);
        else if (step == 4) print(player->fd, "Stop following, then meet a clanmate in your hall's meeting room to report.\n");
        else if (clan->week == week) print(player->fd, "Completed this week. Resets Monday at 00:00 UTC.\n");
        else print(player->fd, "Your clan leader can start the expedition in the hall's meeting room.\n");
        print(player->fd, "hclan expedition start | survey | report\n");
        return 0;
    }
    if (!strcmp(action, "start")) {
        if (!leader || !player->parent_rom || player->rom_num != meeting ||
            player->parent_rom->rom_num != meeting || player->hpcur <= 0 || clan->week == week) {
            print(player->fd, "The clan leader can start once per week in the hall's meeting room.\n"); return 0;
        }
        clan->week = week;
        clan->checkpoint = 1;
        print(player->fd, save_clans(data) ? "Lantern Watch started. Check hclan expedition for your first checkpoint.\n" :
              "The expedition could not be started.\n");
        return 0;
    }
    if (!step || (step == 4 ? strcmp(action, "report") : strcmp(action, "survey"))) {
        print(player->fd, "Check hclan expedition for your current objective.\n"); return 0;
    }
    required = step == 4 ? meeting : survey_rooms[step - 1];
    if (!player->parent_rom || player->parent_rom->rom_num != required || player->rom_num != required ||
        player->hpcur <= 0 || !expedition_partner(player, data, (unsigned)(clan - data->clan), step < 4)) {
        print(player->fd, step < 4 ? "Meet a living clanmate in your follow group at the current checkpoint.\n" :
                                    "Meet a living clanmate in your hall's meeting room.\n"); return 0;
    }
    if (step < 4) {
        clan->checkpoint++;
        print(player->fd, save_clans(data) ? "Checkpoint recorded. Check hclan expedition for your next objective.\n" :
              "The checkpoint could not be saved.\n");
        return 0;
    }
    clan->checkpoint = 0;
    clan->renown++;
    if (!save_clans(data)) {
        print(player->fd, "The expedition reward could not be saved.\n");
        return 0;
    }
    if (clan->renown == 1)
        print(player->fd, "Lantern Watch complete. Guild vault unlocked in the commons.\n");
    else if (clan->renown == WARDENS_RENOWN)
        print(player->fd, "Lantern Watch complete. Oceancrest Wardens milestone reached. War Table unlocked in the meeting room.\n");
    else
        print(player->fd, "Lantern Watch complete. Your clan earned 1 renown.\n");
    return 0;
}

static int clan_amenity_room(const creature *player, const struct clan *clan, int wing)
{
    return clan->hall_plot && player->parent_rom &&
        player->rom_num == hall_entry(clan->hall_plot) + wing &&
        player->parent_rom->rom_num == player->rom_num;
}

int hd_clan_workshop(const creature *player)
{
    struct clans data;
    int clan;
    if (!playable(player) || !player->parent_rom || !hd_clan_hall_room(player->rom_num) ||
        (player->rom_num - HD_CLAN_HALL_FIRST) % HD_CLAN_HALL_WINGS != 1 ||
        !load_clans(&data)) return 0;
    clan = member_clan(&data, player->name);
    return clan >= 0 && clan_amenity_room(player, &data.clan[clan], 1) &&
        (data.clan[clan].upgrades & hall_bit(HALL_WORKSHOP));
}

long hd_clan_repair_price(long standard_price)
{
    /* Split the calculation so even a native LONG_MAX price won't overflow. */
    if (standard_price <= 0) return standard_price;
    return standard_price - (standard_price / 100 * 15 + standard_price % 100 * 15 / 100);
}

static int clan_hall_buy(creature *player, struct clans *data, struct clan *clan,
                        int leader, const char *tail, unsigned long now)
{
    char name[16], confirmation[16], extra;
    unsigned kind;
    const struct hall_amenity *upgrade;
    int words = sscanf(tail, "%15s %15s %c", name, confirmation, &extra);
    for (kind = HALL_WORKSHOP; kind <= HALL_SANCTUARY; kind++)
        if (words > 0 && !strcmp(name, amenities[kind].verb)) break;
    if (kind > HALL_SANCTUARY || words > 2 || (words == 2 && strcmp(confirmation, "confirm"))) {
        print(player->fd, "Use hclan hall buy workshop or hclan hall buy sanctuary.\n");
        return 0;
    }
    upgrade = &amenities[kind];
    if (clan->upgrades & hall_bit(kind))
        print(player->fd, "%s is already built.\n", upgrade->name);
    else if (!leader || !clan_amenity_room(player, clan, 1) || player->hpcur <= 0)
        print(player->fd, "Only the clan leader can buy upgrades in the hall commons.\n");
    else if (clan->renown < upgrade->renown)
        print(player->fd, "%s requires %u clan renown.\n", upgrade->name, upgrade->renown);
    else if (kind == HALL_SANCTUARY && !(clan->upgrades & hall_bit(HALL_WORKSHOP)))
        print(player->fd, "Build the Quartermaster Workshop first.\n");
    else if (clan->vault_gold < (unsigned long)upgrade->price)
        print(player->fd, "%s needs %lu more gold in the vault.\n", upgrade->name,
              (unsigned long)upgrade->price - clan->vault_gold);
    else if (words == 1)
        print(player->fd, "%s costs %ld vault gold. Use hclan hall buy %s confirm.\n",
              upgrade->name, upgrade->price, upgrade->verb);
    else {
        clan->upgrades |= hall_bit(kind);
        vault_record(clan, player->name, -upgrade->price, now, kind);
        if (save_clans(data))
            print(player->fd, "%s built. Guild vault balance: %lu gold.\n", upgrade->name, clan->vault_gold);
        else
            print(player->fd, "Could not confirm the purchase. Check hall upgrades and vault history before retrying.\n");
    }
    return 0;
}

static int sanctuary_in_combat(const creature *player)
{
    ctag *occupant;
    etag *enemy;
    int group;
    if (player->first_enm) return 1;
    for (group = 0; group < 2; group++)
        for (occupant = group ? player->parent_rom->first_ply : player->parent_rom->first_mon;
             occupant; occupant = occupant->next_tag)
            for (enemy = occupant->crt->first_enm; enemy; enemy = enemy->next_tag)
                if (!strcmp(enemy->enemy, player->name)) return 1;
    return 0;
}

static int clan_hall_restore(creature *player, const struct clan *clan, unsigned long now)
{
    unsigned long wait = 0;
    int result;
    if (!(clan->upgrades & hall_bit(HALL_SANCTUARY))) {
        print(player->fd, "Your clan has not built the Warden's Sanctuary.\n"); return 0;
    }
    if (!clan_amenity_room(player, clan, 2)) {
        print(player->fd, "Use the Sanctuary in your guild hall's meeting room.\n"); return 0;
    }
    if (player->hpcur <= 0 || sanctuary_in_combat(player)) {
        print(player->fd, "Only living members out of combat can use the Sanctuary.\n"); return 0;
    }
    result = hd_clan_sanctuary_restore(player, now, &wait);
    if (result == HD_HOME_UNCERTAIN || result == HD_HOME_CONFLICT)
        return hd_clan_sanctuary_reload(player);
    if (result == HD_HOME_OK)
        print(player->fd, "The Sanctuary restores your HP, MP and Breath.\n");
    else if (wait)
        print(player->fd, "The Sanctuary will be ready for you in %lu seconds.\n", wait);
    else if (result == HD_HOME_NONE)
        print(player->fd, "Your HP, MP and Breath are already full.\n");
    else
        print(player->fd, "The Sanctuary could not safely save your recovery.\n");
    return 0;
}

static int clan_hall_upgrade(creature *player, const struct clan *clan, const char *action)
{
    int meeting;
    unsigned kind;
    if (!clan->hall_plot) {
        print(player->fd, "Claim an Oceancrest hall to unlock hall upgrades.\n");
        return 0;
    }
    if (!strcmp(action, "upgrades")) {
        print(player->fd, "GUILD HALL UPGRADES | Clan renown: %u\n", clan->renown);
        print(player->fd, "Guild Vault (1 renown): %s\n", clan->renown ? "unlocked" : "locked");
        print(player->fd, "War Table (%u renown, Oceancrest Wardens): %s\n", WARDENS_RENOWN,
              clan->renown >= WARDENS_RENOWN ? "unlocked" : "locked");
        print(player->fd, "Use hclan hall wartable in the meeting room to read the War Table.\n");
        for (kind = HALL_WORKSHOP; kind <= HALL_SANCTUARY; kind++) {
            const struct hall_amenity *upgrade = &amenities[kind];
            if (clan->upgrades & hall_bit(kind))
                print(player->fd, "%s: built.\n", upgrade->name);
            else
                print(player->fd, "%s: %u renown%s, %ld vault gold (%lu still needed).\n",
                      upgrade->name, upgrade->renown, kind == HALL_SANCTUARY ? " and Workshop" : "",
                      upgrade->price, clan->vault_gold < (unsigned long)upgrade->price ?
                      (unsigned long)upgrade->price - clan->vault_gold : 0UL);
        }
        print(player->fd, "Leaders in the commons can use hclan hall buy workshop or buy sanctuary.\n");
        print(player->fd, "Members can repair gear in the Workshop commons or use hclan hall restore in the Sanctuary meeting room.\n");
        return 0;
    }
    if (clan->renown < WARDENS_RENOWN) {
        print(player->fd, "War Table locked. Oceancrest Wardens requires %u clan renown (%u earned).\n",
              WARDENS_RENOWN, clan->renown);
        return 0;
    }
    meeting = hall_entry(clan->hall_plot) + 2;
    if (!player->parent_rom || player->rom_num != meeting || player->parent_rom->rom_num != meeting) {
        print(player->fd, "Read the War Table in your hall's meeting room.\n");
        return 0;
    }
    print(player->fd, "WAR TABLE | Oceancrest Wardens | Clan renown: %u\n", clan->renown);
    print(player->fd, "Earn +%d%% base kill XP when you and a clanmate both earn XP in the same party.\n",
          WARDENS_BASE_XP_PERCENT);
    print(player->fd, "The bonus is automatic. Normal party, event and ranking bonuses still apply.\n");
    print(player->fd, "Use hclan expedition to check the next Lantern Watch objective.\n");
    return 0;
}
#endif

static int clan_hall(creature *player, struct clans *data, struct clan *clan,
                     int leader, const char *action, const char *command, unsigned long now)
{
    const char *tail = command + strspn(command, " \t");
    unsigned i, plot;
    int inside;
    size_t length;
    for (i = 0; i < 3; i++) {
        tail += strcspn(tail, " \t");
        tail += strspn(tail, " \t");
    }
    if (!*action) {
        if (clan->hall_plot) print(player->fd, "Your Oceancrest hall is plot %u.\n", clan->hall_plot);
        else print(player->fd, "Your clan has no hall in Oceancrest.\n");
        print(player->fd, "Use hclan hall claim, enter, entry, commons, meeting, notice, post <text>, clear or leave.\n");
#ifdef HD_CLAN_EXPEDITIONS
        print(player->fd, "Use hclan expedition for Lantern Watch and hclan vault for the guild vault.\n");
        print(player->fd, "Use hclan hall upgrades to check hall milestones.\n");
#endif
        return 0;
    }
#ifdef HD_CLAN_EXPEDITIONS
    if (!strcmp(action, "buy")) return clan_hall_buy(player, data, clan, leader, tail, now);
    if (!*tail && !strcmp(action, "restore")) return clan_hall_restore(player, clan, now);
    if (!*tail && (!strcmp(action, "upgrades") || !strcmp(action, "wartable")))
        return clan_hall_upgrade(player, clan, action);
#else
    (void)now;
#endif
    if (!strcmp(action, "post")) {
        length = strlen(tail);
        for (i = 0; i < length; i++) if ((unsigned char)tail[i] < 32 || (unsigned char)tail[i] > 126) break;
        if (!length || length >= HALL_NOTICE_BYTES || i != length) {
            print(player->fd, "Use hclan hall post <1-120 printable characters>.\n"); return 0;
        }
    } else if (*tail) {
        print(player->fd, "Use hclan hall for commands.\n"); return 0;
    }
    if (!strcmp(action, "claim")) {
        if (!leader || clan->hall_plot || player->rom_num != HD_CLAN_HALL_REGISTRY) {
            print(player->fd, "An eligible clan leader may claim one plot at the Oceancrest Guild Registry.\n");
            return 0;
        }
        for (plot = 1; plot <= HD_CLAN_HALL_PLOTS; plot++) {
            for (i = 0; i < data->count && data->clan[i].hall_plot != plot; i++) {}
            if (i == data->count && hd_clan_hall_plot_ready(plot)) break;
        }
        if (plot > HD_CLAN_HALL_PLOTS) { print(player->fd, "No hall plot is currently available.\n"); return 0; }
        clan->hall_plot = plot;
        print(player->fd, save_clans(data) ? "Oceancrest hall claimed. Use hclan hall enter.\n" :
              "The hall claim could not be saved.\n");
        return 0;
    }
    if (!clan->hall_plot) { print(player->fd, "Your clan has no hall in Oceancrest.\n"); return 0; }
    inside = player->rom_num >= hall_entry(clan->hall_plot) &&
             player->rom_num < hall_entry(clan->hall_plot) + HD_CLAN_HALL_WINGS;
    if (!strcmp(action, "enter") && player->rom_num == HD_CLAN_HALL_REGISTRY)
        return hd_clan_hall_move(player, hall_entry(clan->hall_plot));
    if (inside) {
        if (!strcmp(action, "entry")) return hd_clan_hall_move(player, hall_entry(clan->hall_plot));
        if (!strcmp(action, "commons")) return hd_clan_hall_move(player, hall_entry(clan->hall_plot) + 1);
        if (!strcmp(action, "meeting")) return hd_clan_hall_move(player, hall_entry(clan->hall_plot) + 2);
        if (!strcmp(action, "leave")) return hd_clan_hall_move(player, HD_CLAN_HALL_REGISTRY);
        if (!strcmp(action, "notice")) {
            print(player->fd, "%s\n", *clan->hall_notice ? clan->hall_notice : "The clan noticeboard is empty.");
            return 0;
        }
        if (leader && (!strcmp(action, "post") || !strcmp(action, "clear"))) {
            if (!hd_staff_can_chat(player)) return 0;
            strcpy(clan->hall_notice, !strcmp(action, "post") ? tail : "");
            print(player->fd, save_clans(data) ? "Clan notice saved.\n" : "The clan notice could not be saved.\n");
            return 0;
        }
    }
    print(player->fd, "Enter from the Oceancrest Guild Registry. Hall commands require membership; only the leader can edit the notice.\n");
    return 0;
}
#endif

int hclan(creature *player, cmd *command)
{
    struct clans data;
    struct clan *clan;
    char verb[25], action[25], arg[25], extra, canonical[NAME_BYTES];
    const char *notice = NULL;
#ifdef HD_CLAN_HALLS
    creature *revoked = NULL;
#endif
    int words, id, target, member, leader;
    unsigned i;
    unsigned long now;
    if (strnlen(command->fullstr, sizeof(command->fullstr)) == sizeof(command->fullstr)) return 0;
    words = sscanf(command->fullstr, "%24s %24s %24s %c", verb, action, arg, &extra);
    if (!load_clans(&data) || !(now = refresh(&data))) {
        print(player->fd, "Clan data is unavailable; no change was made.\n"); return 0;
    }
#ifdef HD_CLAN_EXPEDITIONS
    if (*data.pending.actor && !settle_vault(&data)) {
        print(player->fd, "A guild vault transfer is awaiting recovery. Clan changes are paused.\n"); return 0;
    }
#endif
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
    if ((words == 2 || (words == 3 && !strcmp(arg, "buy"))) && !strcmp(action, "deed")) {
        buy_deed(player, &data, words == 3); return 0;
    }
    if (words == 3 && !strcmp(action, "found")) {
        if (clan || player->level < 5 || !valid_tag(arg) || clan_by_tag(&data, arg) >= 0 ||
            data.count >= MAX_CLANS || data.members >= MAX_MEMBERS) {
            print(player->fd, "Founding requires level 5, no clan, space, and an unused 3-16 character lowercase tag.\n");
            return 0;
        }
        if (!saved(player, player->name) || !redeem_deed(player, &data)) return 0;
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
#ifdef HD_CLAN_HALLS
    } else if (words >= 2 && !strcmp(action, "hall")) {
        return clan_hall(player, &data, clan, leader, words >= 3 ? arg : "", command->fullstr, now);
#endif
#ifdef HD_CLAN_EXPEDITIONS
    } else if (words >= 2 && !strcmp(action, "vault")) {
        const char *tail = command->fullstr + strspn(command->fullstr, " \t");
        for (i = 0; i < 2; i++) {
            tail += strcspn(tail, " \t");
            tail += strspn(tail, " \t");
        }
        return clan_vault(player, &data, clan, leader, now, tail);
    } else if ((words == 2 || words == 3) && !strcmp(action, "expedition")) {
        return clan_expedition(player, &data, clan, leader, words == 3 ? arg : "");
#endif
    } else if (words >= 2 && !strcmp(action, "say")) {
        if (!clan_chat(player, &data, id, command->fullstr))
            print(player->fd, "Use hclan say <1-160 printable characters>.\n");
        return 0;
    } else if (words == 3 && leader && !strcmp(action, "disband") && !strcmp(arg, "confirm") &&
               roster_size(&data, id) == 1) {
#ifdef HD_CLAN_EXPEDITIONS
        if (clan->vault_gold) {
            print(player->fd, "Withdraw the guild vault gold before disbanding.\n"); return 0;
        }
#endif
        remove_member(&data, member);
        disband_clan(&data, id);
#ifdef HD_CLAN_HALLS
        revoked = player;
#endif
        notice = "Clan disbanded and its ranking score forfeited.";
    } else if (words == 2 && !strcmp(action, "leave")) {
        if (leader) { print(player->fd, "Offer leadership before leaving, or use hclan disband confirm if you are the only member.\n"); return 0; }
        remove_member(&data, member);
        notice = "You left the clan.";
#ifdef HD_CLAN_HALLS
        revoked = player;
#endif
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
#ifdef HD_CLAN_HALLS
            revoked = find_who(canonical);
#endif
        } else {
            strcpy(clan->successor, canonical);
            notice = "Leadership offered. The member must accept with hclan lead.";
        }
    } else {
        print(player->fd, "See help hclan for clan commands and permissions.\n"); return 0;
    }
    if (!save_clans(&data)) { print(player->fd, "Clan change could not be saved.\n"); return 0; }
    print(player->fd, "%s\n", notice);
#ifdef HD_CLAN_HALLS
    if (revoked) {
        int result = hd_clan_hall_recheck(revoked);
        if (result == DISCONNECT) {
            if (revoked == player) return DISCONNECT;
            extern void disconnect(int);
            disconnect(revoked->fd);
        }
    }
#endif
    return 0;
}

static creature *leader_of(creature *player)
{
    return playable(player->following) ? player->following : player;
}

/* Party display follows the native direct-follow relationship. Keep staff
 * followers visible only under the existing invisibility rule. This is a
 * read-only view, not a change to combat eligibility or stored characters. */
static int online_party_player(const creature *player)
{
    return player && player->type == PLAYER && player->fd >= 0 && player->fd < PMAX;
}

static int party_roster(creature *viewer, creature **members)
{
    creature *leader, *member;
    ctag *tag;
    int count = 1, visits = 0, i, found = 0;
    leader = online_party_player(viewer->following) && viewer->following != viewer
           ? viewer->following : viewer;
    members[0] = leader;
    for (tag = leader->first_fol; tag && visits++ < PMAX && count < PMAX; tag = tag->next_tag) {
        member = tag->crt;
        if (!online_party_player(member) || member->following != leader || member == leader ||
            (member != viewer && F_ISSET(member, PDMINV))) continue;
        for (i = 0; i < count; i++) if (members[i] == member) break;
        if (i == count) members[count++] = member;
        if (member == viewer) found = 1;
    }
    /* A disconnected or inconsistent follower record must not appear grouped. */
    if (leader != viewer && !found) {
        members[0] = viewer;
        return 1;
    }
    return count;
}

int hd_party_grouped(creature *player)
{
    creature *members[PMAX];
    return online_party_player(player) && party_roster(player, members) > 1;
}

void hd_party_status(creature *player)
{
    creature *members[PMAX];
    int count = party_roster(player, members);
    if (count < 2) {
        print(player->fd, "Party: Solo (not grouped).\n");
        return;
    }
    print(player->fd, "Party: %s | Leader: %.19s | %d members\n",
          members[0] == player ? "Leader" : "Member", members[0]->name, count);
}

static int party_view(creature *player, cmd *command, int explain_rewards)
{
    creature *members[PMAX];
    char verb[25], extra;
    int i, count;
    if (strnlen(command->fullstr, sizeof(command->fullstr)) == sizeof(command->fullstr) ||
        sscanf(command->fullstr, "%24s %c", verb, &extra) != 1) {
        print(player->fd, "Use group, party or hparty.\n");
        return 0;
    }
    count = party_roster(player, members);
    hd_party_status(player);
    if (count > 1) {
        print(player->fd, "PARTY LEADER: %.19s\n", members[0]->name);
        print(player->fd, "People in your group:\n");
        for (i = 0; i < count; i++)
            print(player->fd, "  %.19s%s%s - %s\n", members[i]->name,
                  i == 0 ? " (Leader)" : "", members[i] == player ? " (You)" : "",
                  player->parent_rom && members[i]->parent_rom == player->parent_rom ? "here" : "elsewhere");
    }
    if (explain_rewards) {
        print(player->fd, "Monster XP bonus: 2x shared among living eligible party members here.\n");
        print(player->fd, "The party's damage-earned XP is split evenly among eligible members in the room.\n");
        print(player->fd, "Two clanmates earning XP together can score one clan point per monster.\n");
        print(player->fd, "Living party members in the same room see each credited XP award.\n");
    }
    return 0;
}

int hd_group(creature *player, cmd *command)
{
    return party_view(player, command, 0);
}

int hparty(creature *player, cmd *command)
{
    return party_view(player, command, 1);
}

/* Show the actual credited award to other visible members in this
 * monster's room. No second XP award, no cross-room information leak. */
void hd_party_award_notice(creature *monster, creature *recipient, long awarded)
{
    creature *members[PMAX];
    int i, count;
    if (!monster || !monster->parent_rom || !playable(recipient) || awarded <= 0 ||
        recipient->parent_rom != monster->parent_rom || F_ISSET(recipient, PDMINV) ||
        F_ISSET(monster, MTRADE) || F_ISSET(monster, MDMFOL)) return;
    count = party_roster(recipient, members);
    for (i = 0; i < count; i++)
        if (members[i] != recipient && members[i]->parent_rom == monster->parent_rom &&
            members[i]->hpcur > 0)
            print(members[i]->fd, "Party XP: %.19s earned %ld XP.\n", recipient->name, awarded);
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
                if (rank > 0 && rank <= 3) party->rank[i] = (unsigned char)rank;
                if (rank == 2) party->gold_bonus = 1;
#ifdef HD_CLAN_EXPEDITIONS
                party->wardens[i] = data.clan[clan].renown >= WARDENS_RENOWN;
#endif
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

int hd_party_shared(const struct hd_party_rewards *party, creature *player)
{
    int i;
    for (i = 0; i < party->shared_count; i++)
        if (party->shared_players[i] == player) return 1;
    return 0;
}

/* Pool only actual eligible contributions; do not change contributor-based
 * clan points, gold, healing, War Table or the bounty engine. Split the pool
 * before applying the 2x party/event multipliers, conserving base XP. */
static void party_payout_plan(creature *monster, struct hd_party_rewards *party)
{
    creature *members[PMAX], *eligible[PMAX], *leader;
    int i, j, k, count, n;
    long long pool;
    long base, extra;
    for (i = 0; i < party->count; i++) {
        leader = party->leaders[i];
        for (j = 0; j < i; j++) if (party->leaders[j] == leader) break;
        if (j != i) continue;
        count = party_roster(party->players[i], members);
        n = 0;
        for (j = 0; j < count; j++)
            if (playable(members[j]) && leader_of(members[j]) == leader &&
                members[j]->parent_rom == monster->parent_rom && members[j]->hpcur > 0 &&
                members[j]->experience >= 0 && !hd_party_shared(party, members[j]))
                eligible[n++] = members[j];
        if (n < 2 || n > PMAX - party->shared_count) continue;
        pool = 0;
        for (j = 0; j < party->count; j++)
            if (party->leaders[j] == leader) {
                /* Only pool a contributor actually covered by the payout
                 * plan, so an excluded recipient cannot be awarded twice. */
                for (k = 0; k < n; k++) if (eligible[k] == party->players[j]) break;
                if (k < n) pool += party->contribution_base[j];
            }
        pool = MIN(pool, monster->experience);
        if (pool <= 0) continue;
        base = (long)(pool / n);
        extra = (long)(pool % n);
        for (j = 0; j < n; j++) {
            k = party->shared_count++;
            party->shared_players[k] = eligible[j];
            party->shared_base[k] = base + (j < extra ? 1 : 0);
        }
    }
}

void hd_party_begin(creature *monster, struct hd_party_rewards *party)
{
    creature *player, *leader;
    etag *enemy;
    int i, j, count;
    party->count = 0;
    party->shared_count = 0;
    party->gold_bonus = 0;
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
        party->contribution_base[i] = hd_party_base_xp(monster, enemy);
        party->count++;
    }
    for (i = 0; i < party->count; i++) {
        count = 0;
        for (j = 0; j < party->count; j++) if (party->leaders[i] == party->leaders[j]) count++;
        party->doubled[i] = count >= 2;
        party->rank[i] = 0;
#ifdef HD_CLAN_EXPEDITIONS
        party->wardens[i] = 0;
#endif
    }
    clan_kill_rewards(party);
    party_payout_plan(monster, party);
    for (i = 0; i < party->count; i++) {
        player = party->players[i];
        if (party->rank[i] == 3 && player->hpcur < player->hpmax)
            player->hpcur = MIN((int)player->hpcur + 3, player->hpmax);
    }
}

long hd_party_xp(const struct hd_party_rewards *party, creature *player, long base, long event)
{
    long long total, limit;
    int i;
    for (i = 0; i < party->count; i++) if (party->players[i] == player) break;
    if (i == party->count || !party->doubled[i] || base <= 0 || player->experience < 0) return event;
    total = 2LL * event;
    if (party->rank[i] == 1) total += (long long)base * 15 / 100;
#ifdef HD_CLAN_EXPEDITIONS
    if (party->wardens[i]) total += (long long)base * WARDENS_BASE_XP_PERCENT / 100;
#endif
    limit = MIN((long long)base * 20, (long long)XP_LIMIT - player->experience);
    return (long)MIN(total, limit);
}

void hd_party_award_shared(const struct hd_party_rewards *party, creature *monster)
{
    creature *recipient;
    long base, awarded;
    long long total, limit;
    int i, j;
    for (i = 0; i < party->shared_count; i++) {
        recipient = party->shared_players[i];
        base = party->shared_base[i];
        awarded = 0;
        if (base > 0 && recipient->experience >= 0 && recipient->experience < XP_LIMIT) {
            total = 2LL * hd_bonus_xp(recipient, base);
            /* Ranked-clan and War Table XP perks still require actual
             * contribution, and use that contributor's original base XP. */
            for (j = 0; j < party->count; j++) if (party->players[j] == recipient) break;
            if (j < party->count) {
                if (party->rank[j] == 1) total += (long long)party->contribution_base[j] * 15 / 100;
#ifdef HD_CLAN_EXPEDITIONS
                if (party->wardens[j]) total += (long long)party->contribution_base[j] * WARDENS_BASE_XP_PERCENT / 100;
#endif
            }
            limit = MIN(20LL * base, (long long)XP_LIMIT - recipient->experience);
            awarded = (long)MIN(total, limit);
        }
        recipient->experience += awarded;
        print(recipient->fd, "You gained %ld experience for the death of %m (party share).\n",
              awarded, monster);
        hd_party_award_notice(monster, recipient, awarded);
    }
}

long hd_party_gold(const struct hd_party_rewards *party, long base, long event)
{
    long long limit;
    if (!party->gold_bonus || base <= 0 || event <= 0) return event;
    limit = MIN(20LL * base, XP_LIMIT);
    return (long)MIN(event + (long long)base / 10, limit);
}
