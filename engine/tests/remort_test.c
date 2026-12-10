/* Exercise the real remort module, native reset math and parser, with a
 * controlled transaction boundary. No player files or live game are used. */
#ifdef HD74_PRIVATE_NATIVE
#include "hd_player_store.h"
#else
#include "mstruct.h"
#endif
#include "hollowdeep_remort.h"
#ifdef HD74_PRIVATE_NATIVE
#include "hd_remort_store.h"
#endif
#include <ctype.h>
#include <fcntl.h>
#include <limits.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

void parse(char *text, cmd *command);
void up_level(creature *player);
void compute_ac(creature *player);
void compute_thaco(creature *player);

struct {
    creature *ply;
    iobuf *io;
    extra *extr;
} Ply[PMAX];
int Tablesize = PMAX;
long Time;
static time_t clock_now;
static char output[32768];
static unsigned checks;
static int flushes;
static room training;
static iobuf connection;
static extra transient;
static object keepsake;
static otag keepsake_tag;
static creature saved_before;
static int socket_fds[2] = {-1, -1};

#define CHECK(test) do { if (!(test)) { \
    fprintf(stderr, "FAIL %s:%d: %s\nOutput:\n%s\n", __FILE__, __LINE__, #test, output); \
    exit(1); } ++checks; } while (0)

time_t remort_test_time(time_t *result)
{
    if (result) *result = clock_now;
    return clock_now;
}

void print(int fd, const char *format, ...)
{
    size_t used = strlen(output);
    va_list args;
    (void)fd;
    va_start(args, format);
    vsnprintf(output + used, sizeof(output) - used, format, args);
    va_end(args);
}

void output_buf(void)
{
    ++flushes;
}

static void train_class(room *location, unsigned class_id)
{
    unsigned bit;
    for (bit = 0; bit < 4; ++bit) {
        F_CLR(location, RTRAIN + 3 - bit);
        if (class_id & (1U << bit)) F_SET(location, RTRAIN + 3 - bit);
    }
}

#ifdef HD74_PRIVATE_NATIVE
enum outcome { CONFIRMED, REJECTED, UNCERTAIN_BEFORE, UNCERTAIN_AFTER, CONFLICT };
static enum outcome transaction;
static int writes, reads, read_failure;
static hd_remort_record record;
static creature stored;
static creature staged_result;
static int stored_life;
static hd_remort_choice committed_choice;

int hd_store_remort_read(const char *name, hd_remort_record *out)
{
    CHECK(name && out);
    ++reads;
    if (read_failure) return HD_STORE_FAILURE;
    *out = record;
    return HD_STORE_OK;
}

int hd_store_remort(const char *name, const creature *live,
                    const hd_remort_choice *choice, int expected_remorts,
                    creature *staged_out)
{
    creature candidate;
    CHECK(name && live && choice && staged_out && live != staged_out);
    CHECK(!strcmp(name, live->name));
    CHECK(memcmp(live, &saved_before, sizeof(*live)) == 0);
    CHECK(expected_remorts == record.remorts);
    ++writes;
    committed_choice = *choice;
    if (transaction == REJECTED) return HD_STORE_FAILURE;
    if (transaction == CONFLICT) return HD_REMORT_STORE_CONFLICT;
    CHECK(hd_remort_build_reset(live, choice, &candidate) == 0);
    *staged_out = candidate;
    staged_result = candidate;
    if (transaction == CONFIRMED || transaction == UNCERTAIN_AFTER) {
        stored = candidate;
        stored_life = record.remorts + 1;
    }
    return transaction == CONFIRMED ? HD_STORE_OK : HD_STORE_UNCERTAIN;
}

int hd74_verified_remorts(const char *name)
{
    (void)name;
    return read_failure || record.blocked ? -1 : record.remorts;
}

long hd74_xp_for_life_next(int level, int remorts)
{
    return (long)(level + remorts) * 1000L;
}

int hd74_training_cost_for_remorts(int level, int remorts, long *xp, long *gold)
{
    if (level < 1 || level >= 60 || remorts < 0) return -1;
    *xp = (long)(level + remorts) * 1000L;
    *gold = *xp / 2;
    return 0;
}
#endif

