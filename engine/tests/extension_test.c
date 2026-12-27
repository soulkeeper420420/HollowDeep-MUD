/* Integration harness: compile the real extension against original engine types. */
#include "mstruct.h"
#include "hollowdeep.h"
#include "hollowdeep_learning.h"
#ifdef HD74_PRIVATE_NATIVE
#include "hd74_xp.h"
#endif
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/stat.h>

static char output[16000];
static char room_reports[PMAX][512];
static int capture_room_reports;
static int checks;
static int scroll_delegations;
/* Original Mordor global.c table: link the extension against the native values. */
long needed_exp[MAXALVL] = {
    512, 1024, 2048, 4096, 8192, 16384, 32768, 65536, 100000,
    166410, 277360, 394171, 560992, 757125, 1087504, 1402815,
    1739616, 2203457, 2799000, 3505139, 4465120, 5792661, 7319072,
    8874375, 15000000
};
#ifdef HD74_PRIVATE_NATIVE
/* Controlled helpers establish which API the view uses; they do not model
 * the private engine's balance curve. */
static int remorts = 2, cost_override, cost_status, cost_calls, observed_remorts;
static long override_xp, override_gold;
int hd74_verified_remorts(const char *name)
{
    assert(name && name[0]);
    return remorts;
}
long hd74_xp_for_life_next(int level, int count)
{
    long long threshold;
    assert(count == remorts);
    if (level < 1) return -1;
    threshold = level < MAXALVL ? needed_exp[level - 1] :
        (long long)needed_exp[MAXALVL - 1] * level;
    return threshold > 2147483647L ? -1 : (long)threshold;
}
int hd74_training_cost_for_remorts(int level, int count, long *xp, long *gold)
{
    observed_remorts = count;
    cost_calls++;
    if (cost_override) {
        if (cost_status) return cost_status;
        *xp = override_xp;
        *gold = override_gold;
        return 0;
    }
    if (level > 127) return 1;
    *xp = hd74_xp_for_life_next(level, count);
    *gold = *xp / 2;
    return 0;
}
#endif
/* Deliberately reordered: the handler must use spell IDs, not table indexes. */
struct {
    char *splstr;
    int splno;
    int (*splfn)();
} spllist[] = {
    {"fireball", SFIREB, NULL},
    {"vigor", SVIGOR, NULL},
    {"fortune", SFORTU, NULL},
    {"last-spell", 127, NULL},
    {"invalid-high", 128, NULL},
    {"invalid-negative", -2, NULL},
    {"@", -1, NULL},
    {"after-sentinel", SLIGHT, NULL}
};
void print(int fd, const char *format, ...)
{
    va_list args;
    size_t used = strlen(output);
    va_start(args, format);
    if (capture_room_reports && fd >= 0 && fd < PMAX) {
        va_list copied;
        size_t len = strlen(room_reports[fd]);
        va_copy(copied, args);
        vsnprintf(room_reports[fd] + len, sizeof(room_reports[fd]) - len, format, copied);
        va_end(copied);
    }
    vsnprintf(output + used, sizeof(output) - used, format, args);
    va_end(args);
}
int hd_scrolls(creature *player, cmd *command)
{
    assert(player && command && command->num == 2);
    assert(!strcmp(command->str[1], "scrolls"));
    scroll_delegations++;
    print(player->fd, "SCROLL DELEGATE\n");
    return 0;
}
/* The party roster is exercised by the dedicated reward integration tests. */
void hd_party_status(creature *player) { print(player->fd, "Party: Solo (not grouped).\n"); }

