/*
 * Hollowdeep additions for the original Mordor 3.00 engine.
 * Original engine by Brett Vickers and Brooke Paul; see its copyright notices.
 * Original notices and distribution terms remain with the source package.
 *
 * These commands add a persistent exploration journal and class guidance.
 * Achievement rewards are cosmetic badges, not gold or experience. This
 * avoids changing legacy player structs or creating a second currency ledger.
 * Edit QUESTS below to extend the realm. Keep existing IDs and bit positions
 * stable once characters have earned them. Maximum 16 quests, 128 rooms.
 */
#include "mstruct.h"
#include "hollowdeep.h"
#include "hollowdeep_learning.h"
#include "hollowdeep_social.h"
#ifdef HD74_PRIVATE_NATIVE
#include "hd74_xp.h"
#endif
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>

extern void print(int fd, const char *format, ...);
extern long needed_exp[MAXALVL];
/* Match Mordor's spell registry in global.c; spell IDs need not be indexes. */
extern struct {
    char *splstr;
    int splno;
    int (*splfn)();
} spllist[];

#ifndef HOLLOWDEEP_DATA_DIR
#define HOLLOWDEEP_DATA_DIR "hollowdeep-data"
#endif
#define HD_MAX_ROOMS 128
#define HD_PATH_BYTES 512
#define HD_QUEST_COUNT 4
#define HD_ALL_QUESTS ((1U << HD_QUEST_COUNT) - 1)
#define HD_KISTA_STABLE 2002
#define HD_KISTA_TRAILHEAD 8940
#define HD_KISTA_LOOKOUT 8946
#define HD_KISTA_QUEST "kista-pennant"
#define HD_KISTA_BADGE "Kista Trailfinder"

struct hd_quest {
    const char *id;
    const char *title;
    unsigned int rooms;
    unsigned int level;
    const char *badge;
};

static const struct hd_quest QUESTS[HD_QUEST_COUNT] = {
    {"first-steps", "Beyond the threshold", 3, 1, "Wayfarer"},
    {"mapmaker", "Ten roads remembered", 10, 1, "Pathfinder"},
    {"apprentice", "An adventurer's calling", 3, 3, "Adept"},
    {"veteran", "A name in the chronicles", 10, 5, "Veteran"}
};

struct hd_state {
    unsigned int accepted;
    unsigned int claimed;
    unsigned int room_count;
    unsigned int rooms[HD_MAX_ROOMS];
};

static const char *CLASSES[] = {
    "None", "Assassin", "Barbarian", "Cleric", "Fighter", "Mage",
    "Paladin", "Ranger", "Thief", "Bard", "Monk"
};
static const char *CLASS_GUIDES[] = {
    "Choose a playable class when creating your character.",
    "Work from hiding and choose your opening carefully. Read help backstab and help hide.",
    "A durable melee adventurer. Read help bash and help wield before your next fight.",
    "Faith and healing magic support your journey. Read help cast, help study, and help turn.",
    "A weapon-focused melee adventurer. Read help circle, help bash, and help equipment.",
    "Study magic and manage your mana. Read help cast and help study; choose spells you know.",
    "Combine martial skill and faith. Read help cast, help pray, and help turn.",
    "Read the trail and move with care. Read help track, help sneak, and help search.",
    "Use stealth and a careful opening. Read help hide, help backstab, and help sneak.",
    "An agile adventurer with the original bard charm ability. Read help charm and help cast.",
    "Follow the original martial path. Read help meditate and help touch for your class abilities."
};

/* Character names are an engine field, but still validate before using a path. */
static int state_path(creature *player, const char *suffix, char *path, size_t size)
{
    size_t i, length = 0;
    char name[81];
    while (length < sizeof(player->name) && player->name[length]) length++;
    if (length < 2 || length >= sizeof(player->name)) return 0;
    for (i = 0; i < length; i++) {
        unsigned char c = (unsigned char)player->name[i];
        if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z'))) return 0;
        name[i] = (char)tolower(c);
    }
    name[length] = '\0';
    return snprintf(path, size, "%s/%s.%s", HOLLOWDEEP_DATA_DIR, name, suffix) < (int)size;
}

static int ensure_directory(void)
{
    struct stat st;
    if (lstat(HOLLOWDEEP_DATA_DIR, &st) < 0) {
        if (errno != ENOENT || mkdir(HOLLOWDEEP_DATA_DIR, 0700) < 0) return 0;
        if (lstat(HOLLOWDEEP_DATA_DIR, &st) < 0) return 0;
    }
    return S_ISDIR(st.st_mode) && !S_ISLNK(st.st_mode);
}