static void fixture(creature *player)
{
    int slot;
    for (slot = 0; slot < PMAX; ++slot) hd_remort_forget(slot);
    for (slot = 0; slot < 2; ++slot) {
        if (socket_fds[slot] >= 0) CHECK(close(socket_fds[slot]) == 0);
        socket_fds[slot] = -1;
    }
    CHECK(socketpair(AF_UNIX, SOCK_STREAM, 0, socket_fds) == 0);
    CHECK(socket_fds[0] < PMAX && socket_fds[1] < PMAX);
    memset(player, 0, sizeof(*player));
    memset(&training, 0, sizeof(training));
    memset(&connection, 0, sizeof(connection));
    memset(&transient, 0, sizeof(transient));
    memset(&keepsake, 0, sizeof(keepsake));
    memset(&keepsake_tag, 0, sizeof(keepsake_tag));
    memset(Ply, 0, sizeof(Ply));
    clock_now = Time = 1000;
    strcpy(player->name, "Remorter");
    strcpy(player->password, "fixturepass");
    strcpy(player->description, "A patient traveler.");
    player->type = PLAYER;
    player->fd = (short)socket_fds[0];
    player->class = FIGHTER;
    player->race = HUMAN;
    player->level = 60;
    player->experience = 750000000L;
    player->gold = 123456L;
    player->hpcur = player->hpmax = 350;
    player->mpcur = player->mpmax = 150;
    player->strength = player->dexterity = player->constitution = 24;
    player->intelligence = player->piety = 24;
    player->alignment = 600;
    player->armor = -25;
    player->thaco = 1;
    player->ndice = 7;
    player->sdice = 8;
    player->pdice = 9;
    player->proficiency[0] = 1024;
    player->proficiency[1] = 16000;
    player->proficiency[2] = 50768;
    player->proficiency[3] = 2345;
    player->proficiency[4] = 99999;
    player->realm[0] = 4200;
    player->realm[1] = 5100;
    player->realm[2] = 10101;
    player->realm[3] = 999;
    player->quests[0] = 1;
    player->quests[9] = 0x12;
    player->quests[15] = 0x40;
    player->spells[0] = 0x21;
    player->spells[9] = 0x04;
    player->spells[15] = 0x40;
    player->daily[DL_CHARM].max = 10;
    player->daily[DL_CHARM].cur = 2;
    player->daily[DL_CHARM].ltime = 500;
    player->lasttime[LT_STEAL].ltime = 990;
    player->lasttime[LT_STEAL].interval = 900;
    player->lasttime[LT_STEAL].misc = 4;
    F_SET(player, PANSIC);
    F_SET(player, PMALES);
    F_SET(player, PPROMP);
    F_SET(player, PCHAOS);
    F_SET(player, PNOAAT);
    F_SET(player, PNOSUM);
    F_SET(player, PPLDGK);
    F_SET(player, PKNGDM);
    F_SET(player, PSECOK);
    F_SET(player, PAUTHD);
    training.rom_num = player->rom_num = 2272;
    strcpy(training.name, "The Blue Training Room");
    train_class(&training, FIGHTER);
    player->parent_rom = &training;
    strcpy(keepsake.name, "personal keepsake");
    keepsake.value = 7331;
    keepsake.parent_crt = player;
    keepsake_tag.obj = &keepsake;
    player->first_obj = &keepsake_tag;
    Ply[player->fd].ply = player;
    Ply[player->fd].io = &connection;
    Ply[player->fd].extr = &transient;
    output[0] = 0;
    flushes = 0;
    saved_before = *player;
#ifdef HD74_PRIVATE_NATIVE
    writes = reads = read_failure = 0;
    transaction = CONFIRMED;
    record.remorts = stored_life = 2;
    record.blocked = HD_REMORT_BLOCK_NONE;
    stored = *player;
    memset(&staged_result, 0x6d, sizeof(staged_result));
    memset(&committed_choice, 0, sizeof(committed_choice));
#endif
}

static int invoke(creature *player, const char *text)
{
    cmd command;
    char parsed[sizeof(command.fullstr)];
    memset(&command, 0, sizeof(command));
    CHECK(strlen(text) < sizeof(command.fullstr));
    strcpy(command.fullstr, text);
    strcpy(parsed, text);
    parse(parsed, &command);
    output[0] = 0;
    return hd_remort(player, &command);
}

static hd_remort_choice choice(unsigned class_id)
{
    hd_remort_choice result;
    unsigned i;
    result.class_id = class_id;
    for (i = 0; i < HD_REMORT_STAT_COUNT; ++i) result.stats[i] = 13;
    return result;
}

static void retained(const creature *before, const creature *after)
{
    static const int starting_daily_max[] = {5, 3, 3, 3, 1, 5};
    unsigned i;
    CHECK(!strcmp(before->name, after->name));
    CHECK(!strcmp(before->password, after->password));
    CHECK(!strcmp(before->description, after->description));
    CHECK(before->fd == after->fd && before->type == after->type);
    CHECK(before->race == after->race && before->alignment == after->alignment);
    CHECK(before->gold == after->gold);
    CHECK(memcmp(before->flags, after->flags, sizeof(before->flags)) == 0);
    CHECK(memcmp(before->quests, after->quests, sizeof(before->quests)) == 0);
    CHECK(memcmp(before->proficiency, after->proficiency, sizeof(before->proficiency)) == 0);
    CHECK(memcmp(before->realm, after->realm, sizeof(before->realm)) == 0);
    for (i = 0; i < sizeof(before->daily) / sizeof(before->daily[0]); ++i) {
        CHECK(before->daily[i].ltime == after->daily[i].ltime);
        if (i < sizeof(starting_daily_max) / sizeof(starting_daily_max[0])) {
            int expected = before->daily[i].cur;
            if (expected < 0) expected = 0;
            if (expected > starting_daily_max[i]) expected = starting_daily_max[i];
            CHECK(after->daily[i].max == starting_daily_max[i]);
            CHECK(after->daily[i].cur == expected);
        } else CHECK(memcmp(&before->daily[i], &after->daily[i], sizeof(before->daily[i])) == 0);
    }
    CHECK(memcmp(before->lasttime, after->lasttime, sizeof(before->lasttime)) == 0);
    CHECK(before->first_obj == after->first_obj);
    CHECK(before->parent_rom == after->parent_rom);
    CHECK(before->following == after->following && before->first_fol == after->first_fol);
    CHECK(before->first_enm == after->first_enm);
    CHECK(keepsake.value == 7331 && !strcmp(keepsake.name, "personal keepsake"));
}

