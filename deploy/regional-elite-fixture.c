/* Disposable native elite replay support. This is a separate executable,
 * never a command or a linked object in the production game. All identities,
 * rooms and mutations are bounded to the protected synthetic replay jail.
 * The candidate m08 is read-only: every elite must spawn in the real server.
 */
#define BOUNTY_FIXTURE_MAIN bounty_fixture_main
#include "bounty-fixture.c"
#undef BOUNTY_FIXTURE_MAIN
#include "hollowdeep_elite.h"

#define ELITE_FIXTURE_ROOM_LIMIT (2U * 1024U * 1024U)
#define ELITE_FIXTURE_OBJECT_LIMIT 512U
#define ELITE_FIXTURE_MONSTER_LIMIT 32U
#define ELITE_FIXTURE_EXIT_LIMIT 32U
#define ELITE_FIXTURE_DEPTH_LIMIT 8U
#define ELITE_FIXTURE_HP 2000

static const struct elite_fixture_profile {
    const char *token, *room_name, *name, *key, *second, *description;
    int room, template_id, level, hp, xp, gold, armor, thaco;
    int ndice, sdice, pdice, strength, dexterity, constitution, intelligence, piety, male;
} elite_fixture_profiles[] = {
    {"brood", "Cramped Sewer Alcove", "Guttermaw Broodmother", "guttermaw", "broodmother",
     "Scarred sewer fur parts around a nest of razor-sharp fangs.",
     256, 800, 5, 90, 110, 25, 60, 15, 2, 4, 1, 12, 12, 14, 3, 4, 0},
    {"captain", "Goblin Meeting Room", "Ironbanner Captain", "ironbanner", "captain",
     "A veteran goblin watches from behind a battered iron shield.",
     3042, 801, 8, 160, 250, 50, 40, 12, 3, 3, 1, 16, 14, 15, 10, 5, 1},
    {"moat", "Moat Around the Kista Towers", "Old Moatback", "moatback", "crocodile",
     "Dark overlapping scales cover this immense, patient crocodile.",
     2058, 802, 10, 210, 400, 0, 20, 10, 3, 4, 2, 17, 12, 17, 4, 3, 1},
    /* This is the inherited bounty fixture's ordinary giant-rat control.
     * It is loaded by the native engine from its existing m00 record. */
    {"control", "giant rat", "giant rat", "rat", "", "",
     200, 17, 1, 96, 100, 0, 100, 100, 1, 1, 0, 1, 1, 1, 1, 1, 0}
};

struct elite_fixture_room_file {
    unsigned char *bytes;
    size_t length, monster_count_at, monster_at[ELITE_FIXTURE_MONSTER_LIMIT], floor_at, descriptions_at;
    room header;
    int exits, monsters, floor_objects;
    unsigned all_objects;
};

static int elite_fixture_kind(const char *token)
{
    unsigned kind;
    if (token) for (kind = 0; kind < 4; ++kind)
        if (!strcmp(token, elite_fixture_profiles[kind].token)) return (int)kind;
    return -1;
}

static int elite_fixture_location(const char *token, int *number)
{
    int kind = elite_fixture_kind(token);
    if (kind >= 0) { *number = elite_fixture_profiles[kind].room; return 1; }
    if (token && !strcmp(token, "hub")) { *number = 2; return 1; }
    if (token && !strcmp(token, "keep")) { *number = -1; return 1; }
    return 0;
}

static int elite_fixture_player_name(const char *name)
{
    return bounty_fixture_name(name) || (name && !strcmp(name, OWNER));
}

static void elite_fixture_json(const char *text, size_t capacity)
{
    size_t i;
    putchar('"');
    for (i = 0; i < capacity && text[i]; ++i) {
        unsigned char c = (unsigned char)text[i];
        if (c == '"' || c == '\\') { putchar('\\'); putchar(c); }
        else if (c < 32 || c > 126) printf("\\u%04x", (unsigned)c);
        else putchar(c);
    }
    putchar('"');
}

static int elite_fixture_directory(const char *name)
{
    struct stat info;
    int fd = open(name, O_RDONLY | O_DIRECTORY | O_NOFOLLOW);
    if (fd < 0 || fstat(fd, &info) || !S_ISDIR(info.st_mode) ||
        info.st_uid != 65534 || info.st_gid != 65534 || (info.st_mode & 0777) != 0700)
        fail("elite replay directory is not owned and isolated");
    return fd;
}

static int elite_fixture_readonly(int directory, const char *name, size_t maximum,
                                  struct stat *info)
{
    int fd = openat(directory, name, O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0 || fstat(fd, info) || !S_ISREG(info->st_mode) ||
        info->st_uid != 65534 || info->st_gid != 65534 || info->st_nlink != 1 ||
        (info->st_mode & 0777) != 0600 || info->st_size < 1 ||
        (uintmax_t)info->st_size > maximum)
        fail("elite replay input is not an owned bounded regular file");
    return fd;
}