/* Return 1 on a valid/new journal; corrupt files are never silently overwritten. */
static int load_journal(creature *player, struct hd_state *state, const char *suffix, unsigned int mask)
{
    char path[HD_PATH_BYTES], magic[16], extra;
    unsigned int version, i, j, room_number;
    struct stat st;
    FILE *file;
    int fd;
    memset(state, 0, sizeof(*state));
    if (!state_path(player, suffix, path, sizeof(path)) || !ensure_directory()) return 0;
    fd = open(path, O_RDONLY | O_NOFOLLOW);
    if (fd < 0) return errno == ENOENT;
    if (fstat(fd, &st) < 0 || !S_ISREG(st.st_mode) || st.st_size > 4096) { close(fd); return 0; }
    file = fdopen(fd, "r");
    if (!file) { close(fd); return 0; }
    if (fscanf(file, "%15s %u %u %u %u", magic, &version, &state->accepted,
               &state->claimed, &state->room_count) != 5 || strcmp(magic, "HOLLOWDEEP") || version != 1 ||
        state->room_count > HD_MAX_ROOMS || (state->accepted & ~mask) ||
        (state->claimed & ~mask) || (state->claimed & ~state->accepted)) { fclose(file); return 0; }
    for (i = 0; i < state->room_count; i++) {
        if (fscanf(file, "%u", &room_number) != 1 || room_number < 1 || room_number > 32767) { fclose(file); return 0; }
        for (j = 0; j < i; j++) if (state->rooms[j] == room_number) { fclose(file); return 0; }
        state->rooms[i] = room_number;
    }
    if (fscanf(file, " %c", &extra) != EOF || ferror(file)) { fclose(file); return 0; }
    return fclose(file) == 0;
}

/* mkstemp + fsync + rename publishes the complete journal in one operation. */
static int save_journal(creature *player, const struct hd_state *state, const char *suffix)
{
    char path[HD_PATH_BYTES], temporary[HD_PATH_BYTES];
    FILE *file;
    unsigned int i;
    int fd, ok;
    if (!state_path(player, suffix, path, sizeof(path)) || !ensure_directory() ||
        snprintf(temporary, sizeof(temporary), "%s/.journal-XXXXXX", HOLLOWDEEP_DATA_DIR) >= (int)sizeof(temporary)) return 0;
    fd = mkstemp(temporary);
    if (fd < 0) return 0;
    file = fdopen(fd, "w");
    if (!file) { close(fd); unlink(temporary); return 0; }
    ok = fprintf(file, "HOLLOWDEEP 1 %u %u %u\n", state->accepted, state->claimed, state->room_count) >= 0;
    for (i = 0; ok && i < state->room_count; i++) ok = fprintf(file, "%u\n", state->rooms[i]) >= 0;
    if (fflush(file) != 0 || fsync(fd) != 0) ok = 0;
    if (fclose(file) != 0) ok = 0;
    if (!ok || rename(temporary, path) != 0) { unlink(temporary); return 0; }
    return 1;
}

static int load_state(creature *player, struct hd_state *state)
{
    return load_journal(player, state, "journal", HD_ALL_QUESTS);
}

static int save_state(creature *player, const struct hd_state *state)
{
    return save_journal(player, state, "journal");
}

static int load_kista(creature *player, struct hd_state *state)
{
    return load_journal(player, state, "kista", 1U) &&
        state->room_count <= 1 &&
        (!state->room_count || (state->accepted && state->rooms[0] == HD_KISTA_LOOKOUT)) &&
        (!state->claimed || state->room_count == 1);
}

static void storage_error(creature *player)
{
    print(player->fd, "Your chronicle could not be read or saved. Ask the game host to check hollowdeep-data. No achievement was granted.\n");
}

static int kista_status(creature *player, const struct hd_state *state)
{
    if (state->claimed) {
        print(player->fd, "Kista Expedition complete. Badge: " HD_KISTA_BADGE ".\n");
    } else if (state->room_count) {
        print(player->fd, "Pennant recovered. Return to Kista Stables and use hquest claim " HD_KISTA_QUEST ".\n");
    } else if (state->accepted) {
        print(player->fd, "Take the ridge or stream route to the Old Survey Lookout. Use hquest recover " HD_KISTA_QUEST " there.\n");
    } else {
        print(player->fd, "At Kista Stables or the trailhead, use hquest accept " HD_KISTA_QUEST ". The trailhead is down from the stables.\n");
    }
    return 0;
}

static int kista_quest(creature *player, const char *action)
{
    struct hd_state state;
    int here = player->parent_rom ? player->parent_rom->rom_num : 0;
    if (!load_kista(player, &state)) { storage_error(player); return 0; }
    if (!strcmp(action, "status") || state.claimed) return kista_status(player, &state);

    if (!strcmp(action, "accept")) {
        if (state.accepted || (here != HD_KISTA_STABLE && here != HD_KISTA_TRAILHEAD))
            return kista_status(player, &state);
        state.accepted = 1;
        if (!save_journal(player, &state, "kista")) { storage_error(player); return 0; }
        print(player->fd, "Accepted: Kista Expedition. The survey pennant is missing.\n");
    } else if (!strcmp(action, "recover")) {
        if (!state.accepted || state.room_count || here != HD_KISTA_LOOKOUT)
            return kista_status(player, &state);
        state.rooms[state.room_count++] = HD_KISTA_LOOKOUT;
        if (!save_journal(player, &state, "kista")) { storage_error(player); return 0; }
        print(player->fd, "You free your survey pennant from the lookout rail.\n");
    } else {
        if (!state.room_count || here != HD_KISTA_STABLE) return kista_status(player, &state);
        state.claimed = 1;
        if (!save_journal(player, &state, "kista")) { storage_error(player); return 0; }
        print(player->fd, "You return the pennant and earn the " HD_KISTA_BADGE " badge!\n");
    }
    return kista_status(player, &state);
}

