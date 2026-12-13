/* Disposable stopped-world bounty setup. This executable is never linked
 * into or exposed as a command in the production game. */
#define main home_fixture_main
#include "home-ownership-fixture.c"
#undef main
#include "hollowdeep_bounty.h"

#define BOUNTY_TEMPLATE_BYTES 1184U
/* stage-voidrealm.py pins harm to registry slot 67; magic-missile retains
 * the original SHURTS slot. No transient staff spell access is used. */
#define BOUNTY_HARM_SPELL 67

static const struct bounty_fixture_target {
    int template_id, room;
    const char *name, *key0, *key1, *key2;
} bounty_fixture_targets[] = {
    {17, 200, "giant rat", "rat", "", ""},
    {40, 240, "sewer rat", "rat", "", ""},
    {322, 3010, "goblin", "goblin", "", ""},
    {502, 3024, "goblin guard", "goblin", "guard", ""},
    {218, 2053, "alligator", "", "", ""},
    {219, 2053, "crocodile", "", "", ""},
    {154, 1392, "the crypt keeper", "keeper", "crypt", ""},
    {319, 967, "pirate captain", "captain", "", ""},
    {331, 3088, "paranoid wizard", "paranoid", "evil", "wizard"}
};

static int bounty_fixture_name(const char *name)
{
    return name && (!strcmp(name, GUEST) || !strcmp(name, STRANGER) || !strcmp(name, BUYER));
}

static int bounty_fixture_room_number(int number)
{
    return number == 1 || number == 2 || number == 1000 || number == 2002 ||
        number == 200 || number == 240 || number == 3010 || number == 3024 ||
        number == 2053 || number == 1392 || number == 967 || number == 3088;
}

static int bounty_fixture_open(const char *path)
{
    struct stat info;
    int fd = open(path, O_WRONLY | O_CREAT | O_NOFOLLOW | O_NONBLOCK, 0600);
    if (fd < 0 || fstat(fd, &info) || !S_ISREG(info.st_mode) ||
        info.st_uid != 65534 || info.st_gid != 65534 || info.st_nlink != 1 ||
        (info.st_mode & 0777) != 0600 || ftruncate(fd, 0))
        fail("bounty fixture output is not an owned disposable regular file");
    return fd;
}

static void bounty_fixture_room(int number, const char *name,
                                const char *const *directions, const int *destinations,
                                unsigned exits_count, int template_id, unsigned monsters,
                                int persist_one)
{
    room location;
    creature *persisted = NULL;
    ctag permanent = {0};
    exit_ exits[4];
    xtag links[4];
    char path[64];
    unsigned i;
    int fd;
    if (!bounty_fixture_room_number(number) || exits_count > 4 || monsters > 6 ||
        (persist_one && !monsters))
        fail("unreviewed bounty room or population");
    for (i = 0; i < exits_count; i++)
        if (!bounty_fixture_room_number(destinations[i]) || strlen(directions[i]) >= sizeof exits[0].name)
            fail("unreviewed bounty route");
    if (monsters) {
        for (i = 0; i < sizeof bounty_fixture_targets / sizeof bounty_fixture_targets[0]; i++)
            if (bounty_fixture_targets[i].template_id == template_id &&
                bounty_fixture_targets[i].room == number) break;
        if (i == sizeof bounty_fixture_targets / sizeof bounty_fixture_targets[0])
            fail("unreviewed permanent bounty target");
    }
    memset(&location, 0, sizeof location);
    memset(exits, 0, sizeof exits);
    memset(links, 0, sizeof links);
    location.rom_num = number;
    snprintf(location.name, sizeof location.name, "%s", name);
    location.short_desc = "An isolated regional bounty replay location.";
    location.long_desc = "Only disposable synthetic characters and enemies enter this replay.";
    location.obj_desc = "";
    for (i = 0; i < exits_count; i++) {
        snprintf(exits[i].name, sizeof exits[i].name, "%s", directions[i]);
        exits[i].room = destinations[i];
        links[i].ext = &exits[i];
        links[i].next_tag = i + 1 < exits_count ? &links[i + 1] : NULL;
    }
    location.first_ext = exits_count ? links : NULL;
    for (i = 0; i < monsters; i++) {
        location.perm_mon[i].misc = template_id;
        location.perm_mon[i].ltime = 0;
        location.perm_mon[i].interval = 3600;
    }
    /* Exercise the native read_rom restoration path, not just fresh spawns.
     * The standalone fixture's pointers/provenance cannot survive into the
     * game process. Its first monster must regain eligibility from the saved
     * permanent population; the other five spawn through add_permcrt_rom. */
    if (persist_one) {
        if (load_crt(template_id, &persisted) < 0 || !persisted ||
            persisted->type != MONSTER || persisted->hpcur != 96 || persisted->hpmax != 96)
            fail("could not load the authoritative synthetic bounty template");
        F_SET(persisted, MPERMT);
        persisted->parent_rom = &location;
        persisted->rom_num = number;
        permanent.crt = persisted;
        location.first_mon = &permanent;
    }
    snprintf(path, sizeof path, "rooms/r%05d", number);
    fd = bounty_fixture_open(path);
    if (write_rom(fd, &location, PERMONLY) || fsync(fd) || close(fd))
        fail("could not write bounded synthetic bounty room");
    if (persisted) {
        persisted->parent_rom = NULL;
        free_crt(persisted);
    }
}