static void contains(const char *text)
{
    if (!strstr(output, text)) { fprintf(stderr, "Expected %s in:\n%s\n", text, output); exit(1); }
    checks++;
}
static void excludes(const char *text)
{
    if (strstr(output, text)) { fprintf(stderr, "Unexpected %s in:\n%s\n", text, output); exit(1); }
    checks++;
}
static void invoke(creature *player, const char *words, int (*handler)(creature *, cmd *))
{
    cmd command;
    creature original = *player;
    room location;
    int has_room = player->parent_rom != NULL;
    char copy[256], *part;
    if (has_room) location = *player->parent_rom;
    memset(&command, 0, sizeof(command));
    snprintf(copy, sizeof(copy), "%s", words);
    snprintf(command.fullstr, sizeof(command.fullstr), "%s", words);
    part = strtok(copy, " ");
    while (part && command.num < COMMANDMAX) {
        command.val[command.num] = 1;
        snprintf(command.str[command.num++], sizeof(command.str[0]), "%s", part);
        part = strtok(NULL, " ");
    }
    output[0] = '\0';
    handler(player, &command);
    assert(!memcmp(player, &original, sizeof(original)));
    if (has_room) assert(!memcmp(player->parent_rom, &location, sizeof(location)));
}
static void quest(creature *player, const char *words)
{
    invoke(player, words, hquest);
}
static void invoke_number(creature *player, const char *verb, const char *argument,
                          long number, int (*handler)(creature *, cmd *))
{
    cmd command;
    creature before = *player;
    room location;
    int has_room = player->parent_rom != NULL;
    if (has_room) location = *player->parent_rom;
    memset(&command, 0, sizeof(command));
    command.num = 2;
    command.val[0] = 1; command.val[1] = number;
    snprintf(command.str[0], sizeof(command.str[0]), "%s", verb);
    snprintf(command.str[1], sizeof(command.str[1]), "%s", argument);
    snprintf(command.fullstr, sizeof(command.fullstr), "%s %s %ld", verb, argument, number);
    output[0] = 0;
    handler(player, &command);
    assert(!memcmp(&before, player, sizeof(before)));
    if (has_room) assert(!memcmp(&location, player->parent_rom, sizeof(location)));
}
static void training_room(room *location, unsigned int class_number)
{
    unsigned int i;
    for (i = 0; i < 4; i++) {
        F_CLR(location, RTRAIN + 3 - i);
        if (class_number & (1U << i)) F_SET(location, RTRAIN + 3 - i);
    }
}
static void spell_views(creature *player)
{
    creature original = *player;
    unsigned int class_number;
    memset(player->spells, 0, sizeof(player->spells));
    player->mpcur = 2; player->mpmax = 12;
    invoke(player, "spells", spells);
    contains("Spells known: 0 | Mana: 2/12");
    contains("have not learned any spells"); contains("help study");
    excludes("  fireball\n");

    S_SET(player, SVIGOR); S_SET(player, SFORTU);
    invoke(player, "spells", spells);
    contains("Spells known: 2"); contains("  fortune\n  vigor\n");
    contains("cast <spell> [target]"); contains("help <spell>");
    excludes("  fireball\n"); excludes("last-spell");
    invoke(player, "spell", spells); contains("Spells known: 2");

    /* No class-based guesses or mana spending: report actual learned bits. */
    player->mpcur = 0;
    for (class_number = ASSASSIN; class_number <= MONK; class_number++) {
        player->class = class_number;
        invoke(player, "spells", spells);
        contains("Spells known: 2 | Mana: 0/12");
        contains("Known spells still require");
    }
    player->class = DM;
    invoke(player, "spells", spells); contains("Spells known: 2");

    /* Ignore unregistered bits, invalid IDs and entries after the sentinel. */
    memset(player->spells, 0xff, sizeof(player->spells));
    invoke(player, "spells", spells);
    contains("Spells known: 4");
    contains("  fireball\n  fortune\n  last-spell\n  vigor\n");
    excludes("invalid-"); excludes("after-sentinel");
    invoke(player, "spells fireball", spells);
    contains("Usage: spells"); excludes("YOUR KNOWN SPELLS");
    scroll_delegations = 0;
    invoke(player, "spells scrolls", spells); contains("SCROLL DELEGATE");
    assert(scroll_delegations == 1);
    invoke(player, "spell scrolls", spells); contains("SCROLL DELEGATE");
    assert(scroll_delegations == 2);
    invoke(player, "spells scrolls extra", spells); contains("Usage: spells");
    invoke(player, "spell scrolls extra", spells); contains("Usage: spells");
    invoke(player, "spells scroll", spells); contains("Usage: spells");
    assert(scroll_delegations == 2);
    invoke_number(player, "spells", "scrolls", 2, spells); contains("Usage: spells");
    invoke_number(player, "spell", "scrolls", 0, spells); contains("Usage: spells");
    invoke_number(player, "spells", "scrolls", -1, spells); contains("Usage: spells");
    assert(scroll_delegations == 2);
    invoke_number(player, "spell", "scrolls", 1, spells); contains("SCROLL DELEGATE");
    assert(scroll_delegations == 3);
    checks += 3;
    *player = original;
}
static void player_views(creature *player, room *location)
{
    creature original = *player;
    room original_room = *location;
    unsigned int i;
    player->parent_rom = location;
    player->class = FIGHTER; player->level = 1;
    player->hpcur = 7; player->hpmax = 22;
    player->mpcur = 2; player->mpmax = 5;
    player->experience = 123; player->gold = 100;
    output[0] = 0; hd_who_progress(player->fd, player);
    contains("Lv:1");
#ifdef HD74_PRIVATE_NATIVE
    contains("R:2");
    remorts = 0; output[0] = 0; hd_who_progress(player->fd, player); contains("R:0");
    remorts = 7; output[0] = 0; hd_who_progress(player->fd, player); contains("R:7");
    remorts = -1; output[0] = 0; hd_who_progress(player->fd, player); contains("R:?");
    remorts = 2;
#else
    contains("R:?");
#endif

    F_SET(player, PSECOK);
    training_room(location, FIGHTER);

    invoke(player, "hprofile status", hprofile);
    contains("STATUS - Tester | Level 1 | Fighter");
    contains("HP 7/22 | MP 2/5"); contains("XP 123 | Gold 100");
    contains("Chronicle: 10/128 places | 4/4 badges");
    invoke(player, "hprofile unknown", hprofile); contains("Usage:");

    invoke(player, "hclass progress", hclass);
    contains("XP: 123 / 512 required; 389 more needed.");
    contains("Gold: 100 / 256 cost; 156 more needed.");
    contains("Training room: matches your class"); excludes("Ready:");
    player->experience = 512; player->gold = 256;
    for (i = 1; i <= 10; i++) {
        player->class = i; training_room(location, i);
        invoke(player, "hclass progress", hclass); contains("Ready: use train here");
    }
    player->class = FIGHTER; training_room(location, FIGHTER);
    player->gold = 255;
    invoke(player, "hclass progress", hclass); contains("1 more needed."); excludes("Ready:");
    player->gold = 256; player->experience = 511;
    invoke(player, "hclass progress", hclass); contains("XP: 511 / 512 required; 1 more needed."); excludes("Ready:");
    player->experience = 512;
    training_room(location, MAGE);
    invoke(player, "hclass progress", hclass); contains("find your class's training room"); excludes("Ready:");
    player->parent_rom = NULL;
    invoke(player, "hclass progress", hclass); contains("find your class's training room"); excludes("Ready:");
    player->parent_rom = location; training_room(location, FIGHTER);
    F_SET(player, PBLIND);
    invoke(player, "hclass progress", hclass); contains("blocked while you are blind"); excludes("Ready:");
    F_CLR(player, PBLIND); F_CLR(player, PSECOK);
    invoke(player, "hclass progress", hclass); contains("approval is pending"); excludes("Ready:");
    F_SET(player, PSECOK);

    player->level = 24;
    invoke(player, "hclass progress", hclass); contains("8874375 required"); contains("4437187 cost");
    player->level = 25;
    invoke(player, "hclass progress", hclass); contains("375000000 required"); contains("187500000 cost");
    player->level = 127;
    invoke(player, "hclass progress", hclass); contains("1905000000 required");
    player->level = (char)255;
    invoke(player, "hclass progress", hclass);
#ifdef HD74_PRIVATE_NATIVE
    contains("No further level training");
#else
    contains("supported range");
#endif
    excludes("Ready:");
    player->level = 0;
    invoke(player, "hclass progress", hclass); contains("level 1 or above");
    player->level = 1; player->class = DM;
    invoke(player, "hclass progress", hclass); contains("playable classes");
    invoke(player, "hprofile status", hprofile); contains("Other class");
    player->class = (char)255;
    invoke(player, "hclass progress", hclass); contains("playable classes");
    player->class = FIGHTER; player->experience = -1;
    invoke(player, "hclass progress", hclass); contains("unavailable for these character values");
    player->experience = 512; player->gold = -1;
    invoke(player, "hclass progress", hclass); contains("unavailable for these character values");
    player->gold = 256; needed_exp[0] = -1;
    invoke(player, "hclass progress", hclass); contains("unavailable for these character values");
    needed_exp[0] = 512;

    invoke(player, "hcommands mobile", hcommands); contains("MOBILE COMMANDS"); contains("ne nw se sw u d"); contains("Score: sc");
    invoke(player, "hcommands social", hcommands); contains("SOCIAL COMMANDS"); contains("lose - stop following your leader"); contains("group or party - show your group leader and all members");
    invoke(player, "hcommands unknown", hcommands); contains("Usage:");
    *player = original; *location = original_room;
}