static void reset_contract(void)
{
    creature player, staged, before, marker;
    hd_remort_choice selected = choice(BARD);
    unsigned index, race;
    static const signed char race_adjust[13][5] = {
        {1,0,0,0,-1}, {-1,0,-1,2,0}, {0,0,-1,1,0}, {-1,1,0,0,0},
        {0,0,1,0,0}, {1,-1,1,-1,0}, {2,0,0,-1,-1}, {-1,0,0,0,1},
        {1,0,0,-1,0}, {0,0,-1,0,0}, {1,0,0,0,-1}, {0,0,1,1,-2},
        {1,0,1,-2,0}
    };
    fixture(&player);
    before = player;
    memset(&staged, 0xa5, sizeof(staged));
    CHECK(hd_remort_build_reset(&player, &selected, &staged) == 0);
    CHECK(memcmp(&player, &before, sizeof(player)) == 0);
    CHECK(staged.level == 1 && staged.experience == 0 && staged.rom_num == 1);
    CHECK(staged.class == BARD);
    CHECK(staged.hpcur == 15 && staged.hpmax == 15);
    CHECK(staged.mpcur == 3 && staged.mpmax == 3);
    CHECK(staged.ndice == 2 && staged.sdice == 2 && staged.pdice == 1);
    CHECK(staged.strength == 13 && staged.dexterity == 13 && staged.constitution == 14);
    CHECK(staged.intelligence == 13 && staged.piety == 13);
    for (index = 0; index < sizeof(staged.spells); ++index) CHECK(staged.spells[index] == 0);
    retained(&before, &staged);
    {
        creature expected = staged;
        expected.armor = 127;
        expected.thaco = 100;
        compute_ac(&expected);
        compute_thaco(&expected);
        CHECK(staged.armor == expected.armor && staged.thaco == expected.thaco);
    }
    for (race = DWARF; race <= GOBLIN; ++race) {
        fixture(&player);
        player.race = (char)race;
        CHECK(hd_remort_build_reset(&player, &selected, &staged) == 0);
        CHECK(staged.strength == 13 + race_adjust[race-1][0]);
        CHECK(staged.dexterity == 13 + race_adjust[race-1][1]);
        CHECK(staged.constitution == 13 + race_adjust[race-1][2]);
        CHECK(staged.intelligence == 13 + race_adjust[race-1][3]);
        CHECK(staged.piety == 13 + race_adjust[race-1][4]);
    }
    for (index = ASSASSIN; index <= MONK; ++index) {
        creature expected;
        fixture(&player);
        player.class = index == FIGHTER ? MAGE : FIGHTER;
        train_class(&training, (unsigned char)player.class);
        selected = choice(index);
        CHECK(hd_remort_build_reset(&player, &selected, &staged) == 0);
        memset(&expected, 0, sizeof(expected));
        expected.class = (char)index;
        up_level(&expected);
        CHECK(staged.class == expected.class && staged.level == expected.level);
        CHECK(staged.hpmax == expected.hpmax && staged.mpmax == expected.mpmax);
        CHECK(staged.ndice == expected.ndice && staged.sdice == expected.sdice && staged.pdice == expected.pdice);
    }
    fixture(&player);
    selected = choice(BARD);
    memset(&marker, 0x6b, sizeof(marker));
    for (index = 0; index < 7; ++index) {
        selected = choice(BARD);
        if (index == 0) selected.class_id = 0;
        if (index == 1) selected.class_id = DM;
        if (index == 2) selected.class_id = FIGHTER;
        if (index == 3) selected.stats[0] = 2;
        if (index == 4) selected.stats[0] = 19;
        if (index == 5) selected.stats[0] = UINT_MAX;
        if (index == 6) selected.stats[0] = 14;
        staged = marker;
        CHECK(hd_remort_build_reset(&player, &selected, &staged) != 0);
        CHECK(memcmp(&staged, &marker, sizeof(staged)) == 0);
    }
    selected = choice(BARD);
    staged = marker;
    CHECK(hd_remort_build_reset(NULL, &selected, &staged) != 0);
    CHECK(memcmp(&staged, &marker, sizeof(staged)) == 0);
    CHECK(hd_remort_build_reset(&player, NULL, &staged) != 0);
    CHECK(memcmp(&staged, &marker, sizeof(staged)) == 0);
    CHECK(hd_remort_build_reset(&player, &selected, NULL) != 0);
    before = player;
    CHECK(hd_remort_build_reset(&player, &selected, &player) != 0);
    CHECK(memcmp(&player, &before, sizeof(player)) == 0);
}

