/* Exercise the real learning module with native types and a controlled store. */
#ifdef HD74_PRIVATE_NATIVE
#include "hd_player_store.h"
#else
#include "mstruct.h"
#endif
#include "hollowdeep_learning.h"
#include <assert.h>
#include <limits.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define MAX_FIXTURE_ITEMS 16
enum outcome { CONFIRMED, REJECTED, UNCERTAIN_BEFORE, UNCERTAIN_AFTER };
struct snapshot {
    char spells[16];
    char flags[8];
    unsigned count;
    char names[MAX_FIXTURE_ITEMS][80];
    int powers[MAX_FIXTURE_ITEMS];
};
static char output[16000], store_path[1024];
static int checks, saves, freed, announcements;
static enum outcome result;
static object *expected_detached;
static int expected_spell;

static int fixture_spell(void) { return 0; }
/* Reordered registry: the saved ID must not be treated as its array offset. */
struct {
    char *splstr;
    int splno;
    int (*splfn)();
} spllist[] = {
    {"light", SLIGHT, fixture_spell},
    {"fireball", SFIREB, fixture_spell},
    {"vigor", SVIGOR, fixture_spell},
    {"fortune", SFORTU, fixture_spell},
    {"unimplemented", 42, NULL},
    {"invalid-high", 128, fixture_spell},
    {"invalid-negative", -2, fixture_spell},
    {"@", -1, NULL},
    {"after-sentinel", SRESTO, fixture_spell}
};

void print(int fd, const char *format, ...)
{
    va_list args;
    size_t used = strlen(output);
    (void)fd;
    va_start(args, format);
    vsnprintf(output + used, sizeof(output) - used, format, args);
    va_end(args);
}

void broadcast_rom(int fd, int room_number, const char *format, ...)
{
    (void)fd; (void)room_number; (void)format;
    assert(result == CONFIRMED && saves == 1 && freed == 1);
    announcements++;
}

static void destroy(object *item)
{
    otag *tag = item->first_obj;
    while (tag) {
        otag *next = tag->next_tag;
        destroy(tag->obj);
        free(tag);
        tag = next;
    }
    free(item);
}

void free_obj(object *item)
{
    assert(saves == 1 && result != REJECTED);
    assert(item == expected_detached && item->parent_crt == NULL);
    freed++;
    destroy(item);
}

static struct snapshot capture(const creature *player)
{
    struct snapshot state;
    const otag *tag;
    memset(&state, 0, sizeof(state));
    memcpy(state.spells, player->spells, sizeof(state.spells));
    memcpy(state.flags, player->flags, sizeof(state.flags));
    for (tag = player->first_obj; tag; tag = tag->next_tag) {
        assert(state.count < MAX_FIXTURE_ITEMS);
        memcpy(state.names[state.count], tag->obj->name, sizeof(tag->obj->name));
        state.powers[state.count] = tag->obj->magicpower;
        state.count++;
    }
    return state;
}

static void publish(const creature *player)
{
    struct snapshot state = capture(player);
    FILE *file = fopen(store_path, "wb");
    assert(file);
    assert(fwrite(&state, sizeof(state), 1, file) == 1);
    assert(fflush(file) == 0);
    assert(fsync(fileno(file)) == 0);
    assert(fclose(file) == 0);
}

static struct snapshot persisted(void)
{
    struct snapshot state;
    FILE *file = fopen(store_path, "rb");
    assert(file);
    assert(fread(&state, sizeof(state), 1, file) == 1);
    assert(fgetc(file) == EOF);
    assert(fclose(file) == 0);
    return state;
}

static int store_candidate(const char *name, creature *player)
{
    const otag *tag;
    assert(!strcmp(name, "Learner"));
    assert(saves == 0 && freed == 0 && announcements == 0);
    assert(S_ISSET(player, expected_spell));
    assert(!F_ISSET(player, PHIDDN));
    assert(expected_detached->parent_crt == NULL);
    assert(!strstr(output, "You learn the"));
    for (tag = player->first_obj; tag; tag = tag->next_tag)
        assert(tag->obj != expected_detached);
    saves++;
    if (result == CONFIRMED || result == UNCERTAIN_AFTER) publish(player);
    return result == CONFIRMED ? 0 : result == REJECTED ? -1 : -2;
}

