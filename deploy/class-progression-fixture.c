/* Standalone synthetic replay data tool. Never linked into the game binary. */
#ifndef HD_CLASS_PROGRESSION_FIXTURE
#error "Build only as the separate class-progression replay fixture"
#endif
#ifndef HD74_PRIVATE_NATIVE
#error "The fixture requires the current native progression and atomic store"
#endif
#include "hd_player_store.h" /* supplies the native creature/room definitions */
#include "mextern.h"
#include "hd74_xp.h"
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define REPLAY_NAME "Classreplay"
#define REPLAY_MARKER "/.class-progression-replay"
#define REPLAY_SIGNATURE "HOLLOWDEEP_SYNTHETIC_CLASS_REPLAY\n"

static void fail(const char *message)
{
    fprintf(stderr, "Fixture refused: %s\n", message);
    exit(1);
}

static void require_synthetic_root(void)
{
    char marker[128];
    int fd, length;
    struct stat info;
    if (sizeof(void *) != 4 || sizeof(long) != 4 ||
            sizeof(((creature *)0)->spells) != 16 || geteuid() != 65534)
        fail("expected an ELF32 fixture running as the unprivileged replay user");
    fd = open(REPLAY_MARKER, O_RDONLY | O_NOFOLLOW);
    if (fd < 0 || fstat(fd, &info) || !S_ISREG(info.st_mode) || info.st_uid != 0)
        fail("synthetic chroot marker is missing or not root-owned");
    length = read(fd, marker, sizeof(marker));
    close(fd);
    if (length != sizeof(REPLAY_SIGNATURE) - 1 ||
            memcmp(marker, REPLAY_SIGNATURE, sizeof(REPLAY_SIGNATURE) - 1))
        fail("synthetic chroot marker does not match");
}

