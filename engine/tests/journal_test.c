/* Quest journal views use real Chronicle files and a bounded bounty delegate.
 * The bounty module's own suite tests its transactions; this harness proves
 * that the journal cannot request those mutations or edit Chronicle data.
 */
#include "mstruct.h"
#include "hollowdeep.h"
#include <assert.h>
#include <dirent.h>
#include <errno.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

long needed_exp[MAXALVL];
struct { char *splstr; int splno; int (*splfn)(); } spllist[] = {{"@", -1, NULL}};
static char output[20000], delegated[256];
static unsigned checks, bounty_calls;
static int disconnect_bounty;
static creature hero;
static room location;

#define CHECK(value) do { if (!(value)) { \
    fprintf(stderr, "FAIL %s:%d: %s\n%s\n", __FILE__, __LINE__, #value, output); \
    exit(1); } ++checks; } while (0)

void print(int fd, const char *format, ...)
{
    va_list args;
    size_t used = strlen(output);
    (void)fd;
    CHECK(used < sizeof output - 1);
    va_start(args, format);
    vsnprintf(output + used, sizeof output - used, format, args);
    va_end(args);
}

void hd_party_status(creature *player) { print(player->fd, "Party: Solo (not grouped).\n"); }

int hd_scrolls(creature *player, cmd *command)
{
    (void)player; (void)command;
    return 0;
}

int hd_bounty(creature *player, cmd *command)
{
    CHECK(player == &hero);
    CHECK(!strcmp(player->name, "Tester"));
    CHECK(command->num >= 1 && command->num <= 3);
    CHECK(!strcmp(command->str[0], "bounty"));
    CHECK(command->num == 1 || !strcmp(command->str[1], "active") ||
          !strcmp(command->str[1], "history") || !strcmp(command->str[1], "info"));
    CHECK(command->num != 3 || !strcmp(command->str[1], "info"));
    CHECK(command->num == 3 || !command->str[2][0]);
    ++bounty_calls;
    strcpy(delegated, command->fullstr);
    print(player->fd, "BOUNTY READ: %s\n", command->fullstr);
    return disconnect_bounty ? DISCONNECT : 0;
}

static uint64_t add_bytes(uint64_t state, const void *bytes, size_t count)
{
    const unsigned char *p = bytes;
    while (count--) { state ^= *p++; state *= UINT64_C(1099511628211); }
    return state;
}

/* Hash all fixture directory entries and regular contents, without following
 * symlinks. A read command may not create a journal or change either record.
 */
static uint64_t files_snapshot(void)
{
    struct stat st;
    struct dirent *entry;
    DIR *directory;
    uint64_t total = 0;
    if (lstat("hollowdeep-data", &st) < 0) {
        CHECK(errno == ENOENT);
        return 0;
    }
    if (S_ISLNK(st.st_mode)) return UINT64_C(7);
    CHECK(S_ISDIR(st.st_mode));
    directory = opendir("hollowdeep-data");
    CHECK(directory != NULL);
    while ((entry = readdir(directory)) != NULL) {
        char path[256], bytes[4096];
        uint64_t hash = UINT64_C(1469598103934665603);
        FILE *file;
        size_t count;
        ssize_t length;
        if (!strcmp(entry->d_name, ".") || !strcmp(entry->d_name, "..")) continue;
        CHECK(snprintf(path, sizeof path, "hollowdeep-data/%s", entry->d_name) < (int)sizeof path);
        CHECK(lstat(path, &st) == 0);
        hash = add_bytes(hash, entry->d_name, strlen(entry->d_name));
        hash = add_bytes(hash, &st.st_mode, sizeof st.st_mode);
        if (S_ISREG(st.st_mode)) {
            file = fopen(path, "rb"); CHECK(file != NULL);
            while ((count = fread(bytes, 1, sizeof bytes, file)) != 0) hash = add_bytes(hash, bytes, count);
            CHECK(!ferror(file)); CHECK(fclose(file) == 0);
        } else if (S_ISLNK(st.st_mode)) {
            length = readlink(path, bytes, sizeof bytes);
            CHECK(length >= 0); hash = add_bytes(hash, bytes, (size_t)length);
        } else CHECK(S_ISFIFO(st.st_mode));
        total ^= hash;
    }
    CHECK(closedir(directory) == 0);
    return total ^ UINT64_C(1);
}