static void daily_reset_contract(void)
{
    static const int old_max[] = {35, 3, 21, 16, 1, 18};
    static const int old_cur[] = {12, -7, 0, 3, 8, 2};
    static const int new_max[] = {5, 3, 3, 3, 1, 5};
    static const int new_cur[] = {5, 0, 0, 3, 1, 2};
    creature player, before, staged;
    hd_remort_choice selected = choice(BARD);
    unsigned i;
    fixture(&player);
    for (i = 0; i < 10; ++i) {
        player.daily[i].max = (short)(i < 6 ? old_max[i] : 42 + (int)i);
        player.daily[i].cur = (short)(i < 6 ? old_cur[i] : 30 + (int)i);
        player.daily[i].ltime = 600 + i;
    }
    before = player;
    CHECK(hd_remort_build_reset(&player, &selected, &staged) == 0);
    CHECK(memcmp(&player, &before, sizeof(player)) == 0);
    for (i = 0; i < 6; ++i) {
        CHECK(staged.daily[i].max == new_max[i]);
        CHECK(staged.daily[i].cur == new_cur[i]);
        CHECK(staged.daily[i].ltime == 600 + (long)i);
    }
    retained(&before, &staged);
}

static void saved_number_bounds_contract(void)
{
    /* Native profic() uses signed 32-bit multiplication in its last range.
     * These thresholds come from the original class proficiency tables. */
    static const long last_range[] = {
        0, 1949760L, 1549760L, 1949760L, 934808L, 2344760L,
        1549760L, 1549760L, 1949760L, 1949760L, 1549760L
    };
    creature player, before, staged, marker;
    hd_remort_choice selected = choice(BARD);
    unsigned i, invalid;
    memset(&marker, 0xa9, sizeof(marker));
    fixture(&player);
    player.experience = player.gold = 2147483647L;
    for (i = 0; i < 4; ++i) player.realm[i] = i & 1 ? 499999999L : 0;
    before = player;
    CHECK(hd_remort_build_reset(&player, &selected, &staged) == 0);
    retained(&before, &staged);
    for (i = 0; i < 4; ++i) for (invalid = 0; invalid < 2; ++invalid) {
        fixture(&player);
        player.realm[i] = invalid ? 500000000L : -1;
        staged = marker;
        CHECK(hd_remort_build_reset(&player, &selected, &staged) != 0);
        CHECK(memcmp(&staged, &marker, sizeof(staged)) == 0);
    }
    for (i = 0; i < 5; ++i) for (invalid = 0; invalid < 2; ++invalid) {
        fixture(&player);
        player.proficiency[i] = invalid ? 500000000L : -1;
        staged = marker;
        CHECK(hd_remort_build_reset(&player, &selected, &staged) != 0);
        CHECK(memcmp(&staged, &marker, sizeof(staged)) == 0);
    }
    for (i = ASSASSIN; i <= MONK; ++i) {
        fixture(&player);
        player.class = i == FIGHTER ? MAGE : FIGHTER;
        train_class(&training, (unsigned char)player.class);
        selected = choice(i);
        player.proficiency[BLUNT] = last_range[i] + 214748364L;
        before = player;
        CHECK(hd_remort_build_reset(&player, &selected, &staged) == 0);
        CHECK(staged.proficiency[BLUNT] == before.proficiency[BLUNT]);
        player.proficiency[BLUNT]++;
        staged = marker;
        CHECK(hd_remort_build_reset(&player, &selected, &staged) != 0);
        CHECK(memcmp(&staged, &marker, sizeof(staged)) == 0);
    }
#if LONG_MAX > 2147483647L
    for (i = 0; i < 2; ++i) {
        fixture(&player);
        selected = choice(BARD);
        if (i) player.experience = 2147483648L;
        else player.gold = 2147483648L;
        staged = marker;
        CHECK(hd_remort_build_reset(&player, &selected, &staged) != 0);
        CHECK(memcmp(&staged, &marker, sizeof(staged)) == 0);
    }
#endif
}

#ifdef HD74_PRIVATE_NATIVE
static void get_token(creature *player, const char *text, char token[33])
{
    static const char prefix[] = "To confirm: remort confirm ";
    const char *start;
    creature before = *player;
    int previous_writes = writes;
    unsigned i;
    CHECK(invoke(player, text) != DISCONNECT);
    CHECK(memcmp(&before, player, sizeof(before)) == 0);
    CHECK(writes == previous_writes);
    start = strstr(output, prefix);
    CHECK(start != NULL);
    start += sizeof(prefix) - 1;
    for (i = 0; i < 32; ++i) CHECK((start[i] >= '0' && start[i] <= '9') || (start[i] >= 'a' && start[i] <= 'f'));
    CHECK(!isalnum((unsigned char)start[32]));
    memcpy(token, start, 32);
    token[32] = 0;
}

static int confirm(creature *player, const char *token, const char *alias)
{
    char command[128];
    snprintf(command, sizeof(command), "%s confirm %s", alias, token);
    saved_before = *player;
    return invoke(player, command);
}

static void no_change(creature *player, const char *text)
{
    creature before = *player;
    object item_before = keepsake;
    otag link_before = keepsake_tag;
    int previous_writes = writes;
    CHECK(invoke(player, text) != DISCONNECT);
    CHECK(memcmp(&before, player, sizeof(before)) == 0);
    CHECK(memcmp(&item_before, &keepsake, sizeof(keepsake)) == 0);
    CHECK(memcmp(&link_before, &keepsake_tag, sizeof(keepsake_tag)) == 0);
    CHECK(writes == previous_writes);
}