#ifdef HD74_PRIVATE_NATIVE
int hd_store_save_live_player(const char *name, creature *player)
{
    return store_candidate(name, player);
}
#else
int save_ply(char *name, creature *player)
{
    return store_candidate(name, player);
}
#endif

static void reset(creature *player)
{
    memset(player, 0, sizeof(*player));
    strcpy(player->name, "Learner");
    player->type = PLAYER;
    player->class = FIGHTER;
    player->level = 1;
    player->fd = 3;
    player->gold = 725;
    player->experience = 1234;
    player->hpcur = player->hpmax = 22;
    player->mpcur = player->mpmax = 2;
    player->rom_num = 100;
    F_SET(player, PHIDDN);
    S_SET(player, SFORTU);
    S_SET(player, 127);
    output[0] = 0;
    saves = freed = announcements = 0;
    result = CONFIRMED;
    expected_detached = NULL;
    expected_spell = -1;
}

static object *add_item(creature *player, const char *name, int spell_id)
{
    object *item = calloc(1, sizeof(*item));
    otag *tag = calloc(1, sizeof(*tag));
    otag **end = &player->first_obj;
    assert(item && tag);
    snprintf(item->name, sizeof(item->name), "%s", name);
    strcpy(item->key[0], "scroll");
    item->type = SCROLL;
    item->magicpower = (char)(spell_id + 1);
    item->parent_crt = player;
    tag->obj = item;
    while (*end) end = &(*end)->next_tag;
    *end = tag;
    return item;
}

static void cleanup(creature *player)
{
    otag *tag = player->first_obj;
    int i;
    while (tag) {
        otag *next = tag->next_tag;
        destroy(tag->obj);
        free(tag);
        tag = next;
    }
    player->first_obj = NULL;
    for (i = 0; i < MAXWEAR; i++) {
        if (player->ready[i]) destroy(player->ready[i]);
        player->ready[i] = NULL;
    }
}

static cmd study_command(const char *word, long number)
{
    cmd command;
    memset(&command, 0, sizeof(command));
    strcpy(command.str[0], "study");
    snprintf(command.str[1], sizeof(command.str[1]), "%s", word);
    command.num = 2;
    command.val[0] = 1;
    command.val[1] = number;
    return command;
}

static void contains(const char *text)
{
    if (!strstr(output, text)) {
        fprintf(stderr, "Expected [%s] in:\n%s\n", text, output);
        exit(1);
    }
    checks++;
}

static void unchanged(creature *player, cmd *command, const char *message)
{
    creature before = *player;
    object objects[MAX_FIXTURE_ITEMS];
    otag tags[MAX_FIXTURE_ITEMS];
    otag *links[MAX_FIXTURE_ITEMS], *tag;
    int count = 0, i;
    for (tag = player->first_obj; tag; tag = tag->next_tag) {
        assert(count < MAX_FIXTURE_ITEMS);
        objects[count] = *tag->obj;
        tags[count] = *tag;
        links[count++] = tag;
    }
    output[0] = 0;
    assert(hd_study(player, command) == 0);
    assert(!memcmp(&before, player, sizeof(before)));
    for (i = 0; i < count; i++) {
        assert(!memcmp(&tags[i], links[i], sizeof(tags[i])));
        assert(!memcmp(&objects[i], links[i]->obj, sizeof(objects[i])));
    }
    assert(saves == 0 && freed == 0 && announcements == 0);
    contains(message);
    checks += 4 + count * 2;
}