static int invoke_command(creature *player, cmd *command)
{
    uint64_t before = files_snapshot();
    creature saved;
    room saved_room = location;
    unsigned previous_calls = bounty_calls;
    int result;
    if (player) saved = *player;
    output[0] = delegated[0] = 0;
    result = hd_journal(player, command);
    CHECK(files_snapshot() == before);
    if (player) CHECK(!memcmp(player, &saved, sizeof saved));
    CHECK(!memcmp(&location, &saved_room, sizeof location));
#ifndef HD_JOURNAL_BOUNTIES
    CHECK(bounty_calls == previous_calls);
#else
    (void)previous_calls;
#endif
    return result;
}

static int invoke(const char *words)
{
    cmd command;
    memset(&command, 0, sizeof command);
    CHECK(strlen(words) < sizeof command.fullstr);
    strcpy(command.fullstr, words);
    /* Intentionally do not provide parser-generated fields: fullstr is the
     * complete and authoritative input, even when native fields truncate.
     */
    return invoke_command(&hero, &command);
}

static void contains(const char *text) { CHECK(strstr(output, text) != NULL); }
static void excludes(const char *text) { CHECK(strstr(output, text) == NULL); }

static void fixture(const char *path, const char *contents)
{
    FILE *file = fopen(path, "w");
    CHECK(file != NULL); CHECK(fputs(contents, file) >= 0); CHECK(fclose(file) == 0);
}

static void quest(const char *words)
{
    cmd command;
    char copy[256], *token;
    memset(&command, 0, sizeof command);
    strcpy(command.fullstr, words); strcpy(copy, words);
    token = strtok(copy, " ");
    while (token) {
        CHECK(command.num < COMMANDMAX && strlen(token) < sizeof command.str[0]);
        strcpy(command.str[command.num], token); command.val[command.num++] = 1;
        token = strtok(NULL, " ");
    }
    output[0] = 0;
    CHECK(hquest(&hero, &command) == 0);
}

static void missing_and_existing_progress(void)
{
    invoke("journal"); contains("No active Chronicles"); contains("No active Kista Expedition");
    CHECK(access("hollowdeep-data", F_OK) < 0);
    invoke("journal available"); contains("first-steps"); contains("kista-pennant");
    contains("Remaining for completion: 3 places; 2 levels.");
    CHECK(access("hollowdeep-data", F_OK) < 0);
    invoke("hjournal hint apprentice"); contains("You may accept before reaching the completion level");
    invoke("journal completed"); contains("No completed Chronicles"); contains("without dates");
    CHECK(access("hollowdeep-data", F_OK) < 0);

    quest("hquest accept first-steps");
    invoke("journal active"); contains("first-steps"); contains("[ACTIVE]"); excludes("apprentice -");
    location.rom_num = 101; quest("hquest survey");
    location.rom_num = 102; quest("hquest survey");
    invoke("journal info first-steps"); contains("Progress: 2/3 places"); contains("1 places; 0 levels");
    invoke("journal hint first-steps"); contains("each real room counts once");
    location.rom_num = 103; quest("hquest survey");
    invoke("journal"); contains("READY TO CLAIM"); contains("hquest claim first-steps");
    quest("hquest claim first-steps");
    invoke("journal active"); excludes("first-steps -");
    invoke("journal completed"); contains("first-steps - Beyond the threshold [COMPLETED]"); contains("Wayfarer badge");
    invoke("journal available"); excludes("first-steps -"); contains("apprentice -");
    quest("hquest accept apprentice");
    invoke("journal active"); contains("Progress: 3/3 places; level 1/3"); contains("0 places; 2 levels");
    invoke("journal hint apprentice"); contains("hclass trainer");
    hero.level = 3;
    invoke("journal info apprentice"); contains("READY TO CLAIM");
    quest("hquest claim apprentice");
    hero.level = 1;
    invoke("journal info apprentice"); contains("[COMPLETED]"); excludes("Remaining");

    /* A fresh creature uses the same persisted sidecars, as after reconnect. */
    memset(&hero, 0, sizeof hero);
    strcpy(hero.name, "Tester"); hero.fd = 1; hero.level = 1; hero.class = FIGHTER;
    hero.parent_rom = &location;
    invoke("journal completed"); contains("Wayfarer badge"); contains("Adept badge");
    fixture("hollowdeep-data/other.journal", "HOLLOWDEEP 1 15 15 10\n1\n2\n3\n4\n5\n6\n7\n8\n9\n10\n");
    invoke("journal info other"); excludes("Veteran badge");

    /* Shared room totals can exceed a short objective but its bar is capped. */
    fixture("hollowdeep-data/tester.journal", "HOLLOWDEEP 1 1 0 4\n1\n2\n3\n4\n");
    invoke("journal info first-steps"); contains("Progress: 3/3 places"); excludes("4/3");
}

