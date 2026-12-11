/* Exercise the actual transformed legacy exit editors and range allocator.
 * This fixture has no real world/player files and no privileged live session. */
#include "mstruct.h"
#include "hollowdeep_home.h"
#include "hollowdeep_staff.h"
#include "hollowdeep_ranges.h"
#include <ctype.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

int dm_set_ext(creature *, cmd *);
int dm_set_xflg(creature *, cmd *);
int dm_set_rom(creature *, cmd *);
void link_rom(room **, short, char *);
int del_exit(room **, char *);

static room approach, registry, home, street, other;
static creature builder;
static exit_ residence;
static xtag residence_tag;
static char output[8192], ranges[8192];
static unsigned checks, writes, authorizations, saves;
#define CHECK(test) do { if (!(test)) { \
    fprintf(stderr, "FAIL %s:%d: %s\n%s\n", __FILE__, __LINE__, #test, output); \
    exit(1); } ++checks; } while (0)

void print(int fd, const char *format, ...)
{
    va_list args;
    size_t used = strlen(output);
    (void)fd;
    va_start(args, format);
    (void)vsnprintf(output + used, sizeof output - used, format, args);
    va_end(args);
}
void zero(void *pointer, int size) { memset(pointer, 0, (size_t)size); }
char low(char c) { return (char)tolower((unsigned char)c); }
int load_rom(int number, room **out)
{
    room *locations[] = {&approach, &registry, &home, &street, &other};
    unsigned i;
    for (i = 0; i < sizeof locations / sizeof locations[0]; ++i)
        if (locations[i]->rom_num == number) { *out = locations[i]; return 0; }
    return -1;
}
int resave_rom(int number)
{
    room *location;
    CHECK(load_rom(number, &location) == 0);
    ++saves;
    return 0;
}
int hd_staff_role(creature *player) { CHECK(player == &builder); return HD_ROLE_OWNER; }
int hd_staff_rank(int role) { return role; }
int hd_staff_authorize_action(creature *player, int required, const char *action,
                              const char *target, const char *value)
{
    CHECK(player == &builder && required == HD_ROLE_OWNER && action && target && value);
    ++authorizations;
    return 1;
}
int hd_staff_saved_name(const char *input, char *canonical)
{
    if (strcmp(input, "Builder")) return 0;
    strcpy(canonical, "Builder");
    return 1;
}
int hd_staff_open_data(const char *name)
{
    int fds[2];
    CHECK(!strcmp(name, "builders.db"));
    if (!ranges[0]) return -1;
    CHECK(pipe(fds) == 0);
    CHECK(write(fds[1], ranges, strlen(ranges)) == (ssize_t)strlen(ranges));
    CHECK(close(fds[1]) == 0);
    return fds[0];
}
int hd_staff_write_data(const char *name, const char *data, unsigned long size)
{
    CHECK(!strcmp(name, "builders.db") && size < sizeof ranges);
    memcpy(ranges, data, size); ranges[size] = 0;
    ++writes;
    return 1;
}

static void exit_command(int source, const char *name, int destination, const char *reverse)
{
    cmd command;
    memset(&command, 0, sizeof command);
    command.num = reverse ? 4 : 3;
    strcpy(command.str[1], "x"); strcpy(command.str[2], name);
    if (reverse) strcpy(command.str[3], reverse);
    command.val[1] = source; command.val[2] = destination;
    output[0] = 0;
    CHECK(dm_set_ext(&builder, &command) == 0);
}
static void preserved(void)
{
    CHECK(!street.first_ext && !other.first_ext && !registry.first_ext && !home.first_ext);
    CHECK(approach.first_ext == &residence_tag && residence_tag.ext == &residence);
    CHECK(!residence_tag.next_tag && !strcmp(residence.name, "residences") && residence.room == 8500);
    CHECK(!saves);
}