static int quest_index(const char *id)
{
    int i;
    for (i = 0; i < HD_QUEST_COUNT; i++) if (!strcmp(id, QUESTS[i].id)) return i;
    return -1;
}

static int spell_name_order(const void *left, const void *right)
{
    return strcmp(*(const char *const *)left, *(const char *const *)right);
}

int spells(creature *player, cmd *command)
{
    const char *known[sizeof(player->spells) * 8];
    size_t count = 0, i;
    int id;
    if (command->num == 2 && command->val[1] == 1 && !strcmp(command->str[1], "scrolls"))
        return hd_scrolls(player, command);
    if (command->num > 1) {
        print(player->fd, "Usage: spells [scrolls] (or spell [scrolls]). To cast, use cast <spell> [target].\n");
        return 0;
    }
    for (i = 0; spllist[i].splno != -1; i++) {
        id = spllist[i].splno;
        if (id < 0 || (size_t)id >= sizeof(player->spells) * 8) continue;
        if (S_ISSET(player, id) && count < sizeof(known) / sizeof(known[0]))
            known[count++] = spllist[i].splstr;
    }
    qsort(known, count, sizeof(known[0]), spell_name_order);
    print(player->fd, "YOUR KNOWN SPELLS\n");
    print(player->fd, "Spells known: %u | Mana: %d/%d\n", (unsigned int)count,
          player->mpcur, player->mpmax);
    if (!count) {
        print(player->fd, "You have not learned any spells. See help study for learning from scrolls.\n");
        return 0;
    }
    for (i = 0; i < count; i++) print(player->fd, "  %s\n", known[i]);
    print(player->fd, "Cast: cast <spell> [target] | Details: help <spell>\n");
    print(player->fd, "Known spells still require the mana, class, level and conditions needed to cast.\n");
    return 0;
}

int hcommands(creature *player, cmd *command)
{
    const char *topic = command->num > 1 ? command->str[1] : "all";
    if (!strcmp(topic, "mobile")) {
        print(player->fd, "HOLLOWDEEP MOBILE COMMANDS\n");
        print(player->fd, "Look: l | Inventory: i | Score: sc\n");
        print(player->fd, "Move: n s e w ne nw se sw u d\n");
        print(player->fd, "Attack: k <creature> | Cast: c <spell> [target]\n");
        print(player->fd, "Help: ? <command> | Save: save | Leave: quit\n");
        print(player->fd, "If quit asks you to wait, wait and enter quit again.\n");
        print(player->fd, "Compact status: hprofile status\n");
        print(player->fd, "Known spells: spells (or spell)\n");
        print(player->fd, "Training: hclass progress | Next goal: hquest next\n");
        print(player->fd, "Quest journal: journal | journal hint <id>\n");
        return 0;
    }
    if (!strcmp(topic, "social")) {
        print(player->fd, "HOLLOWDEEP SOCIAL COMMANDS\n");
        print(player->fd, "who - see online adventurers\n");
        print(player->fd, "say <message> - speak to everyone in your room (including you)\n");
        print(player->fd, "tell <name> <message> - send a private message\n");
        print(player->fd, "follow <name> - follow someone in the same room\n");
        print(player->fd, "group or party - show your group leader and all members\n");
        print(player->fd, "gtalk <message> - speak to your leader and group\n");
        print(player->fd, "lose - stop following your leader\n");
        print(player->fd, "lose <name> - remove one of your followers\n");
        print(player->fd, "emote <action> - describe an action in your room\n");
        return 0;
    }
    if (strcmp(topic, "all")) {
        print(player->fd, "Usage: hcommands [all|mobile|social]\n");
        return 0;
    }
    print(player->fd, "HOLLOWDEEP COMMANDS\n");
    print(player->fd, "Explore: look, search, north/south/east/west, up/down, prepare\n");
    print(player->fd, "Fight: kill <creature>, cast <spell> [target], flee\n");
    print(player->fd, "Warning: original Mordor's flee can drop your wielded weapon.\n");
    print(player->fd, "Character: score, equipment, inventory, train, study <scroll>\n");
    print(player->fd, "Known magic: spells (or spell); help <spell> for its rules\n");
    print(player->fd, "Staff world tools: hbuild | Role-based DM powers: hdm\n");
    print(player->fd, "Timed monster XP/gold events: hbonus\n");
    print(player->fd, "Together: who, say <message>, tell <name> <message>, follow <name>, group, gtalk <message>\n");
    print(player->fd, "Chronicles: hquest, hquest accept <id>, hquest survey, hquest claim <id>, hprofile\n");
    print(player->fd, "Quest journal: journal | journal available | journal completed | journal hint <id>\n");
    print(player->fd, "Class guide: hclass [class-name]. Original rules: help <command>.\n");
    print(player->fd, "Quick views: hprofile status, hclass progress, hquest next\n");
    print(player->fd, "Find commands: help commands | help search <text> | skills [all] | dmcommands\n");
    print(player->fd, "Staff channel: staffclan who | staffclan say <message>\n");
    print(player->fd, "Focused guides: hcommands mobile | hcommands social\n");
    return 0;
}