static int elite_fixture_same_file(const struct stat *before, const struct stat *after)
{
    return before->st_dev == after->st_dev && before->st_ino == after->st_ino &&
        before->st_size == after->st_size && before->st_mtime == after->st_mtime &&
        before->st_ctime == after->st_ctime && after->st_nlink == 1 &&
        after->st_uid == 65534 && after->st_gid == 65534 &&
        S_ISREG(after->st_mode) && (after->st_mode & 0777) == 0600;
}

static void elite_fixture_read_all(int fd, unsigned char *bytes, size_t length)
{
    size_t used = 0;
    ssize_t count;
    while (used < length) {
        count = read(fd, bytes + used, length - used);
        if (count < 0 && errno == EINTR) continue;
        if (count <= 0) fail("elite replay input is truncated");
        used += (size_t)count;
    }
    {
        unsigned char extra;
        do { count = read(fd, &extra, 1); } while (count < 0 && errno == EINTR);
        if (count != 0) fail("elite replay input changed during inspection");
    }
}

static void elite_fixture_write_all(int fd, const void *bytes, size_t length)
{
    const unsigned char *p = bytes;
    size_t used = 0;
    ssize_t count;
    while (used < length) {
        count = write(fd, p + used, length - used);
        if (count < 0 && errno == EINTR) continue;
        if (count <= 0) fail("elite replay output could not be completed");
        used += (size_t)count;
    }
}

static void elite_fixture_template(creature *monster, unsigned kind)
{
    const struct elite_fixture_profile *p;
    if (kind >= HD_ELITE_COUNT) fail("unknown elite template definition");
    p = &elite_fixture_profiles[kind];
    memset(monster, 0, sizeof *monster);
    snprintf(monster->name, sizeof monster->name, "%s", p->name);
    snprintf(monster->description, sizeof monster->description, "%s", p->description);
    snprintf(monster->key[0], sizeof monster->key[0], "%s", p->key);
    snprintf(monster->key[1], sizeof monster->key[1], "%s", p->second);
    snprintf(monster->key[2], sizeof monster->key[2], "elite");
    monster->type = MONSTER; monster->fd = -1;
    monster->level = p->level; monster->alignment = -200;
    monster->strength = p->strength; monster->dexterity = p->dexterity;
    monster->constitution = p->constitution; monster->intelligence = p->intelligence;
    monster->piety = p->piety;
    monster->hpcur = monster->hpmax = p->hp;
    monster->experience = p->xp; monster->gold = p->gold;
    monster->armor = p->armor; monster->thaco = p->thaco;
    monster->ndice = p->ndice; monster->sdice = p->sdice; monster->pdice = p->pdice;
    F_SET(monster, MNOPRE); F_SET(monster, MUNSTL); F_SET(monster, MNRGLD);
    if (p->male) F_SET(monster, MMALES);
}

/* Compare complete records, including every serialized zero, before allowing
 * an elite operation. No operation opens m08 with any write flag. The parent
 * replay also compares the whole m08 candidate SHA-256 before and after. */
static void elite_fixture_templates(void)
{
    unsigned char *bytes;
    creature expected;
    struct stat before, after;
    unsigned kind;
    int directory, fd;
    if (sizeof(creature) != 1184 || sizeof(object) != 352 || sizeof(exit_) != 44 ||
        sizeof(lasttime) != 12 || offsetof(object, first_obj) != 336 || MFILESIZE != 100)
        fail("elite fixture differs from the reviewed serialized native ABI");
    directory = elite_fixture_directory("objmon");
    fd = elite_fixture_readonly(directory, "m08", 100U * 1184U, &before);
    if (before.st_size != 100 * 1184) fail("elite candidate m08 size differs");
    bytes = malloc((size_t)before.st_size);
    if (!bytes) fail("elite template inspection allocation failed");
    elite_fixture_read_all(fd, bytes, (size_t)before.st_size);
    if (fstat(fd, &after) || !elite_fixture_same_file(&before, &after))
        fail("elite candidate m08 changed during inspection");
    for (kind = 0; kind < HD_ELITE_COUNT; ++kind) {
        elite_fixture_template(&expected, kind);
        if (memcmp(bytes + kind * sizeof expected, &expected, sizeof expected))
            fail("elite candidate template bytes differ from the reviewed definition");
    }
    free(bytes); close(fd); close(directory);
}

static void elite_fixture_coin_definition(object *coins)
{
    memset(coins, 0, sizeof *coins);
    snprintf(coins->name, sizeof coins->name, "gold coins");
    snprintf(coins->description, sizeof coins->description,
             "Synthetic ordinary coin substrate for the isolated elite replay.");
    snprintf(coins->key[0], sizeof coins->key[0], "gold");
    snprintf(coins->key[1], sizeof coins->key[1], "coin");
    snprintf(coins->key[2], sizeof coins->key[2], "coins");
    coins->type = MONEY;
    coins->value = 1; coins->weight = 1;
    coins->shotsmax = coins->shotscur = 1;
    F_SET(coins, OSOMEA);
}

