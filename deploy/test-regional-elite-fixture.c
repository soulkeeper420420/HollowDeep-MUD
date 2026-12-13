/* Memory-only guard checks for the separate replay fixture. Use the reviewed
 * candidate's native include directory; no private source is copied here.
 * This test executable does not call the fixture's command dispatcher, open
 * a world, create a character, mutate a file, or run the game.
 *
 * Example from a directory containing candidate native headers:
 *   cc -DHD_HOME_OWNERSHIP_FIXTURE -DHD74_PRIVATE_NATIVE \
 *     -std=gnu99 -O2 -ffunction-sections -fdata-sections -I. \
 *     /path/to/deploy/test-regional-elite-fixture.c \
 *     -Wl,--gc-sections -o /tmp/test-regional-elite-fixture
 *
 * Link-time garbage collection discards the unused full fixture dispatcher
 * and its native runtime dependencies. Native ELF32 integration replay is a
 * separate required gate; these checks exercise bounded parsing in memory.
 */
#define REGIONAL_ELITE_FIXTURE_MAIN regional_elite_fixture_main
#include "regional-elite-fixture.c"
#undef REGIONAL_ELITE_FIXTURE_MAIN
#include <sys/wait.h>

static unsigned char elite_test_buffer[600000];
static size_t elite_test_used;
static unsigned elite_test_checks;

static void elite_test_bytes(const void *data, size_t length)
{
    if (elite_test_used > sizeof elite_test_buffer ||
        length > sizeof elite_test_buffer - elite_test_used) abort();
    memcpy(elite_test_buffer + elite_test_used, data, length);
    elite_test_used += length;
}

static void elite_test_integer(int value)
{
    elite_test_bytes(&value, sizeof value);
}

static void elite_test_object(int children)
{
    object entry;
    memset(&entry, 0, sizeof entry);
    snprintf(entry.name, sizeof entry.name, "fixture ordinary object");
    elite_test_bytes(&entry, sizeof entry);
    elite_test_integer(children);
}

static void elite_test_start_room(int objects)
{
    room location;
    memset(&location, 0, sizeof location);
    location.rom_num = 256;
    snprintf(location.name, sizeof location.name, "Cramped Sewer Alcove");
    elite_test_used = 0;
    elite_test_bytes(&location, sizeof location);
    elite_test_integer(0); /* exits */
    elite_test_integer(0); /* saved monsters */
    elite_test_integer(objects);
}

static void elite_test_end_room(void)
{
    elite_test_integer(0);
    elite_test_integer(0);
    elite_test_integer(0);
}

static void elite_test_parse(int success, const char *label)
{
    struct elite_fixture_room_file file;
    int status;
    pid_t process = fork();
    if (process < 0) fail("could not fork memory-only fixture check");
    if (!process) {
        if (!success && !freopen("/dev/null", "w", stderr)) _exit(9);
        memset(&file, 0, sizeof file);
        file.bytes = elite_test_buffer; file.length = elite_test_used;
        elite_fixture_parse_room(&file, 256);
        _exit(0);
    }
    if (waitpid(process, &status, 0) != process || !WIFEXITED(status) ||
        WEXITSTATUS(status) != (success ? 0 : 1)) {
        fprintf(stderr, "Elite fixture guard check failed: %s\n", label);
        exit(1);
    }
    ++elite_test_checks;
}