static void write_hall(int number, unsigned int class_number, const char *name,
                       int low, int high)
{
    char path[200];
    room hall;
    FILE *file;
    memset(&hall, 0, sizeof(hall));
    hall.rom_num = number;
    hall.lolevel = low;
    hall.hilevel = high;
    snprintf(hall.name, sizeof(hall.name), "%s", name);
    training_room(&hall, class_number);
    snprintf(path, sizeof(path), "%s/r%05d", ROOMPATH, number);
    file = fopen(path, "wb"); assert(file);
    assert(fwrite(&hall, sizeof(hall), 1, file) == 1);
    assert(fclose(file) == 0);
}

static void trainer_views(creature *player, room *location)
{
    creature original = *player;
    room original_room = *location, before_hall, after_hall;
    FILE *file;
    assert(mkdir(ROOMPATH, 0700) == 0);
    player->parent_rom = location;
    player->class = FIGHTER; player->level = 3;
    player->experience = 2048; player->gold = 1024;
    F_SET(player, PSECOK);
    training_room(location, FIGHTER); location->rom_num = 2270;

    invoke(player, "hclass trainer", hclass);
    contains("Ready: use train here");
    contains("LISTED CLASS TRAINING HALLS - Fighter");
    contains("No training hall is listed for your class");
    write_hall(1938, ASSASSIN, "Assassin Practice Hall", 0, 0);
    write_hall(3939, MAGE, "Mage Study Hall", 0, 0);
    write_hall(2270, FIGHTER, "Fighter Practice Hall", 2, 10);
    write_hall(1812, FIGHTER, "Advanced Fighter Hall", 20, 0);
    write_hall(3595, FIGHTER, "Novice Fighter Hall", 0, 5);
    write_hall(3976, FIGHTER, "Open Fighter Hall", 0, 0);

    file = fopen(ROOMPATH "/r02270", "rb"); assert(file);
    assert(fread(&before_hall, sizeof(before_hall), 1, file) == 1); assert(fclose(file) == 0);
    invoke(player, "hclass trainers", hclass);
    contains("Fighter Practice Hall (entry levels 2-10) - you are here");
    contains("Advanced Fighter Hall (entry level 20 or above)");
    contains("Novice Fighter Hall (entry through level 5)");
    contains("Open Fighter Hall\n");
    excludes("Assassin Practice Hall"); excludes("Mage Study Hall");
    excludes("No training hall");
    file = fopen(ROOMPATH "/r02270", "rb"); assert(file);
    assert(fread(&after_hall, sizeof(after_hall), 1, file) == 1); assert(fclose(file) == 0);
    assert(!memcmp(&before_hall, &after_hall, sizeof(before_hall))); checks++;

    player->class = MAGE;
    invoke(player, "hclass trainer", hclass);
    contains("Mage Study Hall"); excludes("Fighter Practice Hall"); excludes("Assassin Practice Hall");
    player->class = ASSASSIN;
    invoke(player, "hclass trainer", hclass);
    contains("Assassin Practice Hall"); excludes("Mage Study Hall");
    player->class = BARD;
    invoke(player, "hclass trainer", hclass);
    contains("No training hall is listed for your class. Ask staff for guidance.");
    excludes("Open Fighter Hall");

    /* Reassignment, a missing file, and invalid headers must disappear on
     * the next read. A symlink and FIFO must not be followed or opened. */
    player->class = FIGHTER;
    assert(unlink(ROOMPATH "/r01812") == 0);
    assert(unlink(ROOMPATH "/r03595") == 0);
    assert(symlink("r02270", ROOMPATH "/r03595") == 0);
    file = fopen(ROOMPATH "/r03976", "wb"); assert(file);
    assert(fwrite("short", 5, 1, file) == 1); assert(fclose(file) == 0);
    write_hall(1938, FIGHTER, "Wrong Identifier Hall", 0, 0);
    file = fopen(ROOMPATH "/r01938", "r+b"); assert(file);
    assert(fread(&after_hall, sizeof(after_hall), 1, file) == 1);
    after_hall.rom_num = 1939; rewind(file);
    assert(fwrite(&after_hall, sizeof(after_hall), 1, file) == 1); assert(fclose(file) == 0);
    write_hall(3939, FIGHTER, "Invalid\033Hall", 0, 0);
    invoke(player, "hclass trainer", hclass);
    contains("Fighter Practice Hall");
    excludes("Advanced Fighter Hall"); excludes("Novice Fighter Hall");
    excludes("Open Fighter Hall"); excludes("Wrong Identifier Hall"); excludes("Invalid");

    write_hall(1938, FIGHTER, "Invalid Range Hall", 10, 2);
    write_hall(3939, FIGHTER, "Negative Range Hall", -1, 0);
    write_hall(2270, MAGE, "Reassigned Hall", 0, 0);
    assert(unlink(ROOMPATH "/r01812") == -1);
    assert(mkfifo(ROOMPATH "/r01812", 0600) == 0);
    invoke(player, "hclass trainer", hclass);
    contains("No training hall is listed for your class");
    excludes("Invalid Range Hall"); excludes("Negative Range Hall"); excludes("Reassigned Hall");

    /* Every academy hall has the native class flags, even when the
     * original directory contains restricted halls or absent records. */
    {
        static const char *const classes[] = {
            "Assassin","Barbarian","Cleric","Fighter","Mage","Paladin","Ranger","Thief","Bard","Monk"
        };
        char names[10][80], expected[120];
        unsigned int n;
        write_hall(8971, 0, "Oceancrest Training Academy", 0, 0);
        for (n=1; n<=10; ++n) {
            snprintf(names[n-1], sizeof names[n-1], "Oceancrest %s Training Hall", classes[n-1]);
            write_hall(8971+n, n, names[n-1], 0, 0);
        }
        for (n=1; n<=10; ++n) {
            unsigned int other;
            player->class=n;
            training_room(location,n); location->rom_num=8971+n;
            invoke(player,"hclass trainer",hclass);
            snprintf(expected,sizeof expected,"%s - you are here",names[n-1]);
            contains(expected);
            contains("go academy, then go");
            contains("Training room: matches your class");
            for (other=1;other<=10;++other) if (other!=n) excludes(names[other-1]);
        }
        player->class=FIGHTER;
    }
    invoke(player, "hclass trainer extra", hclass); contains("Usage: hclass"); excludes("LISTED CLASS");
    invoke(player, "hclass progress extra", hclass); contains("Usage: hclass"); excludes("TRAINING PROGRESS");
    invoke(player, "hclass mage extra", hclass); contains("Usage: hclass"); excludes("Mage:");
    invoke_number(player, "hclass", "trainer", 2, hclass); contains("Usage: hclass"); excludes("LISTED CLASS");
    invoke_number(player, "hclass", "progress", 0, hclass); contains("Usage: hclass"); excludes("TRAINING PROGRESS");
    invoke_number(player, "hclass", "mage", -1, hclass); contains("Usage: hclass"); excludes("Mage:");
    *player = original; *location = original_room;
}