static void expedition_and_partial_errors(void)
{
    invoke("journal info kista-pennant"); contains("[AVAILABLE]");
    invoke("journal hint kista-pennant"); contains("trailhead is down from Kista Stables");
    location.rom_num = 2002; quest("hquest accept kista-pennant");
    invoke("journal active"); contains("recover the missing pennant");
    invoke("journal hint kista-pennant"); contains("ridge and stream routes");
    location.rom_num = 8946; quest("hquest recover kista-pennant");
    invoke("journal info kista-pennant"); contains("READY TO CLAIM"); contains("Return to Kista Stables");
    invoke("journal hint kista-pennant"); contains("then go up to Kista Stables");
    location.rom_num = 2002; quest("hquest claim kista-pennant");
    invoke("journal completed"); contains("Kista Trailfinder badge");
    invoke("journal active"); excludes("kista-pennant -");

    fixture("hollowdeep-data/tester.journal", "HOLLOWDEEP 1 1 1 2\n1\n1\n");
    invoke("journal completed"); contains("Chronicle progress could not be read"); contains("Kista Trailfinder badge");
    excludes("No completed Chronicles");
    fixture("hollowdeep-data/tester.journal", "HOLLOWDEEP 1 1 1 3\n1\n2\n3\n");
    fixture("hollowdeep-data/tester.kista", "HOLLOWDEEP 1 0 1 0\n");
    invoke("journal completed"); contains("Kista Expedition progress could not be read"); contains("Wayfarer badge");
    excludes("No completed Kista Expedition");
    CHECK(unlink("hollowdeep-data/tester.kista") == 0);
    CHECK(symlink("../outside", "hollowdeep-data/tester.kista") == 0);
    invoke("journal completed"); contains("Kista Expedition progress could not be read"); contains("Wayfarer badge");
    CHECK(unlink("hollowdeep-data/tester.kista") == 0);
    fixture("hollowdeep-data/tester.kista", "HOLLOWDEEP 1 1 0 1\n8945\n");
    invoke("journal info kista-pennant"); contains("could not be read"); excludes("READY TO CLAIM");
    CHECK(unlink("hollowdeep-data/tester.kista") == 0);
    CHECK(mkfifo("hollowdeep-data/tester.kista", 0600) == 0);
    invoke("journal completed"); contains("Kista Expedition progress could not be read"); contains("Wayfarer badge");
    CHECK(unlink("hollowdeep-data/tester.kista") == 0);
    fixture("hollowdeep-data/tester.kista", "HOLLOWDEEP 1 1 1 1\n8946\n");
    {
        static const char *const corrupt[] = {
            "OTHER 1 1 0 0\n", "HOLLOWDEEP 2 1 0 0\n", "HOLLOWDEEP 1 16 0 0\n",
            "HOLLOWDEEP 1 1 0 129\n", "HOLLOWDEEP 1 1 0 1\n0\n",
            "HOLLOWDEEP 1 1 0 1\n32768\n", "HOLLOWDEEP 1 1 0 1\n",
            "HOLLOWDEEP 1 1 0 0\nextra\n"
        };
        unsigned i;
        for (i = 0; i < sizeof corrupt / sizeof corrupt[0]; ++i) {
            fixture("hollowdeep-data/tester.journal", corrupt[i]);
            invoke("journal completed"); contains("Chronicle progress could not be read");
            contains("Kista Trailfinder badge"); excludes("No completed Chronicles");
        }
    }
    fixture("hollowdeep-data/tester.journal", "HOLLOWDEEP 1 1 1 3\n1\n2\n3\n");
}