static void readonly_and_parser_contract(void)
{
    creature player;
    char token[33], text[160];
    unsigned i;
    static const char *bad[] = {
        "remort preview", "remort preview mag", "remort preview fighter",
        "remort preview dungeonmaster", "remort preview mage 1",
        "remort preview mage 13 13 13 13", "remort preview mage 13 13 13 13 13 1",
        "remort preview mage 14 13 13 13 13", "remort preview mage 2 13 13 13 13",
        "remort preview mage 19 3 3 3 3", "remort preview mage -3 13 13 13 13",
        "remort preview mage 13x 13 13 13 13", "remort preview mage 13.0 13 13 13 13",
        "remort preview mage 9999999999999999999999999999999999999 3 3 3 3",
        "remort preview the mage", "remort 2 preview mage", "remort preview 2 mage",
        "remort preview mage extra", "remort preview mage #", "remort preview 'mage'",
        "remort status extra", "remort cancel extra", "remort confirm",
        "remort confirm 0123456789abcdef0123456789abcdef", "rem preview mage",
        "remort preview 5", "remort the preview mage"
    };
    fixture(&player);
    no_change(&player, "remort");
    no_change(&player, "remort status");
    no_change(&player, "rebirth");
    no_change(&player, "rebirth status");
    no_change(&player, "remort cancel");
    for (i = 0; i < sizeof(bad) / sizeof(bad[0]); ++i) {
        fixture(&player);
        no_change(&player, bad[i]);
        CHECK(strstr(output, "To confirm: remort confirm ") == NULL);
    }
    fixture(&player);
    get_token(&player, "remort preview bard", token);
    no_change(&player, "remort cancel");
    snprintf(text, sizeof(text), "remort confirm %s", token);
    no_change(&player, text);
    CHECK(hd_remort_pending_reload(&player) == 0);
    {
        cmd command;
        creature before = player;
        memset(&command, 0, sizeof(command));
        strcpy(command.fullstr, "hclass remort");
        CHECK(hd_remort_progress(&player, &command) != DISCONNECT);
        CHECK(memcmp(&player, &before, sizeof(player)) == 0 && writes == 0);
        memset(&command, 0, sizeof(command));
        command.num = 1;
        strcpy(command.str[0], "remort");
        command.val[0] = 1;
        memset(command.fullstr, 'x', sizeof(command.fullstr));
        CHECK(hd_remort(&player, &command) != DISCONNECT);
        CHECK(memcmp(&player, &before, sizeof(player)) == 0 && writes == 0);
    }
}

static void token_and_connection_contract(void)
{
    creature player, other;
    char token[33], replacement[33], text[160];
    unsigned i;
    fixture(&player);
    get_token(&player, "remort preview bard", token);
    get_token(&player, "remort preview mage", replacement);
    CHECK(strcmp(token, replacement) != 0);
    snprintf(text, sizeof(text), "remort confirm %s", token);
    no_change(&player, text);
    for (i = 0; i < 7; ++i) {
        fixture(&player);
        get_token(&player, "remort preview bard", token);
        strcpy(replacement, token);
        if (i == 0) replacement[0] = replacement[0] == 'a' ? 'b' : 'a';
        if (i == 1) replacement[20] = 0;
        if (i == 2) replacement[0] = 'G';
        if (i == 3) replacement[0] = 'A';
        snprintf(text, sizeof(text), "remort confirm %s%s", replacement,
                 i == 4 ? "0" : i == 5 ? " 2" : i == 6 ? " the" : "");
        no_change(&player, text);
        CHECK(confirm(&player, token, "remort") != DISCONNECT && writes == 0);
    }
    fixture(&player);
    get_token(&player, "remort preview bard", token);
    other = player;
    other.fd = (short)socket_fds[1];
    Ply[other.fd].ply = &other;
    Ply[other.fd].io = &connection;
    Ply[other.fd].extr = &transient;
    CHECK(confirm(&other, token, "remort") != DISCONNECT && writes == 0);
    other = player;
    strcpy(other.name, "Another");
    Ply[other.fd].ply = &other;
    CHECK(confirm(&other, token, "remort") != DISCONNECT && writes == 0);
    fixture(&player);
    get_token(&player, "remort preview bard", token);
    hd_remort_forget(player.fd);
    CHECK(confirm(&player, token, "remort") != DISCONNECT && writes == 0);
    fixture(&player);
    get_token(&player, "remort preview bard", token);
    {
        int new_connection[2];
        CHECK(socketpair(AF_UNIX, SOCK_STREAM, 0, new_connection) == 0);
        CHECK(dup2(new_connection[0], player.fd) == player.fd);
        CHECK(close(new_connection[0]) == 0 && close(new_connection[1]) == 0);
        CHECK(confirm(&player, token, "remort") != DISCONNECT && writes == 0);
    }
    hd_remort_forget(-1);
    hd_remort_forget(PMAX);
    CHECK(hd_remort_pending_reload(NULL) == 0);
}