static void refusal_cases(void)
{
    creature player;
    object *item;
    cmd command = study_command("scroll", 1);
    int invalid[] = {0, -1, -128, 127};
    size_t i;

    reset(&player);
    unchanged(&player, &command, "do not have");
    item = add_item(&player, "grey scroll", SVIGOR);
    command.num = 1;
    unchanged(&player, &command, "Usage:");
    command.num = 3;
    unchanged(&player, &command, "Usage:");
    command.num = 2;
    command.val[1] = 0;
    unchanged(&player, &command, "starting at 1");
    command.val[1] = -1;
    unchanged(&player, &command, "starting at 1");
#if LONG_MAX > INT_MAX
    command.val[1] = LONG_MAX;
    unchanged(&player, &command, "starting at 1");
#endif
    command.val[1] = 2;
    unchanged(&player, &command, "do not have");
    command.val[1] = 1;
    item->type = CONTAINER;
    unchanged(&player, &command, "not a scroll");
    item->type = SCROLL;
    for (i = 0; i < sizeof(invalid) / sizeof(invalid[0]); i++) {
        item->magicpower = (char)invalid[i];
        unchanged(&player, &command, "valid learnable spell");
    }
    item->magicpower = SRESTO + 1;
    unchanged(&player, &command, "valid learnable spell");
    item->magicpower = 43;
    unchanged(&player, &command, "valid learnable spell");
    item->magicpower = SFORTU + 1;
    unchanged(&player, &command, "already know fortune");
    item->magicpower = SVIGOR + 1;
    F_SET(&player, PBLIND);
    unchanged(&player, &command, "while blind");
    F_CLR(&player, PBLIND);
    F_SET(item, OGOODO); player.alignment = -101;
    unchanged(&player, &command, "alignment prevents");
    assert(item->parent_crt == &player && item->parent_rom == NULL);
    F_CLR(item, OGOODO); F_SET(item, OEVILO); player.alignment = 101;
    unchanged(&player, &command, "alignment prevents");
    F_CLR(item, OEVILO); player.alignment = 0;
    F_SET(item, OPLDGK); F_SET(item, OKNGDM);
    unchanged(&player, &command, "kingdom allegiance");
    F_CLR(item, OPLDGK); F_CLR(item, OKNGDM);
    F_SET(item, OCLSEL); F_SET(item, OCLSEL + MAGE);
    unchanged(&player, &command, "class prevents");
    player.class = -1;
    unchanged(&player, &command, "class prevents");
    player.class = FIGHTER;
    F_CLR(item, OCLSEL);
    item->parent_crt = NULL;
    unchanged(&player, &command, "inventory location");
    item->parent_crt = &player;
    player.ready[0] = item;
    unchanged(&player, &command, "remove it from your equipment");
    player.ready[0] = NULL;
    F_SET(item, OINVIS);
    unchanged(&player, &command, "do not have");
    cleanup(&player);

    reset(&player);
    item = calloc(1, sizeof(*item)); assert(item);
    strcpy(item->name, "grey scroll"); strcpy(item->key[0], "scroll");
    item->type = SCROLL; item->magicpower = SVIGOR + 1;
    player.ready[0] = item;
    unchanged(&player, &command, "Remove that scroll from your equipment");
    assert(player.ready[0] == item);
    item->type = CONTAINER;
    unchanged(&player, &command, "not a scroll");
    cleanup(&player);

    reset(&player);
    item = add_item(&player, "grey scroll", SVIGOR);
    item->first_obj = calloc(1, sizeof(*item->first_obj));
    assert(item->first_obj);
    item->first_obj->obj = calloc(1, sizeof(object));
    assert(item->first_obj->obj);
    item->first_obj->obj->parent_obj = item;
    unchanged(&player, &command, "remove its contents");
    cleanup(&player);
}

static void exact_selection_and_commit(void)
{
    creature player, before;
    object *first, *second, *third;
    otag *first_tag, *last_tag;
    struct snapshot disk;
    cmd command = study_command("scroll", 2);
    char expected_bits[16];
    reset(&player);
    first = add_item(&player, "a scroll case", SVIGOR);
    first->type = CONTAINER;
    second = add_item(&player, "grey scroll", SLIGHT);
    third = add_item(&player, "red scroll", SFIREB);
    first_tag = player.first_obj;
    last_tag = first_tag->next_tag->next_tag;
    before = player;
    memcpy(expected_bits, player.spells, sizeof(expected_bits));
    expected_bits[SLIGHT / 8] |= 1 << (SLIGHT % 8);
    expected_detached = second;
    expected_spell = SLIGHT;
    publish(&player);
    assert(hd_study(&player, &command) == 0);
    assert(saves == 1 && freed == 1 && announcements == 1);
    assert(player.first_obj == first_tag && first_tag->next_tag == last_tag);
    assert(first_tag->obj == first && last_tag->obj == third && !last_tag->next_tag);
    assert(!memcmp(player.spells, expected_bits, sizeof(expected_bits)));
    assert(!F_ISSET(&player, PHIDDN));
    assert(player.gold == before.gold && player.experience == before.experience);
    assert(player.level == before.level && player.class == before.class);
    assert(player.hpcur == before.hpcur && player.mpcur == before.mpcur);
    disk = persisted();
    assert(disk.count == 2 && disk.powers[0] == SVIGOR + 1 && disk.powers[1] == SFIREB + 1);
    assert(!memcmp(disk.spells, expected_bits, sizeof(expected_bits)));
    contains("You learn the light spell.");
    contains("Your learning has been saved.");
    checks += 12;
    cleanup(&player);
}