int main(void)
{
    const char *const blocked[] = {"Builder 8500 1", "Builder 8564 1", "Builder 8499 67", "Builder 8501 50"};
    unsigned i;
    cmd command;
    room *pointer;
    approach.rom_num = 2034; registry.rom_num = 8500; home.rom_num = 8501;
    street.rom_num = 2000; other.rom_num = 2001;
    strcpy(residence.name, "residences"); residence.room = 8500;
    residence_tag.ext = &residence; approach.first_ext = &residence_tag;
    builder.type = PLAYER; builder.class = DM; builder.fd = 1;
    strcpy(builder.name, "Builder"); builder.parent_rom = &street; builder.rom_num = 2000;
    CHECK(hd_build_access(&builder, 2000) == 1);
    CHECK(hd_build_access(&builder, 8500) == 0 && hd_build_access(&builder, 8564) == 0);
    CHECK(hd_build_access(&builder, 8499) == 1 && hd_build_access(&builder, 8565) == 1);
    for (i = 0; i < sizeof blocked / sizeof blocked[0]; ++i) {
        output[0] = 0;
        CHECK(hd_build_ranges(&builder, "assign", blocked[i]) == 1);
        CHECK(!writes && !authorizations && strstr(output, "reserved"));
    }
    CHECK(hd_build_ranges(&builder, "assign", "Builder 8499 1") == 1);
    CHECK(hd_build_ranges(&builder, "assign", "Builder 8565 1") == 1);
    CHECK(writes == 2 && authorizations == 2);
    strcpy(ranges, "HOLLOWDEEP_BUILDERS 1 1\nBuilder 8499 8501\n");
    CHECK(hd_build_access(&builder, 2000) == -1);
    ranges[0] = 0;

    exit_command(8501, "out", 2000, NULL); preserved();
    exit_command(8500, "out", 2000, NULL); preserved();
    exit_command(2000, "north", 8501, NULL); preserved();
    exit_command(2000, "north", 8500, NULL); preserved();
    exit_command(2034, "residences", 0, NULL); preserved();
    exit_command(2034, "residences", 2001, NULL); preserved();
    exit_command(2001, "south", 2034, "residences"); preserved();

    pointer = &home; link_rom(&pointer, 2000, "north"); CHECK(!home.first_ext);
    pointer = &street; link_rom(&pointer, 8500, "north"); CHECK(!street.first_ext);
    pointer = &approach; link_rom(&pointer, 2000, "residences");
    CHECK(residence.room == 8500 && del_exit(&pointer, "residences") == 0);
    pointer = NULL; link_rom(&pointer, 1, "north"); CHECK(del_exit(&pointer, "north") == 0);
    memset(&command, 0, sizeof command);
    command.num = 3; strcpy(command.str[2], "residences"); command.val[2] = 1;
    builder.parent_rom = &approach;
    CHECK(dm_set_xflg(&builder, &command) == 0 && !residence.flags[0]);
    strcpy(command.str[2], "traffic"); command.val[2] = 99;
    CHECK(dm_set_rom(&builder, &command) == 0 && !approach.traffic);
    builder.parent_rom = &registry;
    CHECK(dm_set_rom(&builder, &command) == 0 && !registry.traffic);
    builder.parent_rom = &home;
    CHECK(dm_set_rom(&builder, &command) == 0 && !home.traffic);
    preserved();

    builder.parent_rom = &street;
    exit_command(2000, "north", 2001, NULL);
    CHECK(street.first_ext && street.first_ext->ext->room == 2001 && saves == 1);
    exit_command(2000, "north", 0, NULL);
    CHECK(!street.first_ext && saves == 2);
    exit_command(2034, "north", 2001, NULL);
    CHECK(approach.first_ext == &residence_tag && residence_tag.next_tag && saves == 3);
    CHECK(residence.room == 8500 && !strcmp(residence.name, "residences"));
    exit_command(2034, "north", 0, NULL);
    CHECK(approach.first_ext == &residence_tag && !residence_tag.next_tag && saves == 4);
    printf("%u native home building checks passed.\n", checks);
    return 0;
}