/* Only the isolated jail receives this ordinary object-0 substrate. Real
 * elite gold and corpse handling remain unchanged: native corpse release
 * loads object 0 and replaces its value/name before releasing shared loot.
 * O_EXCL refuses every existing regular file, directory, symlink or collision;
 * no production object file is copied, replaced or accepted as fixture data. */
static void elite_fixture_coins(void)
{
    object *records;
    struct stat info;
    int directory, fd;
    if (OFILESIZE != 100 || sizeof(object) != 352)
        fail("synthetic coin file differs from the reviewed native ABI");
    records = calloc(OFILESIZE, sizeof *records);
    if (!records) fail("synthetic coin template allocation failed");
    elite_fixture_coin_definition(&records[0]);
    directory = elite_fixture_directory("objmon");
    fd = openat(directory, "o00", O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_NONBLOCK, 0600);
    if (fd < 0 || fstat(fd, &info) || !S_ISREG(info.st_mode) ||
        info.st_uid != 65534 || info.st_gid != 65534 || info.st_nlink != 1 ||
        (info.st_mode & 0777) != 0600)
        fail("synthetic coin template already exists or its output is not isolated");
    elite_fixture_write_all(fd, records, OFILESIZE * sizeof *records);
    if (fsync(fd) || close(fd) || fsync(directory))
        fail("synthetic coin template publication was not confirmed");
    close(directory); free(records);
}

static void elite_fixture_take(size_t length, size_t *position, size_t count)
{
    if (*position > length || count > length - *position)
        fail("elite saved room is truncated");
    *position += count;
}

static int elite_fixture_count(const unsigned char *bytes, size_t length, size_t *position,
                               unsigned maximum)
{
    int count;
    size_t start = *position;
    elite_fixture_take(length, position, sizeof count);
    memcpy(&count, bytes + start, sizeof count);
    if (count < 0 || (unsigned)count > maximum) fail("elite saved room count exceeds bounds");
    return count;
}

static void elite_fixture_scan_objects(const unsigned char *bytes, size_t length,
                                       size_t *position, int count, unsigned depth,
                                       unsigned *nodes)
{
    int i, children;
    if ((count && depth > ELITE_FIXTURE_DEPTH_LIMIT) || count < 0 ||
        (unsigned)count > ELITE_FIXTURE_OBJECT_LIMIT - *nodes)
        fail("elite saved object tree exceeds bounds");
    for (i = 0; i < count; ++i) {
        if (*nodes >= ELITE_FIXTURE_OBJECT_LIMIT)
            fail("elite saved object tree exceeds its total node bound");
        elite_fixture_take(length, position, sizeof(object));
        children = elite_fixture_count(bytes, length, position, ELITE_FIXTURE_OBJECT_LIMIT);
        ++*nodes;
        elite_fixture_scan_objects(bytes, length, position, children, depth + 1, nodes);
    }
}

static void elite_fixture_parse_room(struct elite_fixture_room_file *file, int number)
{
    size_t position = 0, start;
    int i, count;
    unsigned nodes = 0;
    elite_fixture_take(file->length, &position, sizeof file->header);
    memcpy(&file->header, file->bytes, sizeof file->header);
    if (file->header.rom_num != number ||
        !memchr(file->header.name, 0, sizeof file->header.name))
        fail("elite saved room identity differs");
    file->exits = elite_fixture_count(file->bytes, file->length, &position, ELITE_FIXTURE_EXIT_LIMIT);
    elite_fixture_take(file->length, &position, (size_t)file->exits * sizeof(exit_));
    file->monster_count_at = position;
    file->monsters = elite_fixture_count(file->bytes, file->length, &position, ELITE_FIXTURE_MONSTER_LIMIT);
    for (i = 0; i < file->monsters; ++i) {
        file->monster_at[i] = position;
        elite_fixture_take(file->length, &position, sizeof(creature));
        count = elite_fixture_count(file->bytes, file->length, &position, ELITE_FIXTURE_OBJECT_LIMIT);
        elite_fixture_scan_objects(file->bytes, file->length, &position, count, 1, &nodes);
    }
    file->floor_at = position;
    file->floor_objects = elite_fixture_count(file->bytes, file->length, &position, ELITE_FIXTURE_OBJECT_LIMIT);
    elite_fixture_scan_objects(file->bytes, file->length, &position, file->floor_objects, 1, &nodes);
    file->descriptions_at = position;
    for (i = 0; i < 3; ++i) {
        count = elite_fixture_count(file->bytes, file->length, &position, 4096);
        start = position;
        elite_fixture_take(file->length, &position, (size_t)count);
        if (count && (file->bytes[position - 1] || memchr(file->bytes + start, 0, (size_t)count - 1)))
            fail("elite room description is not terminated canonically");
    }
    if (position != file->length) fail("elite saved room has trailing bytes");
    file->all_objects = nodes;
}