static void raw_input_contract(void)
{
    creature player;
    char token[33], text[256], numeric[34];
    unsigned control, i;
    fixture(&player);
    get_token(&player, "\tremort\tpreview bard\t", token);
    for (control = 1; control <= 127; ++control) {
        if (control == '\t' || (control >= 32 && control < 127)) continue;
        fixture(&player);
        snprintf(text, sizeof(text), "remort preview%cbard", (char)control);
        no_change(&player, text);
        CHECK(strstr(output, "To confirm: remort confirm ") == NULL);
    }
    fixture(&player);
    memset(text, ' ', sizeof(text));
    memcpy(text, "remort preview bard", sizeof("remort preview bard") - 1);
    text[254] = 0;
    get_token(&player, text, token);
    fixture(&player);
    text[254] = ' ';
    text[255] = 0;
    no_change(&player, text);
    CHECK(strstr(output, "To confirm: remort confirm ") == NULL);
    fixture(&player);
    memset(numeric, '0', sizeof(numeric));
    numeric[30] = '1'; numeric[31] = '3'; numeric[32] = 0;
    snprintf(text, sizeof(text), "remort preview bard %s 13 13 13 13", numeric);
    get_token(&player, text, token);
    fixture(&player);
    numeric[30] = '0'; numeric[31] = '1'; numeric[32] = '3'; numeric[33] = 0;
    snprintf(text, sizeof(text), "remort preview bard %s 13 13 13 13", numeric);
    no_change(&player, text);
    CHECK(strstr(output, "To confirm: remort confirm ") == NULL);

    /* Every malformed confirmation burns the offer before any write.
     * This includes raw strings the original parser might truncate. */
    for (i = 0; i < 7; ++i) {
        fixture(&player);
        get_token(&player, "remort preview bard", token);
        if (i == 0) strcpy(text, "remort confirm");
        if (i == 1) snprintf(text, sizeof(text), "remort confirm %s extra", token);
        if (i == 2) snprintf(text, sizeof(text), "remort confirm %s\n", token);
        if (i == 3) snprintf(text, sizeof(text), "remort confirm \v%s", token);
        if (i == 4) snprintf(text, sizeof(text), "remort confirm %s0", token);
        if (i >= 5) {
            size_t used;
            snprintf(text, sizeof(text), "remort confirm %s", token);
            used = strlen(text);
            memset(text + used, ' ', sizeof(text) - used);
            text[255] = 0;
        }
        if (i == 6) {
            cmd command;
            creature before = player;
            memset(&command, 0, sizeof(command));
            memcpy(command.fullstr, text, sizeof(text));
            command.fullstr[255] = ' ';
            CHECK(hd_remort(&player, &command) != DISCONNECT);
            CHECK(memcmp(&before, &player, sizeof(player)) == 0 && writes == 0);
        } else no_change(&player, text);
        CHECK(confirm(&player, token, "remort") != DISCONNECT && writes == 0);
        CHECK(hd_remort_pending_reload(&player) == 0);
        CHECK(hd_remort_blocks_save(player.name) == 0);
    }
}

static void stale_preview_contract(void)
{
    creature player;
    room other_room;
    char token[33];
    unsigned which;
    for (which = 0; which < 18; ++which) {
        creature before;
        fixture(&player);
        get_token(&player, "remort preview bard", token);
        switch (which) {
        case 0: player.experience++; break;
        case 1: player.gold--; break;
        case 2: player.strength++; break;
        case 3: player.spells[0] ^= 0x04; break;
        case 4: player.proficiency[0]++; break;
        case 5: player.realm[0]++; break;
        case 6: player.alignment--; break;
        case 7: player.level--; break;
        case 8: player.class = MAGE; train_class(&training, MAGE); break;
        case 9: player.rom_num++; break;
        case 10: other_room = training; other_room.rom_num++; player.parent_rom = &other_room; player.rom_num = other_room.rom_num; break;
        case 11: player.race = ELF; break;
        case 12: clock_now = Time = 1121; break;
        case 13: player.quests[0] ^= 0x02; break;
        case 14: F_CLR(&player, PANSIC); break;
        case 15: clock_now = Time = 1120; break;
        case 16: clock_now = Time = 999; break;
        case 17: player.hpmax++; break;
        }
        before = player;
        CHECK(confirm(&player, token, "remort") != DISCONNECT);
        CHECK(writes == 0 && memcmp(&before, &player, sizeof(player)) == 0);
        CHECK(hd_remort_pending_reload(&player) == 0);
        CHECK(hd_remort_blocks_save(player.name) == 0);
    }
}

static void changed_saved_life_contract(void)
{
    creature player, before;
    char token[33];
    unsigned blocked;
    for (blocked = HD_REMORT_BLOCK_NONE; blocked <= HD_REMORT_BLOCK_TRANSITION; ++blocked) {
        fixture(&player);
        get_token(&player, "remort preview bard", token);
        record.remorts++;
        record.blocked = (int)blocked;
        before = player;
        CHECK(confirm(&player, token, "remort") == DISCONNECT);
        CHECK(writes == 0 && flushes >= 1);
        CHECK(memcmp(&before, &player, sizeof(player)) == 0);
        CHECK(hd_remort_pending_reload(&player) != 0);
        CHECK(hd_remort_blocks_save(player.name) != 0);
        CHECK(hd_remort_blocks_save("Another") == 0);
        (void)confirm(&player, token, "remort");
        CHECK(writes == 0);
        hd_remort_forget(player.fd);
        CHECK(hd_remort_blocks_save(player.name) == 0);
    }
}