#ifdef HD74_PRIVATE_NATIVE
static void private_training_views(creature *player, room *location)
{
    creature original = *player;
    room original_room = *location;
    int calls_before;
    player->parent_rom = location;
    player->class = FIGHTER; player->level = 7;
    player->experience = 1000; player->gold = 36;
    F_SET(player, PSECOK);
    training_room(location, FIGHTER);
    remorts = 4; cost_override = 1; cost_status = 0;
    override_xp = 700; override_gold = 37;
    calls_before = cost_calls;
    invoke(player, "hclass progress", hclass);
    contains("XP: 1000 / 700 required; 0 more needed.");
    contains("Gold: 36 / 37 cost; 1 more needed.");
    excludes("350 cost"); excludes("Ready:");
    assert(cost_calls == calls_before + 1 && observed_remorts == 4); checks++;
    player->gold = 37;
    invoke(player, "hclass progress", hclass);
    contains("Ready: use train here");
    assert(player->experience == 1000 && player->gold == 37); checks++;
    cost_status = 1;
    invoke(player, "hclass progress", hclass);
    contains("No further level training is available for your current life.");
    contains("help remort"); excludes("Ready:"); excludes("Gold:");
    cost_status = 0; override_gold = -1;
    invoke(player, "hclass progress", hclass); contains("unavailable for these character values");
    override_gold = 37; override_xp = -1;
    invoke(player, "hclass progress", hclass); contains("unavailable for these character values");
    cost_override = 0; remorts = 2;
    *player = original; *location = original_room;
}
#endif
static void report_views(creature *player)
{
    creature original = *player;
    player->hpcur = 8; player->hpmax = 14;
    player->mpcur = 2; player->mpmax = 5;
    player->armor = 87;
    invoke(player, "report", hd_report);
    contains("Status: 8/14 HP | 2/5 MP | AC 8 | XP to level: 56\n");
    excludes("\033");
    player->level = 3;
    player->experience = 1048;
    F_SET(player, PANSIC);
    invoke(player, "repo", hd_report);
    contains("\033[32mStatus:\033[0m 8/14 HP | 2/5 MP | AC 8 | XP to level: 1,000\n");
    F_CLR(player, PANSIC);
    player->level = 1;
    player->experience = 511;
    invoke(player, "report", hd_report); contains("XP to level: 1\n");
    player->experience = 512;
    invoke(player, "report", hd_report); contains("XP to level: 0\n");
    player->experience = 513;
    invoke(player, "repo", hd_report); contains("XP to level: -1\n");
    player->experience = 600;
    invoke(player, "repo", hd_report); contains("XP to level: -88\n");
    player->experience = 1000;
    invoke(player, "report", hd_report); contains("XP to level: -488\n");
    player->experience = 1512;
    F_SET(player, PANSIC);
    invoke(player, "repo", hd_report);
    contains("\033[32mStatus:\033[0m 8/14 HP | 2/5 MP | AC 8 | XP to level: -1,000\n");
    F_CLR(player, PANSIC);
    player->experience = 2147483647L;
    invoke(player, "report", hd_report); contains("XP to level: -2,147,483,135\n");
    assert(player->experience == 2147483647L && player->level == 1);
    player->experience = -1;
    invoke(player, "report", hd_report); contains("XP to level: unavailable\n");
    player->experience = 600;
    player->level = 25;
    invoke(player, "report", hd_report); contains("XP to level: 374,999,400\n");
    player->level = 0;
    invoke(player, "report", hd_report); contains("XP to level: unavailable\n");
    invoke(player, "report extra", hd_report); contains("Usage: report\n"); excludes("Status:");
    *player = original;
}