static int elite_fixture_room_number(int number)
{
    unsigned kind;
    if (number == 2) return 1;
    for (kind = 0; kind < 4; ++kind)
        if (number == elite_fixture_profiles[kind].room) return 1;
    return 0;
}

static void elite_fixture_read_room(int number, struct elite_fixture_room_file *file,
                                   struct stat *original)
{
    char name[32];
    struct stat after;
    int directory, fd;
    if (!elite_fixture_room_number(number)) fail("unreviewed elite replay room");
    memset(file, 0, sizeof *file);
    snprintf(name, sizeof name, "r%05d", number);
    directory = elite_fixture_directory("rooms");
    fd = elite_fixture_readonly(directory, name, ELITE_FIXTURE_ROOM_LIMIT, original);
    file->length = (size_t)original->st_size;
    file->bytes = malloc(file->length);
    if (!file->bytes) fail("elite room inspection allocation failed");
    elite_fixture_read_all(fd, file->bytes, file->length);
    if (fstat(fd, &after) || !elite_fixture_same_file(original, &after))
        fail("elite saved room changed during inspection");
    close(fd); close(directory);
    elite_fixture_parse_room(file, number);
}

static int elite_fixture_monster_matches(const creature *monster, unsigned kind)
{
    const struct elite_fixture_profile *p;
    if (kind >= 4) return 0;
    p = &elite_fixture_profiles[kind];
    return monster->type == MONSTER && F_ISSET(monster, MPERMT) &&
        !strncmp(monster->name, p->name, sizeof monster->name) &&
        !strncmp(monster->key[0], p->key, sizeof monster->key[0]) &&
        !strncmp(monster->key[1], p->second, sizeof monster->key[1]) &&
        !strncmp(monster->key[2], kind < HD_ELITE_COUNT ? "elite" : "", sizeof monster->key[2]) &&
        monster->level == p->level && monster->class == 0 && monster->race == 0 &&
        monster->hpmax == p->hp && monster->hpcur > 0 && monster->hpcur <= p->hp &&
        monster->experience == p->xp && monster->armor == p->armor && monster->thaco == p->thaco &&
        monster->ndice == p->ndice && monster->sdice == p->sdice && monster->pdice == p->pdice &&
        !F_ISSET(monster, MCHARM) && !F_ISSET(monster, MDMFOL) && !F_ISSET(monster, MUNKIL);
}

/* Atomic replacement in the disposable room directory. The floor-object
 * section and all three descriptions are copied byte-for-byte, including
 * arbitrary ordinary loot. No native write_rom(PERMONLY) filtering occurs. */
static void elite_fixture_replace_room(const struct elite_fixture_room_file *file,
                                       const struct stat *original, const room *header,
                                       const exit_ *exits, int exits_count)
{
    char name[32], temporary[48];
    struct stat current, temp_info;
    int directory, fd, zero = 0;
    if (!elite_fixture_room_number(header->rom_num) || exits_count < 0 || exits_count > 4)
        fail("unreviewed elite replay room replacement");
    snprintf(name, sizeof name, "r%05d", header->rom_num);
    snprintf(temporary, sizeof temporary, ".elite-fixture-r%05d", header->rom_num);
    directory = elite_fixture_directory("rooms");
    if (fstatat(directory, name, &current, AT_SYMLINK_NOFOLLOW) ||
        !elite_fixture_same_file(original, &current)) fail("elite room changed before replacement");
    fd = openat(directory, temporary, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_NONBLOCK, 0600);
    if (fd < 0 || fstat(fd, &temp_info) || !S_ISREG(temp_info.st_mode) ||
        temp_info.st_uid != 65534 || temp_info.st_gid != 65534 || temp_info.st_nlink != 1 ||
        (temp_info.st_mode & 0777) != 0600) fail("elite room temporary output is not isolated");
    elite_fixture_write_all(fd, header, sizeof *header);
    elite_fixture_write_all(fd, &exits_count, sizeof exits_count);
    elite_fixture_write_all(fd, exits, (size_t)exits_count * sizeof *exits);
    elite_fixture_write_all(fd, &zero, sizeof zero);
    elite_fixture_write_all(fd, file->bytes + file->floor_at, file->length - file->floor_at);
    if (fsync(fd) || close(fd) ||
        fstatat(directory, name, &current, AT_SYMLINK_NOFOLLOW) ||
        !elite_fixture_same_file(original, &current) ||
        renameat(directory, temporary, directory, name) || fsync(directory))
        fail("elite room replacement was not confirmed");
    close(directory);
}