static int room_trains_class(const room *location, unsigned int class_number)
{
    unsigned int i;
    if (!location) return 0;
    /* Match original train(): class bit 0 maps to RTRAIN+3. */
    for (i = 0; i < 4; i++) {
        int class_bit = (class_number & (1U << i)) != 0;
        int room_bit = F_ISSET(location, RTRAIN + 3 - i) != 0;
        if (class_bit != room_bit) return 0;
    }
    return 1;
}

static int training_room_matches(creature *player)
{
    return room_trains_class(player->parent_rom, (unsigned char)player->class);
}

/* WHO adds only public character progression to a row already approved
 * by the native visibility rules. Never invent an unverified life count. */
void hd_who_progress(int viewer_fd, const creature *target)
{
    int remorts = -1;
#ifdef HD74_PRIVATE_NATIVE
    if (target && target->type == PLAYER && target->name[0])
        remorts = hd74_verified_remorts(target->name);
#endif
    if (!target || target->type != PLAYER) return;
    if (remorts >= 0)
        print(viewer_fd, "Lv:%-3u R:%-4d ", (unsigned int)(unsigned char)target->level, remorts);
    else
        print(viewer_fd, "Lv:%-3u R:%-4s ", (unsigned int)(unsigned char)target->level, "?");
}

/* Use the same table and life-specific rule as native train(). */
static long long training_xp_required(creature *player)
{
    unsigned int level = (unsigned char)player->level;
    if (level < 1) return -1;
#ifdef HD74_PRIVATE_NATIVE
    return hd74_xp_for_life_next((int)level, hd74_verified_remorts(player->name));
#else
    if (level < MAXALVL) return needed_exp[level - 1];
    return (long long)needed_exp[MAXALVL - 1] * level;
#endif
}

/* 0: valid costs; 1: no further training; -1: invalid; -2: native overflow. */
static int training_costs(creature *player, long *required, long *price)
{
#ifdef HD74_PRIVATE_NATIVE
    if (hd74_training_cost_for_remorts((int)(unsigned char)player->level,
            hd74_verified_remorts(player->name), required, price) != 0)
        return 1;
    if (*required < 0 || *price < 0) return -1;
#else
    long long threshold = training_xp_required(player);
    if (threshold > 2147483647L) return -2;
    if (threshold < 0) return -1;
    *required = (long)threshold;
    *price = *required / 2L;
#endif
    return 0;
}

int hd_report(creature *player, cmd *command)
{
    const char *label = F_ISSET(player, PANSIC) ? "\033[32mStatus:\033[0m" : "Status:";
    ctag *tag;
    unsigned int visits = 0;
    unsigned char sent[PMAX] = {0};
    char status[128];
    char xp[32] = "unavailable";
    long long required = training_xp_required(player);

    if (command->num > 1) {
        print(player->fd, "Usage: report\n");
        return 0;
    }
    if (required >= 0 && required <= 2147483647L && player->experience >= 0) {
        char digits[sizeof(xp)];
        char *out = xp;
        /* Display the signed distance from the next training threshold.
         * XP is cumulative; surplus must remain visible until training. */
        long long remaining = required - (long long)player->experience;
        unsigned long long magnitude = (unsigned long long)
            (remaining < 0 ? -remaining : remaining);
        size_t i, length;

        if (remaining < 0) *out++ = '-';
        snprintf(digits, sizeof(digits), "%llu", magnitude);
        length = strlen(digits);
        for (i = 0; i < length; i++) {
            if (i && (length - i) % 3 == 0) *out++ = ',';
            *out++ = digits[i];
        }
        *out = '\0';
    }
    snprintf(status, sizeof(status), "%d/%d HP | %d/%d MP | AC %d | XP to level: %s\n",
             player->hpcur, player->hpmax, player->mpcur, player->mpmax,
             player->armor / 10, xp);
    print(player->fd, "%s %s", label, status);
    /* The report is an intentional room-wide status announcement.
     * Keep the sender's existing line; name the sender for everyone else
     * and respect each recipient's own ANSI preference. */
    if (!player->parent_rom) return 0;
    for (tag = player->parent_rom->first_ply; tag && visits++ < PMAX; tag = tag->next_tag) {
        creature *other = tag->crt;
        const char *other_label;
        if (!other || other == player || other->type != PLAYER ||
            other->parent_rom != player->parent_rom || other->fd < 0 ||
            other->fd >= PMAX || other->fd == player->fd || sent[other->fd])
            continue;
        sent[other->fd] = 1;
        other_label = F_ISSET(other, PANSIC) ? "\033[32mStatus:\033[0m" : "Status:";
        print(other->fd, "%.79s reports: %s %s", player->name, other_label, status);
    }
    return 0;
}