static void room_report_views(void)
{
    room here = {0}, away = {0};
    creature sender = {0}, plain = {0}, color = {0}, outsider = {0}, gone = {0}, monster = {0};
    creature plain_before, color_before, outsider_before;
    ctag members[8] = {{0}};
    creature *occupants[] = {&sender, &plain, &color, &plain, &outsider, &gone, &monster, NULL};
    unsigned int i;
    here.rom_num = 1005; away.rom_num = 1006;
    strcpy(sender.name, "Reporter");
    sender.type = plain.type = color.type = outsider.type = gone.type = PLAYER;
    monster.type = MONSTER;
    sender.fd = 3; plain.fd = 4; color.fd = 5; outsider.fd = 6; gone.fd = -1; monster.fd = 7;
    sender.parent_rom = plain.parent_rom = color.parent_rom = gone.parent_rom = monster.parent_rom = &here;
    outsider.parent_rom = &away;
    sender.level = 1; sender.experience = 1000;
    sender.hpcur = 8; sender.hpmax = 14; sender.mpcur = 2; sender.mpmax = 5; sender.armor = 87;
    F_SET(&color, PANSIC);
    for (i = 0; i < 8; i++) {
        members[i].crt = occupants[i];
        if (i+1 < 8) members[i].next_tag = &members[i+1];
    }
    here.first_ply = members;
    plain_before = plain; color_before = color; outsider_before = outsider;
    capture_room_reports = 1;
    memset(room_reports, 0, sizeof(room_reports));
    invoke(&sender, "report", hd_report);
    assert(!strcmp(room_reports[3], "Status: 8/14 HP | 2/5 MP | AC 8 | XP to level: -488\n")); checks++;
    assert(!strcmp(room_reports[4], "Reporter reports: Status: 8/14 HP | 2/5 MP | AC 8 | XP to level: -488\n")); checks++;
    assert(!strcmp(room_reports[5], "Reporter reports: \033[32mStatus:\033[0m 8/14 HP | 2/5 MP | AC 8 | XP to level: -488\n")); checks++;
    assert(!room_reports[6][0] && !room_reports[7][0]); checks++;
    F_SET(&sender, PANSIC);
    memset(room_reports, 0, sizeof(room_reports));
    invoke(&sender, "repo", hd_report);
    assert(!strcmp(room_reports[3], "\033[32mStatus:\033[0m 8/14 HP | 2/5 MP | AC 8 | XP to level: -488\n")); checks++;
    assert(!strcmp(room_reports[4], "Reporter reports: Status: 8/14 HP | 2/5 MP | AC 8 | XP to level: -488\n")); checks++;
    assert(!strcmp(room_reports[5], "Reporter reports: \033[32mStatus:\033[0m 8/14 HP | 2/5 MP | AC 8 | XP to level: -488\n")); checks++;
    assert(!room_reports[6][0] && !room_reports[7][0]); checks++;
    memset(room_reports, 0, sizeof(room_reports));
    invoke(&sender, "report extra", hd_report);
    assert(!strcmp(room_reports[3], "Usage: report\n") && !room_reports[4][0] && !room_reports[5][0]); checks++;
    assert(!memcmp(&plain, &plain_before, sizeof plain) && !memcmp(&color, &color_before, sizeof color)
           && !memcmp(&outsider, &outsider_before, sizeof outsider)); checks++;
    capture_room_reports = 0;
}