static void elite_fixture_setup_room(int kind)
{
    static const char *const directions[] = {"north", "east", "south", "west"};
    struct elite_fixture_room_file file;
    struct stat original;
    room header;
    exit_ exits[4];
    int i, number, slot = -1, count;
    if (kind < -1 || kind >= 4) fail("unknown elite setup room");
    number = kind < 0 ? 2 : elite_fixture_profiles[kind].room;
    elite_fixture_read_room(number, &file, &original);
    header = file.header;
    if (kind >= 0 && strcmp(header.name, elite_fixture_profiles[kind].room_name))
        fail("elite lair name differs from candidate world");
    if (kind >= 0 && (unsigned)kind < HD_ELITE_COUNT) {
        for (i = 0; i < 10; ++i) if (header.perm_mon[i].misc == elite_fixture_profiles[kind].template_id) {
            if (slot >= 0) fail("elite candidate has duplicate permanent slots");
            slot = i;
        }
        if (slot < 0 || file.monsters) fail("elite setup requires the fresh reviewed candidate lair");
    }
    if (kind < 0 && file.monsters) fail("elite setup refuses an occupied synthetic hub");
    if (kind == 3) for (i = 0; i < file.monsters; ++i) {
        creature control;
        int inventory;
        memcpy(&control, file.bytes + file.monster_at[i], sizeof control);
        memcpy(&inventory, file.bytes + file.monster_at[i] + sizeof control, sizeof inventory);
        if (!elite_fixture_monster_matches(&control, 3) || inventory)
            fail("elite setup refuses an unrelated ordinary control population");
    }
    /* There are no ordinary actors or ambient item generators in these
     * isolated combat rooms. Existing room names, flags, descriptions and
     * saved floor objects remain exactly those supplied by the candidate. */
    memset(header.random, 0, sizeof header.random); header.traffic = 0;
    memset(header.perm_mon, 0, sizeof header.perm_mon);
    memset(header.perm_obj, 0, sizeof header.perm_obj);
    header.first_ply = NULL; header.first_mon = NULL;
    memset(exits, 0, sizeof exits);
    if (kind < 0) {
        count = 4;
        for (i = 0; i < count; ++i) {
            snprintf(exits[i].name, sizeof exits[i].name, "%s", directions[i]);
            exits[i].room = elite_fixture_profiles[i].room;
        }
    } else {
        count = 1;
        snprintf(exits[0].name, sizeof exits[0].name, "west"); exits[0].room = 2;
        if (slot < 0) slot = 0;
        header.perm_mon[slot].misc = elite_fixture_profiles[kind].template_id;
        header.perm_mon[slot].ltime = 0;
        /* Only disposable respawn timing changes. Creature records, native
         * random numbers, contribution awards and loot code remain real. */
        header.perm_mon[slot].interval = 1;
    }
    elite_fixture_replace_room(&file, &original, &header, exits, count);
    free(file.bytes);
}

static void elite_fixture_reset_room(unsigned kind)
{
    struct elite_fixture_room_file file;
    struct stat original;
    room header;
    creature monster;
    exit_ exits[4];
    int i, slot = -1;
    if (kind >= 4) fail("unknown elite reset room");
    elite_fixture_read_room(elite_fixture_profiles[kind].room, &file, &original);
    header = file.header;
    if (strcmp(header.name, elite_fixture_profiles[kind].room_name) || file.exits != 1)
        fail("elite reset requires an isolated configured lair");
    memcpy(exits, file.bytes + sizeof(room) + sizeof(int), sizeof(exit_));
    if (strncmp(exits[0].name, "west", sizeof exits[0].name) || exits[0].room != 2)
        fail("elite reset route differs from the configured lair");
    for (i = 0; i < 10; ++i) {
        if (header.random[i] || header.perm_obj[i].misc)
            fail("elite reset found an ambient native generator");
        if (!header.perm_mon[i].misc) continue;
        if (header.perm_mon[i].misc != elite_fixture_profiles[kind].template_id || slot >= 0 ||
            header.perm_mon[i].interval != 1) fail("elite reset permanent population differs");
        slot = i;
    }
    if (header.traffic || slot < 0 || file.monsters > 1)
        fail("elite reset population exceeds the isolated encounter");
    for (i = 0; i < file.monsters; ++i) {
        memcpy(&monster, file.bytes + file.monster_at[i], sizeof monster);
        if (!elite_fixture_monster_matches(&monster, kind))
            fail("elite reset refuses an unrelated or altered saved creature");
        /* A living encounter should have no reward inventory. Refuse to
         * destroy any unexpected native inventory during sample resets. */
        {
            int inventory;
            memcpy(&inventory, file.bytes + file.monster_at[i] + sizeof monster, sizeof inventory);
            if (inventory) fail("elite reset refuses a monster carrying saved objects");
        }
    }
    header.perm_mon[slot].ltime = 0;
    header.first_mon = NULL; header.first_ply = NULL;
    elite_fixture_replace_room(&file, &original, &header, exits, file.exits);
    free(file.bytes);
}