static void bounty_fixture_templates(void)
{
    static const unsigned files[] = {0, 1, 2, 3, 5};
    creature monster;
    char path[64];
    unsigned i, j;
    int fd;
    if (sizeof monster != BOUNTY_TEMPLATE_BYTES || MFILESIZE != 100)
        fail("bounty template ABI differs from the reviewed native world");
    for (i = 0; i < sizeof files / sizeof files[0]; i++) {
        snprintf(path, sizeof path, "objmon/m%02u", files[i]);
        fd = bounty_fixture_open(path);
        if (ftruncate(fd, MFILESIZE * sizeof monster)) fail("bounty template file sizing failed");
        for (j = 0; j < sizeof bounty_fixture_targets / sizeof bounty_fixture_targets[0]; j++) {
            const struct bounty_fixture_target *target = &bounty_fixture_targets[j];
            if ((unsigned)(target->template_id / MFILESIZE) != files[i]) continue;
            memset(&monster, 0, sizeof monster);
            snprintf(monster.name, sizeof monster.name, "%s", target->name);
            snprintf(monster.description, sizeof monster.description, "A disposable %s for native bounty replay.", target->name);
            snprintf(monster.key[0], sizeof monster.key[0], "%s", target->key0);
            snprintf(monster.key[1], sizeof monster.key[1], "%s", target->key1);
            snprintf(monster.key[2], sizeof monster.key[2], "%s", target->key2);
            monster.type = MONSTER;
            monster.fd = -1;
            monster.level = 1;
            /* A full-rank harm cannot one-shot 96 HP: two connected players
             * can both earn genuine native contribution XP before the kill. */
            monster.hpcur = monster.hpmax = 96;
            monster.mpcur = monster.mpmax = 0;
            monster.experience = 100;
            monster.gold = 0;
            monster.strength = monster.dexterity = monster.constitution = 1;
            monster.intelligence = monster.piety = 1;
            monster.thaco = 100;
            monster.ndice = monster.sdice = 1;
            monster.armor = 100;
            if (pwrite(fd, &monster, sizeof monster,
                       (off_t)(target->template_id % MFILESIZE) * sizeof monster) != (ssize_t)sizeof monster)
                fail("bounty template write failed");
        }
        if (fsync(fd) || close(fd)) fail("bounty template publication failed");
    }
}