static int training_progress(creature *player)
{
    unsigned int level = (unsigned char)player->level;
    unsigned int class_number = (unsigned char)player->class;
    long required, price, missing_exp, missing_gold;
    int correct_room, ready, costs;
    if (class_number < 1 || class_number > 10 || level < 1) {
        print(player->fd, "Training progress is available for playable classes at level 1 or above.\n");
        return 0;
    }
    costs = training_costs(player, &required, &price);
    if (costs == 1) {
        print(player->fd, "No further level training is available for your current life.\n");
        print(player->fd, "Read help remort for the separate rebirth requirements.\n");
        return 0;
    }
    if (costs == -2) {
        print(player->fd, "Training requirements exceed the original engine's supported range.\n");
        return 0;
    }
    if (costs < 0 || player->experience < 0 || player->gold < 0) {
        print(player->fd, "Training progress is unavailable for these character values.\n");
        return 0;
    }
    missing_exp = player->experience < required ? required - player->experience : 0;
    missing_gold = player->gold < price ? price - player->gold : 0;
    correct_room = training_room_matches(player);
    ready = !missing_exp && !missing_gold && correct_room &&
            !F_ISSET(player, PBLIND) && F_ISSET(player, PSECOK);
    print(player->fd, "TRAINING PROGRESS - %s level %u\n", CLASSES[class_number], level);
    print(player->fd, "XP: %ld / %ld required; %ld more needed.\n",
          player->experience, required, missing_exp);
    print(player->fd, "Gold: %ld / %ld cost; %ld more needed.\n",
          player->gold, price, missing_gold);
    print(player->fd, "Training room: %s.\n", correct_room ? "matches your class" : "find your class's training room with hclass trainer");
    if (F_ISSET(player, PBLIND)) print(player->fd, "Training is blocked while you are blind.\n");
    if (!F_ISSET(player, PSECOK)) print(player->fd, "Training approval is pending. Try again shortly.\n");
    if (ready) print(player->fd, "Ready: use train here to advance one level.\n");
    else print(player->fd, "Meet the requirements above, then use train.\n");
    print(player->fd, "Training spends gold. Your accumulated XP is retained.\n");
    return 0;
}

/* Curated public training halls from the native world, not a scan of hidden
 * or staff rooms. Re-read the room header each time so removed/reassigned
 * halls are not advertised. Do not call load_rom: it can evict and save rooms.
 * Includes the public Oceancrest academy, with a hall for each core class. */
static const short TRAINER_ROOMS[] = {
    128, 291, 293, 294, 307, 310, 312, 314,
    1812, 1845, 1851, 1853, 1855, 1857, 1859,
    1930, 1932, 1934, 1937, 1938, 2048,
    2265, 2267, 2270, 2272, 2273, 2295, 2297,
    2465, 2467, 2469, 2471, 2473, 2476, 2478, 2480, 2482, 2484,
    3595, 3743, 3745, 3747, 3910, 3939, 3949, 3976, 3977, 3978,
    8972, 8973, 8974, 8975, 8976, 8977, 8978, 8979, 8980, 8981
};

static int read_trainer_room(int number, room *location)
{
    char path[HD_PATH_BYTES];
    struct stat info;
    size_t length, i;
    int fd;
    ssize_t bytes;
    if (snprintf(path, sizeof(path), "%s/r%05d", ROOMPATH, number) >= (int)sizeof(path))
        return 0;
    fd = open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return 0;
    if (fstat(fd, &info) != 0 || !S_ISREG(info.st_mode)) {
        close(fd);
        return 0;
    }
    bytes = read(fd, location, sizeof(*location));
    close(fd);
    if (bytes != (ssize_t)sizeof(*location) || location->rom_num != number) return 0;
    length = strnlen(location->name, sizeof(location->name));
    if (!length || length == sizeof(location->name)) return 0;
    for (i = 0; i < length; i++)
        if ((unsigned char)location->name[i] < 32 || (unsigned char)location->name[i] > 126)
            return 0;
    if (location->lolevel < 0 || location->hilevel < 0 ||
        (location->hilevel && location->lolevel > location->hilevel)) return 0;
    return 1;
}