static void elite_fixture_item(const object *entry, unsigned node, unsigned parent,
                               unsigned depth, unsigned slot, unsigned counts[HD_ELITE_COUNT])
{
    int kind = hd_elite_item_kind(entry);
    if (kind >= 0 && (unsigned)kind < HD_ELITE_COUNT) ++counts[kind];
    printf("{\"node\":%u,\"parent\":%u,\"depth\":%u,\"slot\":%u,\"name\":",
           node, parent, depth, slot);
    elite_fixture_json(entry->name, sizeof entry->name);
    printf(",\"key\":"); elite_fixture_json(entry->key[2], sizeof entry->key[2]);
    printf(",\"value\":%ld,\"type\":%u,\"wear\":%u,\"worn\":%d,"
           "\"durability\":%d,\"maximum_durability\":%d,\"elite\":%d,\"prefix\":\"",
           entry->value, (unsigned char)entry->type, (unsigned char)entry->wearflag,
           !!F_ISSET(entry, OWEARS), entry->shotscur, entry->shotsmax, kind);
    hex(entry, offsetof(object, first_obj)); printf("\"}");
}

static void elite_fixture_print_raw_objects(const unsigned char *bytes, size_t length,
                                            size_t *position, int count, unsigned parent,
                                            unsigned depth, unsigned *nodes,
                                            unsigned counts[HD_ELITE_COUNT])
{
    object entry;
    unsigned node;
    int i, children;
    if ((count && depth > ELITE_FIXTURE_DEPTH_LIMIT) || count < 0 ||
        (unsigned)count > ELITE_FIXTURE_OBJECT_LIMIT - *nodes)
        fail("elite object inspection exceeds bounds");
    for (i = 0; i < count; ++i) {
        size_t start = *position;
        if (*nodes >= ELITE_FIXTURE_OBJECT_LIMIT)
            fail("elite object inspection exceeds its total node bound");
        elite_fixture_take(length, position, sizeof entry);
        memcpy(&entry, bytes + start, sizeof entry);
        children = elite_fixture_count(bytes, length, position, ELITE_FIXTURE_OBJECT_LIMIT);
        node = ++*nodes;
        if (node > 1) putchar(',');
        elite_fixture_item(&entry, node, parent, depth, 0, counts);
        elite_fixture_print_raw_objects(bytes, length, position, children, node,
                                        depth + 1, nodes, counts);
    }
}

static void elite_fixture_room_state(unsigned kind)
{
    struct elite_fixture_room_file file;
    struct stat original;
    creature monster;
    size_t position;
    unsigned i, nodes = 0, counts[HD_ELITE_COUNT] = {0};
    int children;
    if (kind >= 4) fail("unknown elite room inspection");
    elite_fixture_read_room(elite_fixture_profiles[kind].room, &file, &original);
    printf("{\"kind\":\"%s\",\"room\":%d,\"name\":", elite_fixture_profiles[kind].token,
           file.header.rom_num);
    elite_fixture_json(file.header.name, sizeof file.header.name);
    printf(",\"saved_only\":true,\"permanent\":[");
    for (i = 0; i < 10; ++i) {
        if (i) putchar(',');
        printf("{\"slot\":%u,\"template\":%d,\"time\":%ld,\"interval\":%ld}", i,
               file.header.perm_mon[i].misc, file.header.perm_mon[i].ltime,
               file.header.perm_mon[i].interval);
    }
    printf("],\"monsters\":[");
    for (i = 0; i < (unsigned)file.monsters; ++i) {
        unsigned inventory_nodes = 0, inventory_counts[HD_ELITE_COUNT] = {0};
        memcpy(&monster, file.bytes + file.monster_at[i], sizeof monster);
        if (i) putchar(',');
        printf("{\"name\":"); elite_fixture_json(monster.name, sizeof monster.name);
        printf(",\"hp\":%d,\"maximum_hp\":%d,\"level\":%u,\"experience\":%ld,"
               "\"permanent\":%d,\"profile_matches\":%s,\"inventory\":[",
               monster.hpcur, monster.hpmax, (unsigned char)monster.level, monster.experience,
               !!F_ISSET(&monster, MPERMT), elite_fixture_monster_matches(&monster, kind) ? "true" : "false");
        position = file.monster_at[i] + sizeof monster;
        children = elite_fixture_count(file.bytes, file.length, &position, ELITE_FIXTURE_OBJECT_LIMIT);
        elite_fixture_print_raw_objects(file.bytes, file.length, &position, children, 0, 0,
                                        &inventory_nodes, inventory_counts);
        printf("],\"elite_counts\":[%u,%u,%u]}", inventory_counts[0], inventory_counts[1], inventory_counts[2]);
    }
    printf("],\"objects\":[");
    position = file.floor_at;
    children = elite_fixture_count(file.bytes, file.length, &position, ELITE_FIXTURE_OBJECT_LIMIT);
    elite_fixture_print_raw_objects(file.bytes, file.length, &position, children, 0, 0, &nodes, counts);
    printf("],\"object_nodes\":%u,\"elite_counts\":[%u,%u,%u]}\n", nodes, counts[0], counts[1], counts[2]);
    free(file.bytes);
}