static void kista_views(void)
{
    creature player = {0}, returning = {0};
    room location = {0};
    strcpy(player.name, "Surveyor");
    player.parent_rom = &location;
    quest(&player, "hquest accept kista-pennant"); contains("At Kista Stables");
    location.rom_num = 8946;
    quest(&player, "hquest recover kista-pennant"); contains("At Kista Stables"); excludes("You free");
    assert(access("hollowdeep-data/surveyor.kista", F_OK) != 0);
    location.rom_num = 8940;
    quest(&player, "hquest accept kista-pennant"); contains("Accepted: Kista Expedition");
    quest(&player, "hquest recover kista-pennant"); contains("Take the ridge or stream route"); excludes("You free");
    location.rom_num = 2002;
    quest(&player, "hquest claim kista-pennant"); contains("Take the ridge or stream route"); excludes("You return");
    location.rom_num = 8946;
    quest(&player, "hquest recover kista-pennant"); contains("You free your survey pennant");
    quest(&player, "hquest recover kista-pennant"); contains("Pennant recovered"); excludes("You free");

    strcpy(returning.name, "Surveyor");
    returning.parent_rom = &location;
    quest(&returning, "hquest kista-pennant"); contains("Pennant recovered");
    quest(&returning, "hquest journal ready"); contains("Pennant recovered");
    quest(&returning, "hquest next"); contains("Pennant recovered");
    quest(&returning, "hquest claim kista-pennant"); contains("Return to Kista Stables"); excludes("You return");
    location.rom_num = 2002;
    quest(&returning, "hquest claim kista-pennant"); contains("You return the pennant and earn");
    quest(&player, "hquest claim kista-pennant"); contains("Kista Expedition complete"); excludes("You return");
    invoke(&returning, "hprofile", hprofile); contains("Badge: Kista Trailfinder");
    assert(access("hollowdeep-data/surveyor.journal", F_OK) != 0);
    strcpy(returning.name, "Another");
    quest(&returning, "hquest kista-pennant"); contains("At Kista Stables"); excludes("complete");
}