static void commit_positions(void)
{
    int position;
    for (position = 1; position <= 3; position++) {
        creature player;
        object *items[3];
        struct snapshot disk;
        cmd command = study_command("scroll", position);
        reset(&player);
        items[0] = add_item(&player, "first scroll", SVIGOR);
        items[1] = add_item(&player, "middle scroll", SLIGHT);
        items[2] = add_item(&player, "last scroll", SFIREB);
        expected_detached = items[position - 1];
        expected_spell = expected_detached->magicpower - 1;
        assert(hd_study(&player, &command) == 0);
        disk = persisted();
        assert(disk.count == 2 && S_ISSET(&player, expected_spell));
        assert(saves == 1 && freed == 1 && announcements == 1);
        checks += 4;
        cleanup(&player);
    }
}

static void rollback_positions(void)
{
    int position;
    for (position = 1; position <= 3; position++) {
        creature player, before;
        object *items[3], originals[3];
        otag *tags[3], original_tags[3];
        struct snapshot original_disk, disk;
        cmd command = study_command("scroll", position);
        int i;
        reset(&player);
        items[0] = add_item(&player, "first scroll", SVIGOR);
        items[1] = add_item(&player, "middle scroll", SLIGHT);
        items[2] = add_item(&player, "last scroll", SFIREB);
        tags[0] = player.first_obj; tags[1] = tags[0]->next_tag; tags[2] = tags[1]->next_tag;
        before = player;
        for (i = 0; i < 3; i++) { originals[i] = *items[i]; original_tags[i] = *tags[i]; }
        publish(&player); original_disk = persisted();
        expected_detached = items[position - 1];
        expected_spell = expected_detached->magicpower - 1;
        result = REJECTED;
        assert(hd_study(&player, &command) == 0);
        assert(!memcmp(&before, &player, sizeof(before)));
        for (i = 0; i < 3; i++) {
            assert(!memcmp(&originals[i], items[i], sizeof(originals[i])));
            assert(!memcmp(&original_tags[i], tags[i], sizeof(original_tags[i])));
        }
        disk = persisted();
        assert(!memcmp(&original_disk, &disk, sizeof(disk)));
        assert(saves == 1 && freed == 0 && announcements == 0);
        contains("Learning could not be saved");
        checks += 10;
        cleanup(&player);
    }
}

static void visibility_and_allowed_restrictions(void)
{
    creature player;
    object *hidden, *visible_item;
    cmd command = study_command("scroll", 1);
    reset(&player);
    hidden = add_item(&player, "hidden scroll", SVIGOR); F_SET(hidden, OINVIS);
    visible_item = add_item(&player, "visible scroll", SLIGHT);
    F_SET(visible_item, OCLSEL); F_SET(visible_item, OCLSEL + FIGHTER);
    F_SET(visible_item, OPLDGK); F_SET(visible_item, OKNGDM); F_SET(&player, PKNGDM);
    expected_detached = visible_item; expected_spell = SLIGHT;
    assert(hd_study(&player, &command) == 0);
    assert(player.first_obj && player.first_obj->obj == hidden && !player.first_obj->next_tag);
    checks += 2;
    cleanup(&player);

    reset(&player);
    hidden = add_item(&player, "hidden scroll", SVIGOR);
    F_SET(hidden, OINVIS); F_SET(&player, PDINVI);
    expected_detached = hidden; expected_spell = SVIGOR;
    strcpy(command.str[0], "learn");
    assert(hd_study(&player, &command) == 0);
    assert(!player.first_obj && S_ISSET(&player, SVIGOR));
    checks += 2;
    cleanup(&player);
}