int main(void)
{
    creature monster;
    object coins;
    int i, number;
    elite_test_start_room(0); elite_test_end_room();
    elite_test_parse(1, "valid empty room");
    elite_test_start_room(1); elite_test_object(1); elite_test_object(0); elite_test_end_room();
    elite_test_parse(1, "valid nested ordinary floor loot");
    elite_test_start_room(0); elite_test_end_room(); --elite_test_used;
    elite_test_parse(0, "truncated description length");
    elite_test_start_room(0); elite_test_end_room(); ++elite_test_buffer[0];
    elite_test_parse(0, "wrong room identity");
    elite_test_start_room(0); elite_test_end_room(); elite_test_integer(0);
    elite_test_parse(0, "trailing room bytes");
    elite_test_start_room(-1); elite_test_end_room();
    elite_test_parse(0, "negative object count");
    elite_test_start_room(513); elite_test_end_room();
    elite_test_parse(0, "oversized object count");
    elite_test_start_room(1); elite_test_object(-1); elite_test_end_room();
    elite_test_parse(0, "negative child count");
    elite_test_start_room(1);
    for (i = 0; i < 7; ++i) elite_test_object(1);
    elite_test_object(0); elite_test_end_room();
    elite_test_parse(1, "eight-level tree");
    elite_test_start_room(1);
    for (i = 0; i < 8; ++i) elite_test_object(1);
    elite_test_object(0); elite_test_end_room();
    elite_test_parse(0, "nine-level tree");
    elite_test_start_room(512);
    for (i = 0; i < 512; ++i) elite_test_object(0);
    elite_test_end_room(); elite_test_parse(1, "exactly bounded object population");
    elite_test_start_room(2); elite_test_object(511);
    for (i = 0; i < 511; ++i) elite_test_object(0);
    elite_test_object(0); elite_test_end_room();
    elite_test_parse(0, "nested siblings exceed the global node bound");
    elite_test_start_room(0); elite_test_integer(3); elite_test_bytes("x\0x", 3);
    elite_test_integer(0); elite_test_integer(0);
    elite_test_parse(0, "embedded description NUL");
    elite_test_start_room(0); elite_test_integer(2); elite_test_bytes("xx", 2);
    elite_test_integer(0); elite_test_integer(0);
    elite_test_parse(0, "unterminated description");

    if (elite_fixture_kind("brood") != 0 || elite_fixture_kind("captain") != 1 ||
        elite_fixture_kind("moat") != 2 || elite_fixture_kind("control") != 3 ||
        elite_fixture_kind("all") != -1 || elite_fixture_kind("../256") != -1)
        fail("elite kind allowlist differs");
    if (!elite_fixture_location("keep", &number) || number != -1 ||
        !elite_fixture_location("hub", &number) || number != 2 ||
        elite_fixture_location("256", &number)) fail("elite location allowlist differs");
    elite_test_checks += 2;

    elite_fixture_template(&monster, 0); F_SET(&monster, MPERMT);
    if (!elite_fixture_monster_matches(&monster, 0)) fail("canonical elite identity rejected");
    monster.hpcur = 40;
    if (!elite_fixture_monster_matches(&monster, 0)) fail("wounded elite identity rejected");
    monster.hpcur = 91;
    if (elite_fixture_monster_matches(&monster, 0)) fail("overhealed elite accepted");
    monster.hpcur = 40; F_CLR(&monster, MPERMT);
    if (elite_fixture_monster_matches(&monster, 0)) fail("uncertified ordinary template accepted");
    F_SET(&monster, MPERMT); F_SET(&monster, MCHARM);
    if (elite_fixture_monster_matches(&monster, 0)) fail("charmed saved creature accepted");
    elite_test_checks += 5;
    elite_fixture_coin_definition(&coins);
    if (coins.type != MONEY || strcmp(coins.name, "gold coins") ||
        strcmp(coins.key[0], "gold") || strcmp(coins.key[1], "coin") ||
        strcmp(coins.key[2], "coins") || coins.value != 1 || coins.weight != 1 ||
        coins.shotscur != 1 || coins.shotsmax != 1 || !F_ISSET(&coins, OSOMEA) ||
        coins.wearflag || coins.magicpower || coins.magicrealm || coins.questnum ||
        coins.first_obj || coins.parent_obj || coins.parent_crt || coins.parent_rom)
        fail("synthetic coin definition is not ordinary native money");
    ++elite_test_checks;
    printf("%u regional elite fixture memory and allowlist checks passed.\n", elite_test_checks);
    return 0;
}