int main(int argc, char **argv)
{
    creature player;
    room location;
    cmd command;
    FILE *file;
    int i;
    assert(argc == 2 && chdir(argv[1]) == 0);
    memset(&player, 0, sizeof(player)); memset(&location, 0, sizeof(location)); memset(&command, 0, sizeof(command));
    strcpy(player.name, "Tester"); player.level = 1; player.class = FIGHTER; player.fd = 1; player.parent_rom = &location;
    player.gold = 123; player.experience = 456;
    report_views(&player);
    room_report_views();
    kista_views();

    quest(&player, "hquest next"); contains("hquest accept first-steps");
    assert(access("hollowdeep-data/tester.journal", F_OK) != 0); checks++;
    quest(&player, "hquest survey"); contains("Accept a chronicle first");
    quest(&player, "hquest claim first-steps"); contains("Accept this chronicle");
    quest(&player, "hquest accept first-steps"); contains("Accepted:");
    quest(&player, "hquest next"); contains("Remaining: 3 places; 0 levels.");
    quest(&player, "hquest journal active"); contains("Survey 3 more"); excludes("hquest accept");
    quest(&player, "hquest claim first-steps"); contains("Not complete");
    for (i = 1; i <= 3; i++) { location.rom_num = i; quest(&player, "hquest survey"); contains("Unique places:"); }
    quest(&player, "hquest survey"); contains("already in your chronicle");
    location.rom_num = 0; quest(&player, "hquest survey"); contains("cannot survey"); location.rom_num = 3;
    quest(&player, "hquest next"); contains("Ready to claim"); contains("hquest claim first-steps");
    quest(&player, "hquest journal ready"); contains("hquest claim first-steps");
    quest(&player, "hquest claim first-steps"); contains("Wayfarer badge");
    quest(&player, "hquest journal completed"); contains("Wayfarer"); excludes("hquest claim");
    quest(&player, "hquest claim first-steps"); contains("already earned");
    output[0] = '\0'; hprofile(&player, &command); contains("Badge: Wayfarer"); contains("Recorded places: 3");
    strcpy(player.name, "Second"); output[0] = '\0'; hprofile(&player, &command); contains("No badges yet"); contains("Recorded places: 0"); strcpy(player.name, "Tester");
    assert(player.gold == 123 && player.experience == 456); checks++;
    quest(&player, "hquest accept apprentice"); contains("Accepted:");
    quest(&player, "hquest next"); contains("Remaining: 0 places; 2 levels."); contains("hclass progress");
    quest(&player, "hquest claim apprentice"); contains("Not complete");
    player.level = 3;
    quest(&player, "hquest claim apprentice"); contains("Adept badge");
    quest(&player, "hquest accept mapmaker"); contains("Accepted:");
    for (i = 4; i <= 10; i++) { location.rom_num = i; quest(&player, "hquest survey"); contains("Unique places:"); }
    quest(&player, "hquest claim mapmaker"); contains("Pathfinder badge");
    quest(&player, "hquest accept veteran"); contains("Accepted:");
    quest(&player, "hquest claim veteran"); contains("Not complete");
    player.level = 5;
    quest(&player, "hquest claim veteran"); contains("Veteran badge");
    quest(&player, "hquest status"); contains("first-steps"); contains("[claimed]");
    quest(&player, "hquest next"); contains("All chronicles are complete");

    /* Restart-style access: a fresh creature uses the journal on disk. */
    memset(&player, 0, sizeof(player)); strcpy(player.name, "Tester"); player.level = 5; player.class = MAGE;
    quest(&player, "hquest claim veteran"); contains("already earned");
    quest(&player, "hquest accept missing"); contains("Choose a quest ID");
    quest(&player, "hquest survey"); contains("cannot survey");
    output[0] = '\0'; hclass(&player, &command); contains("Mage:"); contains("enough experience and gold");
    output[0] = '\0'; hcommands(&player, &command); contains("hquest"); contains("flee can drop");
    player_views(&player, &location);
    spell_views(&player);
    trainer_views(&player, &location);
#ifdef HD74_PRIVATE_NATIVE
    private_training_views(&player, &location);
#endif

    /* Bad journals are rejected, and symlinks are never followed. */
    file = fopen("hollowdeep-data/tester.journal", "w"); assert(file); fputs("HOLLOWDEEP 1 1 1 2\n1\n1\n", file); fclose(file);
    quest(&player, "hquest survey"); contains("could not be read or saved");
    file = fopen("hollowdeep-data/tester.journal", "r"); assert(file); { char buffer[80]; assert(fgets(buffer, sizeof(buffer), file)); assert(strstr(buffer, "1 1 1 2")); } fclose(file); checks++;
    assert(unlink("hollowdeep-data/tester.journal") == 0);
    file = fopen("outside", "w"); assert(file); fputs("unchanged", file); fclose(file);
    assert(symlink("../outside", "hollowdeep-data/tester.journal") == 0);
    quest(&player, "hquest accept first-steps"); contains("could not be read or saved");
    file = fopen("outside", "r"); assert(file); { char buffer[30]; assert(fgets(buffer, sizeof(buffer), file)); assert(!strcmp(buffer, "unchanged")); } fclose(file); checks++;
    strcpy(player.name, "../outside"); quest(&player, "hquest accept first-steps"); contains("could not be read or saved");
    memset(player.name, 'A', sizeof(player.name)); quest(&player, "hquest"); contains("could not be read or saved");
#ifdef HD74_PRIVATE_NATIVE
    printf("%d private-progression extension behavior checks passed.\n", checks);
#else
    printf("%d portable extension behavior checks passed.\n", checks);
#endif
    return 0;
}