static void readonly_scrolls(void)
{
    creature player, before;
    object *items[5], originals[5];
    otag *tags[5], original_tags[5], *tag;
    cmd command = study_command("scrolls", 1);
    int i = 0;
    reset(&player);
    items[0] = add_item(&player, "available scroll", SLIGHT);
    items[1] = add_item(&player, "known scroll", SFORTU);
    items[2] = add_item(&player, "restricted scroll", SVIGOR);
    F_SET(items[2], OGOODO); player.alignment = -101;
    items[3] = add_item(&player, "invalid scroll", 126);
    items[4] = add_item(&player, "invisible scroll", SFIREB); F_SET(items[4], OINVIS);
    before = player;
    for (tag = player.first_obj; tag; tag = tag->next_tag) {
        tags[i] = tag; original_tags[i] = *tag; originals[i] = *tag->obj; i++;
    }
    assert(hd_scrolls(&player, &command) == 0);
    assert(!memcmp(&before, &player, sizeof(before)));
    for (i = 0; i < 5; i++) {
        assert(!memcmp(&originals[i], items[i], sizeof(originals[i])));
        assert(!memcmp(&original_tags[i], tags[i], sizeof(original_tags[i])));
    }
    assert(saves == 0 && freed == 0 && announcements == 0);
    contains("YOUR CARRIED SCROLLS");
    contains("available scroll -> light [available to learn]");
    contains("known scroll -> fortune [already learned; scroll preserved]");
    contains("restricted scroll -> vigor [restricted: your alignment");
    contains("invalid scroll -> [invalid spell");
    assert(!strstr(output, "invisible scroll"));
    checks += 14;
    cleanup(&player);
    reset(&player);
    hd_scrolls(&player, &command); contains("no visible carried scrolls");
}

static void damaged_inventory(void)
{
    creature player, before;
    object *item;
    otag *alias;
    cmd command = study_command("scroll", 1);
    reset(&player);
    item = add_item(&player, "grey scroll", SVIGOR);
    player.first_obj->next_tag = player.first_obj;
    before = player;
    assert(hd_study(&player, &command) == 0);
    contains("inventory could not be verified");
    assert(hd_scrolls(&player, &command) == 0);
    assert(!memcmp(&before, &player, sizeof(before)) && saves == 0 && freed == 0);
    player.first_obj->next_tag = NULL;
    alias = calloc(1, sizeof(*alias)); assert(alias);
    alias->obj = item; player.first_obj->next_tag = alias;
    unchanged(&player, &command, "inventory could not be verified");
    player.first_obj->next_tag = NULL; free(alias);
    cleanup(&player);
    checks += 4;
}

#ifdef HD74_PRIVATE_NATIVE
static void uncertainty(void)
{
    enum outcome mode;
    for (mode = UNCERTAIN_BEFORE; mode <= UNCERTAIN_AFTER; mode++) {
        creature player;
        struct snapshot old, disk;
        cmd command = study_command("scroll", 1);
        reset(&player);
        expected_detached = add_item(&player, "grey scroll", SVIGOR);
        expected_spell = SVIGOR;
        publish(&player); old = persisted();
        result = mode;
        assert(hd_study(&player, &command) == DISCONNECT);
        assert(!player.first_obj && S_ISSET(&player, SVIGOR));
        assert(saves == 1 && freed == 1 && announcements == 0);
        contains("Learning could not be confirmed");
        assert(!strstr(output, "You learn the") && !strstr(output, "has been saved"));
        disk = persisted();
        if (mode == UNCERTAIN_BEFORE) assert(!memcmp(&disk, &old, sizeof(disk)));
        else assert(disk.count == 0 && (disk.spells[SVIGOR / 8] & (1 << (SVIGOR % 8))));
        checks += 6;
        cleanup(&player);
    }
}
#endif

int main(int argc, char **argv)
{
    assert(argc == 2);
    assert(snprintf(store_path, sizeof(store_path), "%s/player.snapshot", argv[1]) < (int)sizeof(store_path));
    refusal_cases();
    exact_selection_and_commit();
    commit_positions();
    rollback_positions();
    visibility_and_allowed_restrictions();
    readonly_scrolls();
    damaged_inventory();
#ifdef HD74_PRIVATE_NATIVE
    uncertainty();
    printf("PASS: %d transactional native scroll-learning checks\n", checks);
#else
    printf("PASS: %d portable scroll-learning checks\n", checks);
#endif
    return 0;
}