static void denied_eligibility_contract(void)
{
    creature player, companion;
    ctag follower;
    etag enemy;
    object equipped;
    unsigned i;
    static const int blocked_flags[] = {
        PBLESS, PHIDDN, PINVIS, PPROTE, PPOISN, PLIGHT, PHASTE, PDMAGI, PDINVI,
        PPRAYD, PLEVIT, PRFIRE, PFLYSP, PRMAGI, PKNOWA, PRCOLD, PBRWAT,
        PSSHLD, PDISEA, PBLIND, PFEARS, PSILNC, PCHARM, PALIAS, PPREPA,
        PSPYON, PDMINV
    };
    memset(&companion, 0, sizeof(companion));
    memset(&follower, 0, sizeof(follower));
    memset(&enemy, 0, sizeof(enemy));
    memset(&equipped, 0, sizeof(equipped));
    for (i = 0; i < sizeof(blocked_flags) / sizeof(blocked_flags[0]); ++i) {
        fixture(&player);
        F_SET(&player, blocked_flags[i]);
        no_change(&player, "remort preview bard");
        CHECK(strstr(output, "To confirm: remort confirm ") == NULL);
    }
    for (i = 0; i < 25; ++i) {
        fixture(&player);
        switch (i) {
        case 0: player.level = 59; break;
        case 1: player.level = 61; break;
        case 2: player.class = CARETAKER; break;
        case 3: player.class = DM; break;
        case 4: player.type = MONSTER; break;
        case 5: player.hpcur = 0; break;
        case 6: player.hpmax = -1; break;
        case 7: player.mpcur = -1; break;
        case 8: player.ready[WIELD-1] = &equipped; break;
        case 9: player.following = &companion; break;
        case 10: player.first_fol = &follower; break;
        case 11: player.first_enm = &enemy; break;
        case 12: train_class(&training, MAGE); break;
        case 13: player.parent_rom = NULL; break;
        case 14: record.blocked = HD_REMORT_BLOCK_UNVERIFIED; break;
        case 15: record.blocked = HD_REMORT_BLOCK_ARCHETYPE; break;
        case 16: read_failure = 1; break;
        case 17: record.remorts = INT_MAX; break;
        case 18: F_CLR(&player, PSECOK); break;
        case 19: player.gold = -1; break;
        case 20: player.experience = -1; break;
        case 21: record.remorts = -1; break;
        case 22: player.fd = -1; break;
        case 23: player.fd = PMAX; break;
        case 24: player.hpcur = player.hpmax + 1; break;
        }
        no_change(&player, "remort preview bard");
        CHECK(strstr(output, "To confirm: remort confirm ") == NULL);
    }
    for (i = HD_REMORT_BLOCK_MOUNT; i <= HD_REMORT_BLOCK_TRANSITION; ++i) {
        fixture(&player);
        record.blocked = (int)i;
        no_change(&player, "remort preview bard");
        CHECK(strstr(output, "To confirm: remort confirm ") == NULL);
    }
    fixture(&player);
    strcpy(enemy.enemy, player.name);
    companion.first_enm = &enemy;
    companion.type = MONSTER;
    follower.crt = &companion;
    training.first_mon = &follower;
    no_change(&player, "remort preview bard");
    CHECK(strstr(output, "To confirm: remort confirm ") == NULL);
    fixture(&player);
    {
        int regular_fd = open("/dev/null", O_RDONLY);
        CHECK(regular_fd >= 0);
        CHECK(dup2(regular_fd, player.fd) == player.fd);
        CHECK(close(regular_fd) == 0);
        no_change(&player, "remort preview bard");
        CHECK(strstr(output, "To confirm: remort confirm ") == NULL);
    }
}

static void transaction_contract(void)
{
    creature player, before;
    char token[33], confirmed_output[sizeof(output)];
    unsigned mode;
    confirmed_output[0] = 0;
    for (mode = CONFIRMED; mode <= CONFLICT; ++mode) {
        fixture(&player);
        get_token(&player, "remort preview bard 18 12 12 12 11", token);
        before = player;
        transaction = (enum outcome)mode;
        if (mode == REJECTED) {
            CHECK(confirm(&player, token, "remort") != DISCONNECT);
            CHECK(writes == 1 && flushes == 0);
            CHECK(memcmp(&before, &player, sizeof(player)) == 0);
            CHECK(hd_remort_pending_reload(&player) == 0);
            CHECK(hd_remort_blocks_save(player.name) == 0);
            CHECK(confirm(&player, token, "remort") != DISCONNECT);
            CHECK(writes == 1);
        } else {
            CHECK(confirm(&player, token, "remort") == DISCONNECT);
            CHECK(writes == 1 && flushes >= 1);
            CHECK(hd_remort_pending_reload(&player) != 0);
            CHECK(hd_remort_blocks_save(player.name) != 0);
            CHECK(hd_remort_blocks_save("Another") == 0);
            CHECK(hd_remort_blocks_save("Remort") == 0);
            CHECK(hd_remort_blocks_save("Remorterx") == 0);
            CHECK(hd_remort_blocks_save("remorter") == 0);
            CHECK(hd_remort_blocks_save(NULL) == 0);
            /* Disconnect cleanup owns the old room/list pointers. The old
             * connection must not adopt the saved next-life creature. */
            CHECK(memcmp(&before, &player, sizeof(player)) == 0);
            if (mode != CONFLICT) {
                CHECK(staged_result.level == 1 && staged_result.class == BARD);
                CHECK(staged_result.experience == 0 && staged_result.rom_num == 1);
                CHECK(staged_result.strength == 18 && staged_result.dexterity == 12 && staged_result.constitution == 13);
                CHECK(staged_result.intelligence == 12 && staged_result.piety == 11);
                CHECK(committed_choice.class_id == BARD && committed_choice.stats[0] == 18);
                retained(&before, &staged_result);
                if (mode == CONFIRMED || mode == UNCERTAIN_AFTER) {
                    CHECK(stored_life == 3 && stored.level == 1 && stored.class == BARD);
                } else CHECK(stored_life == 2 && stored.level == 60);
            }
            if (mode == CONFIRMED) strcpy(confirmed_output, output);
            else CHECK(strcmp(output, confirmed_output) != 0);
            (void)confirm(&player, token, "remort");
            CHECK(writes == 1);
            hd_remort_forget(player.fd);
            CHECK(hd_remort_pending_reload(&player) == 0);
            CHECK(hd_remort_blocks_save(player.name) == 0);
        }
    }
    fixture(&player);
    player.hpcur = 200;
    player.mpcur = 100;
    get_token(&player, "rebirth preview mage", token);
    player.hpcur = 210;
    player.mpcur = 110;
    clock_now = Time = 1119;
    before = player;
    CHECK(confirm(&player, token, "rebirth") == DISCONNECT && writes == 1);
    CHECK(memcmp(&before, &player, sizeof(player)) == 0);
    CHECK(stored.class == MAGE && stored.hpmax == 14 && stored.mpmax == 5);
    CHECK(stored.strength == 13 && stored.constitution == 14);
}