static int training_locations(creature *player)
{
    unsigned int class_number = (unsigned char)player->class;
    size_t i;
    unsigned int count = 0;
    room location;
    if (class_number < 1 || class_number > 10 || (unsigned char)player->level < 1)
        return training_progress(player);
    training_progress(player);
    print(player->fd, "LISTED CLASS TRAINING HALLS - %s\n", CLASSES[class_number]);
    for (i = 0; i < sizeof(TRAINER_ROOMS) / sizeof(TRAINER_ROOMS[0]); i++) {
        if (!read_trainer_room(TRAINER_ROOMS[i], &location) ||
            !room_trains_class(&location, class_number)) continue;
        count++;
        print(player->fd, "  %s", location.name);
        if (location.lolevel && location.hilevel)
            print(player->fd, " (entry levels %u-%u)",
                  (unsigned int)(unsigned char)location.lolevel,
                  (unsigned int)(unsigned char)location.hilevel);
        else if (location.lolevel)
            print(player->fd, " (entry level %u or above)", (unsigned int)(unsigned char)location.lolevel);
        else if (location.hilevel)
            print(player->fd, " (entry through level %u)", (unsigned int)(unsigned char)location.hilevel);
        if (player->parent_rom && player->parent_rom->rom_num == location.rom_num)
            print(player->fd, " - you are here");
        print(player->fd, "\n");
    }
    if (!count) print(player->fd, "No training hall is listed for your class. Ask staff for guidance.\n");
    if (read_trainer_room(8971, &location) && !strcmp(location.name, "Oceancrest Training Academy"))
        print(player->fd, "Oceancrest Memorial Fountain: go academy, then go %s (Mage also serves Necromancer and Warlock).\n",
              class_number==ASSASSIN?"assassin":class_number==BARBARIAN?"barbarian":class_number==CLERIC?"cleric":
              class_number==FIGHTER?"fighter":class_number==MAGE?"mage":class_number==PALADIN?"paladin":
              class_number==RANGER?"ranger":class_number==THIEF?"thief":class_number==BARD?"bard":"monk");
    print(player->fd, "This directory lists known public halls; other trainers may exist.\n");
    print(player->fd, "Entry limits do not guarantee an open route. Check hclass progress when you arrive.\n");
    return 0;
}

int hclass(creature *player, cmd *command)
{
    int i, selected = (unsigned char)player->class;
    if (command->num > 2 || (command->num == 2 && command->val[1] != 1)) {
        print(player->fd, "Usage: hclass [class-name|progress|trainer|trainers]\n");
        return 0;
    }
    if (command->num > 1 && !strcmp(command->str[1], "progress"))
        return training_progress(player);
    if (command->num > 1 && (!strcmp(command->str[1], "trainer") || !strcmp(command->str[1], "trainers")))
        return training_locations(player);
    if (command->num > 1) {
        char lower[20]; size_t j;
        selected = -1;
        for (i = 1; i <= 10; i++) {
            for (j = 0; CLASSES[i][j] && j < sizeof(lower)-1; j++) lower[j] = (char)tolower((unsigned char)CLASSES[i][j]);
            lower[j] = '\0';
            if (!strcmp(lower, command->str[1])) selected = i;
        }
    }
    print(player->fd, "Core native class reference: assassin, barbarian, cleric, fighter, mage, paladin, ranger, thief, bard, monk.\n");
    if (selected < 1 || selected > 10) { print(player->fd, "Use hclass <class-name> for a playable class guide.\n"); return 0; }
    print(player->fd, "%s: %s\n", CLASSES[selected], CLASS_GUIDES[selected]);
    print(player->fd, "Train in your class's training room when you have enough experience and gold. Class and level restrictions still apply.\n");
    print(player->fd, "Requirements: hclass progress | Training halls: hclass trainer\n");
    return 0;
}

int hprofile(creature *player, cmd *command)
{
    struct hd_state state;
    int i, badges = 0, compact = 0, kista_badge;
    struct hd_state kista;
    unsigned int class_number = (unsigned char)player->class;
    if (command->num > 1) {
        if (strcmp(command->str[1], "status")) {
            print(player->fd, "Usage: hprofile [status]\n");
            return 0;
        }
        compact = 1;
    }
    if (!load_state(player, &state)) { storage_error(player); return 0; }
    kista_badge = load_kista(player, &kista) && kista.claimed;
    if (compact) {
        print(player->fd, "STATUS - %s | Level %u | %s\n", player->name,
              (unsigned int)(unsigned char)player->level,
              class_number >= 1 && class_number <= 10 ? CLASSES[class_number] : "Other class");
        print(player->fd, "HP %d/%d | MP %d/%d\n", player->hpcur, player->hpmax, player->mpcur, player->mpmax);
        print(player->fd, "XP %ld | Gold %ld\n", player->experience, player->gold);
        hd_party_status(player);
        for (i = 0; i < HD_QUEST_COUNT; i++) if (state.claimed & (1U << i)) badges++;
        print(player->fd, "Chronicle: %u/%u places | %d/%d badges\n",
              state.room_count, (unsigned int)HD_MAX_ROOMS, badges, HD_QUEST_COUNT);
        if (kista_badge) print(player->fd, "Badge: " HD_KISTA_BADGE "\n");
        print(player->fd, "Training: hclass progress | Next goal: hquest next\n");
        return 0;
    }
    print(player->fd, "HOLLOWDEEP CHRONICLE - %s\n", player->name);
    print(player->fd, "Recorded places: %u. Current character level: %u.\n", state.room_count, (unsigned char)player->level);
    for (i = 0; i < HD_QUEST_COUNT; i++) if (state.claimed & (1U << i)) { print(player->fd, "Badge: %s\n", QUESTS[i].badge); badges++; }
    if (kista_badge) { print(player->fd, "Badge: " HD_KISTA_BADGE "\n"); badges++; }
    if (!badges) print(player->fd, "No badges yet. Start with hquest accept first-steps.\n");
    print(player->fd, "Badges are cosmetic journal honors. They do not modify your class, title, gold, or experience.\n");
    return 0;
}

