#include "mstruct.h"
#include "hollowdeep_artifact.h"
#include "hollowdeep_staff.h"
#include <assert.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

static creature admin, hero, ally, boss;
static long clock_now = 1800000000;
static int award_count, fail_award;
static char output[4096];

long hd_artifact_test_now(void) { return clock_now; }

void print(int fd, const char *format, ...)
{
    va_list args;
    size_t n = strlen(output);
    (void)fd;
    va_start(args, format);
    vsnprintf(output + n, sizeof output - n, format, args);
    va_end(args);
}

void broadcast(const char *format, ...)
{
    va_list args;
    va_start(args, format);
    vsnprintf(output + strlen(output), sizeof output - strlen(output), format, args);
    va_end(args);
}

int hd_staff_role(creature *player) { return player == &admin ? HD_ROLE_ADMIN : HD_ROLE_PLAYER; }
int hd_staff_rank(int role) { return role; }
int hd_staff_authorize_action(creature *player, int role, const char *action,
                              const char *target, const char *value)
{
    assert(role == HD_ROLE_ADMIN && !strcmp(action, "eventtry") &&
           !strcmp(target, "Keeper") && !strncmp(value, "artifact:", 9));
    return player == &admin;
}

int hd_staff_saved_name(const char *name, char *canonical)
{
    if (strcmp(name, "Ally")) return 0;
    strcpy(canonical, "Ally");
    return 1;
}

int hd_staff_open_data(const char *name)
{
    assert(!strcmp(name, HD_ARTIFACT_FILE));
    return open(name, O_RDONLY);
}

int hd_staff_write_data(const char *name, const char *data, unsigned long size)
{
    FILE *file = fopen(name, "w");
    assert(file && fwrite(data, 1, size, file) == size && !fclose(file));
    return 1;
}
int hd_staff_sync_data(void) { return 1; }

creature *find_who(char *name)
{
    if (!strcmp(name, "Hunter")) return &hero;
    if (!strcmp(name, "Ally")) return &ally;
    return NULL;
}

int hd_artifact_award(creature *player, int kind)
{
    assert(player == &hero && kind >= 0 && kind < HD_ARTIFACT_COUNT);
    if (fail_award) return -1;
    award_count++;
    return 0;
}

int hd_artifact_reload(creature *player)
{
    (void)player;
    assert(!"unexpected uncertain write");
    return 0;
}

static void command(creature *player, const char *line, const char *expected)
{
    cmd input;
    memset(&input, 0, sizeof input);
    strcpy(input.fullstr, line);
    output[0] = '\0';
    hd_artifact(player, &input);
    if (!strstr(output, expected)) fprintf(stderr, "%s: expected %s, received %s\n", line, expected, output);
    assert(strstr(output, expected));
}

static void init_player(creature *player, const char *name, int fd, room *where)
{
    strcpy(player->name, name);
    player->type = PLAYER;
    player->fd = fd;
    player->class = MAGE;
    player->hpcur = 20;
    player->parent_rom = where;
}

int main(int argc, char **argv)
{
    room where = {0};
    etag enemy = {0};
    object items[HD_ARTIFACT_COUNT];
    exit_ secret = {0};
    xtag path = {0};
    assert(argc == 2 && !chdir(argv[1]));
    init_player(&admin, "Keeper", 1, &where);
    init_player(&hero, "Hunter", 2, &where);
    init_player(&ally, "Ally", 3, &where);
    command(&hero, "artifact start 30", "Admin permission");
    command(&admin, "artifact start 30", "Artifact Night is open");
    boss.type = MONSTER;
    boss.parent_rom = &where;
    boss.first_enm = &enemy;
    strcpy(enemy.enemy, hero.name);
    enemy.damage = 20;
    F_SET(&boss, MPERMT);

    strcpy(boss.name, "the crypt keeper");
    where.rom_num = 1392;
    hd_artifact_boss_defeated(&boss, &hero);
    command(&hero, "artifact claim mantle", "no pending claim");
    where.perm_mon[0].misc = 154;
    hd_artifact_boss_defeated(&boss, &hero);
    command(&ally, "artifact claim mantle", "no pending claim");
    fail_award = 1;
    command(&hero, "artifact claim mantle", "remains reserved");
    fail_award = 0;
    command(&hero, "artifact claim mantle", "found Cinderwake Mantle");
    hd_artifact_boss_defeated(&boss, &hero);
    command(&hero, "artifact claim mantle", "no pending claim");
    assert(award_count == 1);
    hd_artifact_item(0, &items[0]);
    assert(hd_artifact_kind(&items[0]) == 0);
    hero.ready[BODY - 1] = &items[0];
    command(&hero, "artifact invoke mantle", "armed for 30");
    assert(hd_artifact_monster_hit(&hero, 12) == 12);
    hero.lasttime[LT_SPELL].ltime = clock_now;
    hero.lasttime[LT_SPELL].interval = 3;
    assert(hd_artifact_monster_hit(&hero, 12) == 0);
    assert(hd_artifact_monster_hit(&hero, 12) == 12);
    command(&hero, "artifact invoke mantle", "3600 seconds");

    strcpy(boss.name, "pirate captain");
    where.rom_num = 967;
    where.perm_mon[0].misc = 319;
    hd_artifact_boss_defeated(&boss, &hero);
    command(&hero, "artifact claim signet", "found Oathglass Signet");
    hd_artifact_item(1, &items[1]);
    hero.ready[FINGER - 1] = &items[1];
    command(&hero, "artifact invoke signet Ally", "living party member");
    ally.following = &hero;
    command(&hero, "artifact invoke signet Ally", "armed for 30");
    assert(hd_artifact_monster_hit(&ally, 40) == 21 && hero.hpcur == 1);
    assert(hd_artifact_monster_hit(&ally, 20) == 20);

    strcpy(boss.name, "paranoid wizard");
    where.rom_num = 3088;
    where.perm_mon[0].misc = 331;
    hd_artifact_boss_defeated(&boss, &hero);
    clock_now += 1800;
    command(&hero, "artifact status", "Hunt closed");
    command(&hero, "artifact claim ledger", "found Ledger of Lost Roads");
    assert(award_count == 3);
    hd_artifact_item(2, &items[2]);
    hero.ready[HELD - 1] = &items[2];
    strcpy(secret.name, "trapdoor");
    path.ext = &secret;
    where.first_ext = &path;
    F_SET(&secret, XSECRT);
    F_SET(&secret, XNOSEE);
    command(&hero, "artifact invoke ledger", "no overlooked exit");
    F_CLR(&secret, XNOSEE);
    command(&hero, "artifact invoke ledger", "reveals an exit: trapdoor");
    assert(F_ISSET(&secret, XSECRT));
    command(&hero, "artifact invoke ledger", "86400 seconds");
    command(&admin, "artifact start 30", "already accounted for");
    puts("Artifact Night: boss guards, one-copy claims, wards and hidden-exit rules passed.");
    return 0;
}