static void make_room(int number, int trainer, const char *name, const char *direction, int destination)
{
    room location;
    exit_ passage;
    xtag tag;
    char path[80];
    int i, fd;
    memset(&location, 0, sizeof(location));
    memset(&passage, 0, sizeof(passage));
    memset(&tag, 0, sizeof(tag));
    location.rom_num = number;
    strcpy(location.name, name);
    location.short_desc = "A synthetic class-progression replay room.";
    location.long_desc = "This room exists only in an isolated synthetic replay.";
    location.obj_desc = "";
    location.lolevel = 1;
    location.hilevel = 60;
    if (trainer)
        for (i = 0; i < 4; i++)
            if (MAGE & (1 << i)) F_SET(&location, RTRAIN + 3 - i);
    if (direction) {
        strcpy(passage.name, direction);
        passage.room = destination;
        tag.ext = &passage;
        location.first_ext = &tag;
    }
    snprintf(path, sizeof(path), "rooms/r%05d", number);
    fd = open(path, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
    if (fd < 0) fail("refusing to overwrite a room or follow a room symlink");
    if (write_rom(fd, &location, 0) != 0 || fsync(fd) || close(fd))
        fail("synthetic room serialization failed");
}

static object *scroll(creature *player, const char *keyword, int spell)
{
    object *item = calloc(1, sizeof(*item));
    otag *tag = calloc(1, sizeof(*tag));
    otag **tail = &player->first_obj;
    if (!item || !tag) fail("allocation failed");
    snprintf(item->name, sizeof(item->name), "%s scroll", keyword);
    strcpy(item->key[0], keyword);
    strcpy(item->key[1], "scroll");
    item->type = SCROLL;
    item->weight = 1;
    item->magicpower = spell < 0 ? 0 : spell + 1;
    item->parent_crt = player;
    tag->obj = item;
    while (*tail) tail = &(*tail)->next_tag;
    *tail = tag;
    return item;
}

static void inspect(void)
{
    creature *player = NULL;
    otag *tag;
    int counts[6] = {0}, total = 0, i;
    char spells_hex[33];
    const char *keys[] = {"first", "second", "known", "restricted", "aligned", "invalid"};
    if (hd_store_load_player(REPLAY_NAME, &player) != HD_STORE_OK || !player || strcmp(player->name, REPLAY_NAME))
        fail("synthetic player could not be read");
    for (tag = player->first_obj; tag; tag = tag->next_tag) {
        if (++total > 32 || !tag->obj) fail("synthetic inventory is invalid");
        for (i = 0; i < 6; i++) if (!strcmp(tag->obj->key[0], keys[i])) counts[i]++;
    }
    for (i = 0; i < 16; i++)
        snprintf(spells_hex + 2 * i, 3, "%02x", (unsigned int)(unsigned char)player->spells[i]);
    printf("{\"level\":%u,\"gold\":%ld,\"experience\":%ld,\"room\":%d,"
           "\"light\":%d,\"vigor\":%d,\"fortune\":%d,\"spells_hex\":\"%s\",\"total\":%d,"
           "\"first\":%d,\"second\":%d,\"known\":%d,\"restricted\":%d,\"aligned\":%d,\"invalid\":%d}\n",
           (unsigned char)player->level, player->gold, player->experience, player->rom_num,
           !!S_ISSET(player, SLIGHT), !!S_ISSET(player, SVIGOR), !!S_ISSET(player, SFORTU), spells_hex, total,
           counts[0], counts[1], counts[2], counts[3], counts[4], counts[5]);
    free_crt(player);
}

static void seed(void)
{
    creature player;
    object *item;
    char password[80];
    long required, fee;
    struct stat existing;
    int result, store_errno;
    if (!lstat("player/" REPLAY_NAME, &existing)) fail("a synthetic player already exists");
    if (!fgets(password, sizeof(password), stdin)) fail("missing synthetic password");
    password[strcspn(password, "\r\n")] = '\0';
    if (strlen(password) < 8 || strlen(password) > 14) fail("invalid synthetic password length");
    if (hd74_training_cost_for_remorts(1, 0, &required, &fee) ||
            required < 0 || fee < 0 || required > 1000000000L || fee > 1000000000L)
        fail("unexpected native first-level training costs");
    make_room(1, 0, "Replay Antechamber", "north", 128);
    make_room(2, 0, "Replay Recovery Room", NULL, 0);
    make_room(128, 1, "Replay Mage Training Hall", "south", 1);
    memset(&player, 0, sizeof(player));
    strcpy(player.name, REPLAY_NAME);
    strcpy(player.password, password);
    memset(password, 0, sizeof(password));
    player.type = PLAYER;
    player.class = MAGE;
    player.race = HUMAN;
    player.level = 1;
    player.fd = -1;
    player.rom_num = 128;
    player.strength = player.dexterity = player.constitution = 12;
    player.intelligence = player.piety = 12;
    player.hpcur = player.hpmax = 30;
    player.mpcur = player.mpmax = 30;
    player.armor = 100;
    player.thaco = 20;
    player.ndice = 1;
    player.sdice = 2;
    player.alignment = -200;
    player.gold = fee + 1000;
    player.experience = required + 17;
    player.lasttime[LT_HOURS].ltime = time(NULL);
    F_SET(&player, PPROMP);
    F_SET(&player, PAUTHD);
    S_SET(&player, SFORTU);
    scroll(&player, "first", SLIGHT);
    scroll(&player, "first", SLIGHT);
    scroll(&player, "second", SVIGOR);
    scroll(&player, "known", SFORTU);
    item = scroll(&player, "restricted", SFIREB);
    F_SET(item, OCLSEL);
    F_SET(item, OCLSEL + FIGHTER);
    item = scroll(&player, "aligned", SFIREB);
    F_SET(item, OGOODO);
    scroll(&player, "invalid", -1);
    errno = 0;
    result = hd_store_create_player(player.name, &player);
    store_errno = errno;
    if (result != HD_STORE_OK) {
        fprintf(stderr, "Synthetic create status=%d errno=%d\n", result, store_errno);
        fail("native store did not confirm synthetic player creation");
    }
    printf("{\"required_xp\":%ld,\"training_fee\":%ld,\"initial_gold\":%ld,\"initial_xp\":%ld,"
           "\"light_spell_id\":%d,\"vigor_spell_id\":%d,\"fortune_spell_id\":%d}\n",
           required, fee, player.gold, player.experience, SLIGHT, SVIGOR, SFORTU);
}

int main(int argc, char **argv)
{
    require_synthetic_root();
    if (argc != 2) fail("expected seed or inspect");
    if (!strcmp(argv[1], "seed")) seed();
    else if (!strcmp(argv[1], "inspect")) inspect();
    else fail("unknown fixture operation");
    return 0;
}