static void elite_fixture_carried(const otag *tag, const creature *player, const object *parent,
                                  unsigned parent_node, unsigned depth, unsigned *nodes,
                                  unsigned counts[HD_ELITE_COUNT])
{
    unsigned siblings = 0, node;
    for (; tag; tag = tag->next_tag) {
        const object *entry = tag->obj;
        if (!entry || ++siblings > 80 || depth > 7 || *nodes >= 80 || entry->parent_rom ||
            (parent ? (entry->parent_obj != parent || entry->parent_crt != NULL) :
                      (entry->parent_obj != NULL || entry->parent_crt != player)))
            fail("elite native inventory parents or bounds differ");
        node = ++*nodes;
        if (node > 1) putchar(',');
        elite_fixture_item(entry, node, parent_node, depth, 0, counts);
        elite_fixture_carried(entry->first_obj, player, entry, node, depth + 1, nodes, counts);
    }
}

static void elite_fixture_player_state(const char *name)
{
    unsigned char raw[RAW_CAPACITY];
    hd_receipt_set receipts;
    creature *player = NULL;
    size_t length, native;
    unsigned i, nodes = 0, counts[HD_ELITE_COUNT] = {0};
    if (!elite_fixture_player_name(name)) fail("unreviewed elite replay identity");
    read_snapshot(name, raw, &length, &native, &receipts);
    if (hd_store_load_player(name, &player) != HD_STORE_OK || !player ||
        player->type != PLAYER || strcmp(player->name, name))
        fail("native reader did not load the elite replay player");
    /* The atomic live-save adapter serializes every readied item as an
     * inventory root. The raw native reader reconstructs those roots in
     * first_obj and clears ready[]. Do not silently omit equipment if this
     * reader contract changes in a future candidate. */
    for (i = 0; i < MAXWEAR; ++i) if (player->ready[i])
        fail("elite snapshot reader unexpectedly moved saved gear into ready slots");
    printf("{\"name\":\"%s\",\"room\":%d,\"class\":%u,\"level\":%u,"
           "\"hp\":%d,\"maximum_hp\":%d,\"mp\":%d,\"maximum_mp\":%d,"
           "\"gold\":%ld,\"experience\":%ld,\"counterattack\":%s,"
           "\"bare_damage\":[%d,%d,%d],\"inventory\":[",
           name, player->rom_num, (unsigned char)player->class, (unsigned char)player->level,
           player->hpcur, player->hpmax, player->mpcur, player->mpmax, player->gold,
           player->experience, F_ISSET(player, PNOAAT) ? "false" : "true",
           player->ndice, player->sdice, player->pdice);
    elite_fixture_carried(player->first_obj, player, NULL, 0, 0, &nodes, counts);
    printf("],\"object_nodes\":%u,\"elite_counts\":[%u,%u,%u],\"quests\":\"", nodes,
           counts[0], counts[1], counts[2]);
    hex(player->quests, sizeof player->quests); printf("\",\"proficiency\":\"");
    hex(player->proficiency, sizeof player->proficiency); printf("\",\"realm\":\"");
    hex(player->realm, sizeof player->realm); printf("\",\"reserved_timers\":\"");
    hex(&player->lasttime[40], 5 * sizeof(lasttime));
    printf("\",\"roster\":\""); hex(receipts.roster, receipts.roster_size);
    printf("\",\"home\":\""); hex(receipts.home, receipts.home_size);
    printf("\",\"claims\":%u,\"receipts\":{", (unsigned)receipts.count);
    for (i = 0; i < receipts.count; ++i) {
        if (i) putchar(',');
        elite_fixture_json(receipts.entries[i].claim_id, sizeof receipts.entries[i].claim_id);
        putchar(':');
        elite_fixture_json(receipts.entries[i].manifest_sha256, sizeof receipts.entries[i].manifest_sha256);
    }
    printf("}}\n"); free_crt(player);
}