static void bounty_fixture_players(void)
{
    static const char *const selected[] = {GUEST, STRANGER, BUYER};
    unsigned char raw[RAW_CAPACITY];
    hd_receipt_set receipts;
    creature saved;
    size_t length, native;
    unsigned i;
    for (i = 0; i < sizeof selected / sizeof selected[0]; i++) {
        read_snapshot(selected[i], raw, &length, &native, &receipts);
        memcpy(&saved, raw, sizeof saved);
        if (saved.type != PLAYER || strcmp(saved.name, selected[i]))
            fail("bounty setup encountered an unexpected synthetic player");
        saved.class = MAGE;
        saved.level = 15;
        saved.gold = 1000;
        saved.experience = hd74_xp_for_life_next(14, 0);
        if (saved.experience < 0) fail("bounty setup XP schedule unavailable");
        saved.rom_num = 2;
        saved.hpcur = saved.hpmax = 600;
        saved.mpcur = saved.mpmax = 600;
        saved.strength = saved.dexterity = saved.constitution = saved.intelligence = saved.piety = 20;
        saved.lasttime[LT_SPELL].ltime = saved.lasttime[LT_SPELL].interval = 0;
        saved.lasttime[LT_ATTCK].ltime = saved.lasttime[LT_ATTCK].interval = 0;
        F_CLR(&saved, PSILNC); F_CLR(&saved, PBLIND); F_CLR(&saved, PPOISN); F_CLR(&saved, PDISEA);
        S_SET(&saved, SHURTS);
        S_SET(&saved, BOUNTY_HARM_SPELL);
        memcpy(raw, &saved, sizeof saved);
        rewrite(selected[i], raw, native, &receipts);
    }
}

static void bounty_fixture_world(int reset_players)
{
    static const char *const south[] = {"south"};
    static const char *const east[] = {"east"};
    static const char *const board_routes[] = {"north", "east", "south", "west"};
    static const char *const regional_routes[] = {"north", "west"};
    time_t now = time(NULL);
    unsigned day, parity, weekly;
    int start = 2, central[4], region[2], target_return;
    unsigned i;
    if (now <= 0 || (unsigned long)now > 2147483647UL)
        fail("bounty fixture clock is unavailable");
    day = (unsigned)((unsigned long)now / 86400UL);
    parity = day % 2;
    weekly = 6 + ((day + 3) / 7) % 3;
    bounty_fixture_templates();
    central[0] = bounty_fixture_targets[parity].room;
    central[1] = 1000; central[2] = 2002;
    central[3] = bounty_fixture_targets[weekly].room;
    bounty_fixture_room(1, "Bounty Replay Arrival", south, &start, 1, 0, 0, 0);
    bounty_fixture_room(2, "Town Square", board_routes, central, 4, 0, 0, 0);
    region[0] = bounty_fixture_targets[2 + parity].room; region[1] = 2;
    bounty_fixture_room(1000, "Oceancrest Memorial Fountain", regional_routes, region, 2, 0, 0, 0);
    region[0] = 2053;
    bounty_fixture_room(2002, "Kista Stables and Exercise Yard", regional_routes, region, 2, 0, 0, 0);
    for (i = 0; i < sizeof bounty_fixture_targets / sizeof bounty_fixture_targets[0]; i++) {
        const struct bounty_fixture_target *target = &bounty_fixture_targets[i];
        if (i == 4 || i == 5) {
            if (i != 4 + parity) continue;
        }
        target_return = i < 2 ? 2 : i < 4 ? 1000 : i < 6 ? 2002 : 2;
        bounty_fixture_room(target->room, target->name, i < 6 ? south : east,
                            &target_return, 1, target->template_id, i < 6 ? 6 : 1,
                            i == parity || i == weekly);
    }
    if (reset_players) bounty_fixture_players();
    printf("{\"operation\":\"%s\",\"day\":%u,\"daily_ids\":[%u,%u,%u],"
           "\"daily_rooms\":[%d,%d,2053],\"daily_templates\":[%d,%d,%d],"
           "\"weekly_id\":%u,\"weekly_room\":%d,\"weekly_template\":%d,"
           "\"persisted_daily\":1,\"persisted_weekly\":1,\"players_reset\":%d}\n",
           reset_players ? "bounty-setup" : "bounty-reset-spawns", day,
           parity + 1, parity + 3, parity + 5,
           bounty_fixture_targets[parity].room, bounty_fixture_targets[2 + parity].room,
           bounty_fixture_targets[parity].template_id, bounty_fixture_targets[2 + parity].template_id,
           bounty_fixture_targets[4 + parity].template_id,
           weekly + 1, bounty_fixture_targets[weekly].room,
           bounty_fixture_targets[weekly].template_id, reset_players ? 3 : 0);
}