static int next_quest(creature *player, const struct hd_state *state)
{
    int i, first_active = -1, first_available = -1;
    unsigned int bit, missing_rooms, missing_levels;
    unsigned int level = (unsigned char)player->level;
    for (i = 0; i < HD_QUEST_COUNT; i++) {
        bit = 1U << i;
        if (state->claimed & bit) continue;
        if (!(state->accepted & bit)) {
            if (first_available < 0) first_available = i;
            continue;
        }
        if (state->room_count >= QUESTS[i].rooms && level >= QUESTS[i].level) {
            print(player->fd, "Ready to claim: %s.\n", QUESTS[i].title);
            print(player->fd, "Use hquest claim %s for the %s badge.\n", QUESTS[i].id, QUESTS[i].badge);
            return 0;
        }
        if (first_active < 0) first_active = i;
    }
    if (first_active >= 0) {
        i = first_active;
        missing_rooms = state->room_count < QUESTS[i].rooms ? QUESTS[i].rooms - state->room_count : 0;
        missing_levels = level < QUESTS[i].level ? QUESTS[i].level - level : 0;
        print(player->fd, "Next active chronicle: %s (%s).\n", QUESTS[i].title, QUESTS[i].id);
        print(player->fd, "Remaining: %u places; %u levels.\n", missing_rooms, missing_levels);
        if (missing_rooms) print(player->fd, "Explore new rooms and use hquest survey.\n");
        if (missing_levels) print(player->fd, "Use hclass progress to plan your next training.\n");
        return 0;
    }
    if (first_available >= 0) {
        print(player->fd, "Next available chronicle: %s.\n", QUESTS[first_available].title);
        print(player->fd, "Start with hquest accept %s.\n", QUESTS[first_available].id);
        return 0;
    }
    print(player->fd, "All chronicles are complete. Use hprofile to review your badges.\n");
    return 0;
}

/* Project the two saved journals without creating another save format. */
static int journal_view(creature *player, const struct hd_state *state, const char *filter)
{
    struct hd_state expedition;
    unsigned i, shown = 0, level = (unsigned char)player->level;
    if (strcmp(filter, "all") && strcmp(filter, "active") && strcmp(filter, "ready") &&
        strcmp(filter, "completed") && strcmp(filter, "available")) {
        print(player->fd, "hquest journal [active|ready|completed|available]\n");
        return 0;
    }
    if (!load_kista(player, &expedition)) { storage_error(player); return 0; }
    print(player->fd, "QUEST JOURNAL / %s / %s\n", player->name, filter);
    for (i = 0; i <= HD_QUEST_COUNT; i++) {
        const struct hd_quest *q = i < HD_QUEST_COUNT ? &QUESTS[i] : NULL;
        unsigned bit = 1U << i;
        unsigned accepted = q ? state->accepted & bit : expedition.accepted;
        unsigned done = q ? state->claimed & bit : expedition.claimed;
        unsigned ready = q ? state->room_count >= q->rooms && level >= q->level : expedition.room_count;
        const char *status = done ? "completed" : !accepted ? "available" : ready ? "ready" : "active";
        if (strcmp(filter, "all") && strcmp(filter, status) &&
            !(accepted && !done && !strcmp(filter, "active"))) continue;
        shown++;
        print(player->fd, "[%s] %s\n", status, q ? q->title : "Kista Expedition");
        if (!q) { kista_status(player, &expedition); continue; }
        if (done) print(player->fd, "  Badge: %s\n", q->badge);
        else if (!accepted) print(player->fd, "  hquest accept %s\n", q->id);
        else if (ready) print(player->fd, "  hquest claim %s for %s\n", q->id, q->badge);
        else {
            if (state->room_count < q->rooms)
                print(player->fd, "  Survey %u more places with hquest survey.\n", q->rooms - state->room_count);
            if (level < q->level)
                print(player->fd, "  Reach level %u with hclass progress and training.\n", q->level);
        }
    }
    if (!shown) print(player->fd, "No matching quests. Use hquest journal for all entries.\n");
    return 0;
}