static void elite_fixture_player(const char *name, const char *mode, const char *location, int witness)
{
    unsigned char raw[RAW_CAPACITY], check[RAW_CAPACITY];
    hd_receipt_set receipts, checked_receipts;
    creature saved;
    size_t length, native, checked_length, checked_native;
    int number, recover;
    if ((witness ? strcmp(name, OWNER) : !bounty_fixture_name(name)) ||
        !elite_fixture_location(location, &number)) fail("unreviewed elite player setup");
    recover = !strcmp(mode, "recover");
    if (!recover && strcmp(mode, "observe") && strcmp(mode, "counter") && strcmp(mode, "fast"))
        fail("unreviewed elite combat mode");
    read_snapshot(name, raw, &length, &native, &receipts);
    memcpy(&saved, raw, sizeof saved);
    if (saved.type != PLAYER || strcmp(saved.name, name) ||
        (!witness && (saved.class < ASSASSIN || saved.class >= CARETAKER)))
        fail("elite combat setup requires an existing mortal synthetic character");
    if (witness) saved.class = CARETAKER;
    if (number >= 0) saved.rom_num = number;
    if (!recover) {
        saved.hpmax = saved.mpmax = ELITE_FIXTURE_HP;
        saved.strength = saved.dexterity = 12;
        saved.constitution = saved.intelligence = saved.piety = 20;
        saved.ndice = saved.sdice = 1;
        saved.pdice = !strcmp(mode, "fast") ? 220 : 5;
        if (!strcmp(mode, "counter") && !witness) F_CLR(&saved, PNOAAT);
        else F_SET(&saved, PNOAAT);
    }
    saved.hpcur = saved.hpmax; saved.mpcur = saved.mpmax;
    saved.lasttime[LT_SPELL].ltime = saved.lasttime[LT_SPELL].interval = 0;
    saved.lasttime[LT_ATTCK].ltime = saved.lasttime[LT_ATTCK].interval = 0;
    F_CLR(&saved, PSILNC); F_CLR(&saved, PBLIND); F_CLR(&saved, PPOISN); F_CLR(&saved, PDISEA);
    F_CLR(&saved, PFEARS); F_CLR(&saved, PWIMPY);
    memcpy(raw, &saved, sizeof saved);
    rewrite(name, raw, native, &receipts);
    read_snapshot(name, check, &checked_length, &checked_native, &checked_receipts);
    if (native != checked_native || length != checked_length ||
        memcmp(raw + sizeof saved, check + sizeof saved, length - sizeof saved))
        fail("elite combat setup changed native inventory or receipt bytes");
    elite_fixture_player_state(name);
}

#ifndef REGIONAL_ELITE_FIXTURE_MAIN
#define REGIONAL_ELITE_FIXTURE_MAIN main
#endif
int REGIONAL_ELITE_FIXTURE_MAIN(int argc, char **argv)
{
    int kind, number;
    unsigned i;
    if (argc < 2 || strncmp(argv[1], "elite-", 6)) return bounty_fixture_main(argc, argv);
    require_root();
    elite_fixture_templates();
    if (argc == 3 && !strcmp(argv[1], "elite-room") && (kind = elite_fixture_kind(argv[2])) >= 0) {
        elite_fixture_room_state((unsigned)kind); return 0;
    }
    if (argc == 3 && !strcmp(argv[1], "elite-player-state") && elite_fixture_player_name(argv[2])) {
        elite_fixture_player_state(argv[2]); return 0;
    }
    /* Mutations require the root-owned, short-lived marker created only after
     * the harness has disconnected every client and stopped the game. */
    marker("/.home-ownership-mutation-window", MUTATION_SIGNATURE);
    if (argc == 2 && !strcmp(argv[1], "elite-setup")) {
        elite_fixture_coins();
        elite_fixture_setup_room(-1);
        for (i = 0; i < 4; ++i) elite_fixture_setup_room((int)i);
        printf("{\"operation\":\"elite-setup\",\"rooms\":[2,256,3042,2058,200],"
               "\"template_records_unchanged\":true,\"coin_template\":{\"path\":\"objmon/o00\","
               "\"record\":0,\"records\":%u,\"bytes\":%u,\"synthetic\":true}}\n",
               (unsigned)OFILESIZE, (unsigned)(OFILESIZE * sizeof(object)));
    } else if (argc == 3 && !strcmp(argv[1], "elite-reset") && !strcmp(argv[2], "all")) {
        for (i = 0; i < 4; ++i) elite_fixture_reset_room(i);
        puts("{\"operation\":\"elite-reset\",\"kind\":\"all\",\"floor_objects_preserved\":true}");
    } else if (argc == 3 && !strcmp(argv[1], "elite-reset") && (kind = elite_fixture_kind(argv[2])) >= 0) {
        elite_fixture_reset_room((unsigned)kind);
        printf("{\"operation\":\"elite-reset\",\"kind\":\"%s\",\"floor_objects_preserved\":true}\n", argv[2]);
    } else if (argc == 5 && !strcmp(argv[1], "elite-player") && bounty_fixture_name(argv[2])) {
        elite_fixture_player(argv[2], argv[3], argv[4], 0);
    } else if (argc == 3 && !strcmp(argv[1], "elite-witness") && elite_fixture_location(argv[2], &number)) {
        elite_fixture_player(OWNER, "observe", argv[2], 1);
    } else fail("unknown elite fixture operation");
    return 0;
}