static void parsing_and_delegate(void)
{
    static const char *const bad[] = {
        "", "journal claim", "journal accept first-steps", "journal active Other",
        "journal bounty Other", "journal completed Other", "journal available Other",
        "journal info", "journal hint", "journal info first-steps Other",
        "journal info ../Other", "journal\nactive", "journal\tactive",
        "journal hint first-steps;claim", "journal info abcdefghijklmnopqrstuvwxyz", "hquest active"
    };
    cmd malformed;
    unsigned i, before;
    for (i = 0; i < sizeof bad / sizeof bad[0]; ++i) {
        before = bounty_calls;
        invoke(bad[i]); contains("QUEST JOURNAL (alias: hjournal)");
        CHECK(bounty_calls == before);
    }
    memset(&malformed, 'x', sizeof malformed);
    invoke_command(&hero, &malformed); contains("QUEST JOURNAL (alias: hjournal)");
    invoke("  HJOURNAL  INFO  FIRST-STEPS  "); contains("Wayfarer badge");
    invoke("journal help"); contains("never accepts or claims");
    invoke("journal bounty");
#ifdef HD_JOURNAL_BOUNTIES
    CHECK(!strcmp(delegated, "bounty"));
    invoke("journal active"); CHECK(!strcmp(delegated, "bounty active"));
    invoke("journal completed"); CHECK(!strcmp(delegated, "bounty history"));
    invoke("journal info mansion-rats"); CHECK(!strcmp(delegated, "bounty info mansion-rats"));
    invoke("journal hint mansion-rats"); CHECK(!strcmp(delegated, "bounty info mansion-rats")); contains("Hunting hint");
    disconnect_bounty = 1;
    CHECK(invoke("journal bounty") == DISCONNECT);
    CHECK(invoke("journal") == DISCONNECT);
    excludes("journal active | journal available");
    CHECK(invoke("journal completed") == DISCONNECT);
    CHECK(invoke("journal hint mansion-rats") == DISCONNECT); excludes("Hunting hint");
    disconnect_bounty = 0;
#else
    contains("Bounty service is unavailable in this build");
    invoke("journal hint mansion-rats"); contains("Bounty service is unavailable");
#endif
    before = bounty_calls;
    hero.type = MONSTER; invoke("journal"); CHECK(!output[0]); hero.type = PLAYER;
    hero.fd = -1; invoke("journal"); CHECK(!output[0]); hero.fd = PMAX;
    invoke("journal"); CHECK(!output[0]); hero.fd = 1;
    strcpy(hero.name, "../Other"); invoke("journal"); contains("unavailable for this character");
    memset(hero.name, 'A', sizeof hero.name); invoke("journal"); contains("unavailable for this character");
    strcpy(hero.name, "Tester");
    invoke_command(NULL, NULL); CHECK(!output[0]);
    invoke_command(&hero, NULL); CHECK(!output[0]);
    CHECK(bounty_calls == before);
}

int main(int argc, char **argv)
{
    CHECK(argc == 2 && chdir(argv[1]) == 0);
    memset(&hero, 0, sizeof hero);
    strcpy(hero.name, "Tester"); hero.fd = 1; hero.level = 1; hero.class = FIGHTER;
    hero.parent_rom = &location; hero.gold = 153; hero.experience = 789;
    missing_and_existing_progress();
    expedition_and_partial_errors();
    parsing_and_delegate();
    CHECK(rename("hollowdeep-data", "saved-data") == 0);
    CHECK(symlink("saved-data", "hollowdeep-data") == 0);
    invoke("journal completed"); contains("Chronicle progress could not be read");
    contains("Kista Expedition progress could not be read"); excludes("Wayfarer badge");
    printf("%u quest journal checks passed (%s).\n", checks,
#ifdef HD_JOURNAL_BOUNTIES
           "native bounty delegation"
#else
           "portable"
#endif
    );
    return 0;
}