static void bounty_fixture_state(const char *name)
{
    struct hd_bounty_record record;
    unsigned char raw[RAW_CAPACITY];
    hd_receipt_set receipts;
    creature saved;
    size_t length, native;
    unsigned i;
    if (!bounty_fixture_name(name) || !hd_bounty_read(name, &record))
        fail("bounty state requires an allowed readable synthetic character");
    read_snapshot(name, raw, &length, &native, &receipts);
    memcpy(&saved, raw, sizeof saved);
    printf("{\"name\":\"%s\",\"revision\":%u,\"active_id\":%u,\"active_cycle\":%u,"
           "\"progress\":%u,\"completed\":%u,\"reputation\":%u,\"gold\":%ld,"
           "\"experience\":%ld,\"room\":%d,\"last_claim\":[",
           name, record.revision, record.active_id, record.active_cycle, record.progress,
           record.completed, record.reputation, saved.gold, saved.experience, saved.rom_num);
    for (i = 0; i < HD_BOUNTY_CONTRACTS; i++) printf("%s%u", i ? "," : "", record.last_claim[i]);
    printf("],\"history_count\":%u,\"history_id\":[", record.history_count);
    for (i = 0; i < HD_BOUNTY_HISTORY; i++) printf("%s%u", i ? "," : "", record.history_id[i]);
    printf("],\"history_day\":[");
    for (i = 0; i < HD_BOUNTY_HISTORY; i++) printf("%s%u", i ? "," : "", record.history_day[i]);
    printf("]}\n");
}

#ifndef BOUNTY_FIXTURE_MAIN
#define BOUNTY_FIXTURE_MAIN main
#endif
int BOUNTY_FIXTURE_MAIN(int argc, char **argv)
{
    if (argc >= 2 && !strncmp(argv[1], "bounty-", 7)) {
        require_root();
        if (argc == 3 && !strcmp(argv[1], "bounty-state") && bounty_fixture_name(argv[2])) {
            bounty_fixture_state(argv[2]);
            return 0;
        }
        if (argc != 2) fail("unknown bounty fixture operation");
        marker("/.home-ownership-mutation-window", MUTATION_SIGNATURE);
        if (!strcmp(argv[1], "bounty-setup")) bounty_fixture_world(1);
        else if (!strcmp(argv[1], "bounty-reset-spawns")) bounty_fixture_world(0);
        else if (!strcmp(argv[1],"bounty-standing")) {
            unsigned char raw[RAW_CAPACITY];
            size_t length,native;
            hd_receipt_set set;
            unsigned i,found=0;
            read_snapshot(GUEST,raw,&length,&native,&set);
            /* GUEST has already completed the ordinary claim and restart tests.
             * Raise only its two reputation counters in the stopped test jail. */
            for (i=0;i<set.count;i++) {
                if (!strcmp(set.entries[i].claim_id,HD_BOUNTY_RECEIPT_2)) {
                    memcpy(set.entries[i].manifest_sha256,"00000020",8);
                    found++;
                }
                if (!strcmp(set.entries[i].claim_id,HD_REGIONAL_ID)) {
                    memcpy(set.entries[i].manifest_sha256+16,"00000014",8);
                    found++;
                }
            }
            if (found!=2) fail("missing synthetic standing");
            rewrite(GUEST,raw,native,&set);
            puts("{}");
        }
        else fail("unknown bounty fixture mutation");
        return 0;
    }
    return home_fixture_main(argc, argv);
}