int hquest(creature *player, cmd *command)
{
    struct hd_state state;
    int index, i;
    unsigned int bit, room_number;
    const char *action = command->num > 1 ? command->str[1] : "list";
    if (!strcmp(action, HD_KISTA_QUEST) && command->num == 2) return kista_quest(player, "status");
    if (command->num == 3 && !strcmp(command->str[2], HD_KISTA_QUEST) &&
        (!strcmp(action, "accept") || !strcmp(action, "recover") || !strcmp(action, "claim")))
        return kista_quest(player, action);
    if (!load_state(player, &state)) { storage_error(player); return 0; }
    if (!strcmp(action, "journal")) return journal_view(player, &state,
        command->num == 2 ? "all" : command->num == 3 ? command->str[2] : "?");
    if (!strcmp(action, "next")) {
        struct hd_state expedition;
        if (load_kista(player, &expedition) && expedition.accepted && !expedition.claimed)
            return kista_status(player, &expedition);
        return next_quest(player, &state);
    }
    if (!strcmp(action, "survey")) {
        if (!state.accepted) { print(player->fd, "Accept a chronicle first: hquest accept first-steps.\n"); return 0; }
        if (!player->parent_rom || player->parent_rom->rom_num < 1) { print(player->fd, "You cannot survey this location.\n"); return 0; }
        room_number = (unsigned short)player->parent_rom->rom_num;
        for (i = 0; i < (int)state.room_count; i++) if (state.rooms[i] == room_number) { print(player->fd, "This place is already in your chronicle. Explore a new room.\n"); return 0; }
        if (state.room_count == HD_MAX_ROOMS) { print(player->fd, "Your chronicle has recorded its maximum of 128 places.\n"); return 0; }
        state.rooms[state.room_count++] = room_number;
        if (!save_state(player, &state)) { storage_error(player); return 0; }
        print(player->fd, "You record this place in your chronicle. Unique places: %u.\n", state.room_count);
        return 0;
    }
    if (!strcmp(action, "accept") || !strcmp(action, "claim")) {
        if (command->num < 3 || (index = quest_index(command->str[2])) < 0) { print(player->fd, "Choose a quest ID shown by hquest. Example: hquest accept first-steps.\n"); return 0; }
        bit = 1U << index;
        if (!strcmp(action, "accept")) {
            if (state.accepted & bit) { print(player->fd, "That chronicle is already accepted. Use hquest to check it.\n"); return 0; }
            state.accepted |= bit;
            if (!save_state(player, &state)) { storage_error(player); return 0; }
            print(player->fd, "Accepted: %s. Survey %u unique rooms and reach level %u. Earlier surveys count.\n", QUESTS[index].title, QUESTS[index].rooms, QUESTS[index].level);
            return 0;
        }
        if (!(state.accepted & bit)) { print(player->fd, "Accept this chronicle before claiming its badge.\n"); return 0; }
        if (state.claimed & bit) { print(player->fd, "You already earned that badge. Use hprofile to see your honors.\n"); return 0; }
        if (state.room_count < QUESTS[index].rooms || (unsigned char)player->level < QUESTS[index].level) {
            print(player->fd, "Not complete: %u/%u places; level %u/%u.\n", state.room_count, QUESTS[index].rooms, (unsigned char)player->level, QUESTS[index].level); return 0;
        }
        state.claimed |= bit;
        if (!save_state(player, &state)) { storage_error(player); return 0; }
        print(player->fd, "Chronicle complete: %s. You earned the %s badge!\n", QUESTS[index].title, QUESTS[index].badge);
        return 0;
    }
    if (strcmp(action, "list") && strcmp(action, "status")) {
        print(player->fd, "Usage: hquest [list|status|next|survey|accept <id>|claim <id>]\n"); return 0;
    }
    print(player->fd, "THE HOLLOWDEEP CHRONICLES\nRecord real places with hquest survey. Each room counts once.\n");
    for (i = 0; i < HD_QUEST_COUNT; i++) {
        bit = 1U << i;
        print(player->fd, "%s - %s [%s]\n", QUESTS[i].id, QUESTS[i].title,
              (state.claimed & bit) ? "claimed" : (state.accepted & bit) ? "active" : "available");
        print(player->fd, "  Places %u/%u; level %u/%u. Badge: %s.\n", state.room_count, QUESTS[i].rooms,
              (unsigned char)player->level, QUESTS[i].level, QUESTS[i].badge);
    }
    print(player->fd, "hquest journal [active|ready|completed|available]\nKista Expedition: hquest " HD_KISTA_QUEST "\n");
    print(player->fd, "hquest accept <id> | hquest survey | hquest claim <id> | hprofile\n");
    return 0;
}

/* A separate include lets the native adapter retain its progression helpers. */
#include "hollowdeep_journal.inc"