static void quest_scroll_contract(void)
{
    creature player;
    object nested, deepest, before;
    otag nested_tag, deepest_tag;
    char token[33];
    unsigned depth;
    for (depth = 0; depth < 3; ++depth) {
        fixture(&player);
        memset(&nested, 0, sizeof(nested));
        memset(&deepest, 0, sizeof(deepest));
        memset(&nested_tag, 0, sizeof(nested_tag));
        memset(&deepest_tag, 0, sizeof(deepest_tag));
        keepsake.type = depth ? CONTAINER : SCROLL;
        keepsake.questnum = depth ? 0 : 7;
        if (depth) {
            nested.type = depth == 1 ? SCROLL : CONTAINER;
            nested.questnum = depth == 1 ? 7 : 0;
            nested.parent_obj = &keepsake;
            nested_tag.obj = &nested;
            keepsake.first_obj = &nested_tag;
        }
        if (depth == 2) {
            deepest.type = SCROLL;
            deepest.questnum = 7;
            deepest.parent_obj = &nested;
            deepest_tag.obj = &deepest;
            nested.first_obj = &deepest_tag;
        }
        before = nested;
        no_change(&player, "remort preview bard");
        CHECK(strstr(output, "To confirm: remort confirm ") == NULL);
        CHECK(memcmp(&nested, &before, sizeof(nested)) == 0);
    }
    /* An ordinary scroll is retained and does not block voluntary remort. */
    fixture(&player);
    keepsake.type = SCROLL;
    keepsake.questnum = 0;
    get_token(&player, "remort preview bard", token);
}

static void teardown_fence_contract(void)
{
    creature *player = malloc(sizeof(*player));
    char token[33];
    int fd;
    CHECK(player != NULL);
    fixture(player);
    fd = player->fd;
    get_token(player, "remort preview bard", token);
    CHECK(confirm(player, token, "remort") == DISCONNECT);
    CHECK(hd_remort_blocks_save("Remorter") != 0);
    Ply[fd].ply = NULL;
    keepsake.parent_crt = NULL;
    free(player);
    /* The fence survives normal creature free and must not inspect the freed
     * object. Sanitizer mode checks the same sequence for use-after-free. */
    CHECK(hd_remort_blocks_save("Remorter") != 0);
    CHECK(hd_remort_blocks_save("Another") == 0);
    hd_remort_forget(fd);
    CHECK(hd_remort_blocks_save("Remorter") == 0);
}
#endif

int main(void)
{
    reset_contract();
    daily_reset_contract();
    saved_number_bounds_contract();
#ifdef HD74_PRIVATE_NATIVE
    readonly_and_parser_contract();
    token_and_connection_contract();
    raw_input_contract();
    stale_preview_contract();
    changed_saved_life_contract();
    denied_eligibility_contract();
    quest_scroll_contract();
    transaction_contract();
    teardown_fence_contract();
    printf("PASS: %u remort reset, parser, preview, connection and transaction checks\n", checks);
#else
    {
        creature player, before;
        unsigned i;
        static const char *commands[] = {"remort", "rebirth status", "remort preview bard",
                                        "remort confirm 0123456789abcdef0123456789abcdef", "remort cancel"};
        fixture(&player);
        before = player;
        for (i = 0; i < sizeof(commands) / sizeof(commands[0]); ++i) {
            CHECK(invoke(&player, commands[i]) != DISCONNECT);
            CHECK(memcmp(&before, &player, sizeof(player)) == 0);
            CHECK(strstr(output, "To confirm: remort confirm ") == NULL);
            CHECK(hd_remort_pending_reload(&player) == 0 && flushes == 0);
            CHECK(hd_remort_blocks_save(player.name) == 0);
        }
    }
    printf("PASS: %u remort reset and unavailable portable-command checks\n", checks);
#endif
    CHECK(close(socket_fds[0]) == 0 && close(socket_fds[1]) == 0);
    return 0;
}
