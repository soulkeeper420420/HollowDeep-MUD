/* Read-only item identification and bounded staff gameplay history. */
#include "mstruct.h"
#include "hollowdeep_game.h"
#include "hollowdeep_staff.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <time.h>
#include <unistd.h>

extern void print(int fd, const char *format, ...);

#define LOG_FILE "game-log.db"
#define LOG_LIMIT 256
#define LOG_LINE 48
#define LOG_DEFAULT 12
#define LOG_PAGE 30
#define NAME_SIZE 20

static const char *const event_names[] = {"joined", "left", "died"};

struct log_event {
    unsigned long timestamp;
    unsigned int kind;
    char name[NAME_SIZE];
};

static int visible_match(creature *player, object *item, const char *keyword)
{
    return EQUAL(item, keyword) && (!F_ISSET(item, OINVIS) || F_ISSET(player, PDINVI));
}

static object *owned_item(creature *player, const char *keyword, long selection)
{
    otag *entry;
    int slot;
    for (entry = player->first_obj; entry; entry = entry->next_tag)
        if (visible_match(player, entry->obj, keyword) && --selection == 0) return entry->obj;
    for (slot = 0; slot < MAXWEAR; slot++)
        if (visible_match(player, player->ready[slot], keyword) && --selection == 0) return player->ready[slot];
    return NULL;
}

static const char *wear_slot(unsigned int slot)
{
    static const char *const slots[] = {
        NULL, "body", "arms", "legs", "neck", "neck", "hands", "head", "feet",
        "finger", "finger", "finger", "finger", "finger", "finger", "finger", "finger",
        "held", "shield", "face", "wield"
    };
    return slot < sizeof(slots) / sizeof(slots[0]) ? slots[slot] : NULL;
}

static void identify_flags(creature *player, const object *item, const char *slot, int color)
{
    static const struct { int bit; const char *label; } flags[] = {
        {OENCHA, "Enchanted"}, {ONOFIX, "No repair"}, {OCURSE, "Cursed"},
        {ONSHAT, "No shatter"}, {OALCRT, "Always critical"}, {OLUCKY, "Lucky"},
        {OINVIS, "Invisible"}, {OWTLES, "Weightless container"}, {OCLIMB, "Climbing gear"},
        {OLIGHT, "Light source"}, {ONOMAG, "No mages"}, {OGOODO, "Good only"},
        {OEVILO, "Evil only"}, {OPLDGK, "Pledge required"},
        {ONOFEM, "Male only"}, {ONOMAL, "Female only"}
    };
    static const char *const sizes[] = {"No size restriction", "Small", "Medium", "Large"};
    static const char *const classes[] = {"Ass", "Bar", "Cle", "Fig", "Mag", "Pal", "Ran", "Thi", "Brd", "Mon"};
    const char *highlight = color ? "\033[33m" : "", *reset = color ? "\033[0m" : "";
    const char *separator = "";
    unsigned int i;
    int any_class = 0;

    print(player->fd, "Flags: %s", highlight);
    for (i = 0; i < sizeof(flags) / sizeof(flags[0]); i++) {
        if (!F_ISSET(item, flags[i].bit)) continue;
        print(player->fd, "%s%s", separator, flags[i].label);
        separator = ", ";
    }
    if (slot) {
        print(player->fd, "%s%s", separator, sizes[(F_ISSET(item, OSIZE1) != 0) +
                                                  2 * (F_ISSET(item, OSIZE2) != 0)]);
        print(player->fd, ", Classes:");
        for (i = 0; i < sizeof(classes) / sizeof(classes[0]); i++) {
            if (!F_ISSET(item, OCLSEL + ASSASSIN + i)) continue;
            print(player->fd, " %s", classes[i]);
            any_class = 1;
        }
        if (!any_class) print(player->fd, " none listed");
    } else if (!*separator) print(player->fd, "None");
    print(player->fd, "%s\n", reset);
}

#include <stdlib.h>
#include "hd_item_flags.h"
#include "hd_item_commands.inc"

int hd_identify(creature *player, cmd *command)
{
    static const char *const types[] = {
        "sharp weapon", "thrusting weapon", "blunt weapon", "pole weapon", "missile weapon",
        "armor", "potion", "scroll", "wand", "container", "money", "key", "light source", "miscellaneous"
    };
    object *item;
    unsigned int type;
    int color = F_ISSET(player, PANSIC) != 0;
    const char *slot, *type_name;
    const char *name_color = color ? "\033[36m" : "", *tag_color = color ? "\033[32m" : "";
    const char *reset = color ? "\033[0m" : "";
    char name[sizeof(item->name) + 1];
    if (!strcasecmp(command->str[0], "salvage") || !strcasecmp(command->str[0], "*itemflag"))
        return hi_command(player,command);
    if (command->num != 2 || !command->str[1][0] || command->val[1] < 1) {
        print(player->fd, "Use identify <item keyword> [number] (or id <keyword> [number]).\n");
        return 0;
    }
    if (F_ISSET(player, PBLIND)) {
        print(player->fd, "You're blind!\n");
        return 0;
    }
    item = owned_item(player, command->str[1], command->val[1]);
    if (!item) {
        print(player->fd, "You aren't carrying or wearing a visible item by that name.\n");
        return 0;
    }
    type = (unsigned char)item->type;
    slot = wear_slot((unsigned char)item->wearflag);
    type_name = type < sizeof(types) / sizeof(types[0]) ? types[type] : "unknown";
    memcpy(name, item->name, sizeof(item->name));
    name[sizeof(item->name)] = 0;
    print(player->fd, "You identify:\n%s%s%s  [%s%s%s]", name_color, name, reset, tag_color, type_name, reset);
    if (slot) print(player->fd, " [%s%s%s]", tag_color, slot, reset);
    if (item->adjustment) print(player->fd, " [%+d]", item->adjustment);
    if (type <= MISSILE || type == ARMOR)
        print(player->fd, "  %d/%d", item->shotscur, item->shotsmax);
    if (type == ARMOR) print(player->fd, "  %d AC", item->armor);
    if (type <= MISSILE) print(player->fd, "  %dd%d%+d dmg", item->ndice, item->sdice, item->pdice);
    if (type == WAND || type == KEY || type == LIGHTSOURCE)
        print(player->fd, "  %d/%d uses", item->shotscur, item->shotsmax);
    print(player->fd, "  %ld gold  %d lb%s\n", item->value, item->weight, item->weight == 1 ? "" : "s");
    identify_flags(player, item, slot, color);
    hi_describe(player,item);
    return 0;
}

static int valid_name(const char *name)
{
    size_t size = strnlen(name, NAME_SIZE), i;
    if (size < 3 || size >= NAME_SIZE || name[0] < 'A' || name[0] > 'Z') return 0;
    for (i = 1; i < size; i++) if (name[i] < 'a' || name[i] > 'z') return 0;
    return 1;
}

/* Returns -1 on unsafe or invalid data. Missing files are empty histories. */
static int read_log(struct log_event *entries)
{
    char line[LOG_LINE], extra;
    int fd = hd_staff_open_data(LOG_FILE), count = 0;
    FILE *file;
    if (fd < 0) return fd == -1 ? 0 : -1;
    file = fdopen(fd, "r");
    if (!file) { close(fd); return -1; }
    while (fgets(line, sizeof(line), file)) {
        struct log_event *entry = &entries[count];
        if (count == LOG_LIMIT || !strchr(line, '\n') ||
            sscanf(line, "%lu %u %19s %c", &entry->timestamp, &entry->kind, entry->name, &extra) != 3 ||
            !entry->timestamp || entry->timestamp > 2147483647UL ||
            entry->kind > HD_GAME_DEATH || !valid_name(entry->name)) {
            count = -1;
            break;
        }
        count++;
    }
    if (ferror(file)) count = -1;
    if (fclose(file)) count = -1;
    return count;
}

void hd_game_log_event(creature *player, enum hd_game_event event)
{
    struct log_event entries[LOG_LIMIT];
    char data[LOG_LIMIT * LOG_LINE];
    unsigned long used = 0;
    int count, i, length;
    time_t now = time(NULL);
    if (!player || player->type != PLAYER || player->fd < 0 || !valid_name(player->name) ||
        event < HD_GAME_JOIN || event > HD_GAME_DEATH || now <= 0 || (unsigned long)now > 2147483647UL) return;
    count = read_log(entries);
    if (count < 0) return;
    for (i = count == LOG_LIMIT ? 1 : 0; i < count; i++) {
        length = snprintf(data + used, sizeof(data) - used, "%lu %u %s\n",
                          entries[i].timestamp, entries[i].kind, entries[i].name);
        if (length < 0 || (unsigned long)length >= sizeof(data) - used) return;
        used += (unsigned long)length;
    }
    length = snprintf(data + used, sizeof(data) - used, "%lu %u %s\n", (unsigned long)now,
                      (unsigned int)event, player->name);
    if (length >= 0 && (unsigned long)length < sizeof(data) - used)
        hd_staff_write_data(LOG_FILE, data, used + (unsigned long)length);
}

static int page_size(const char *text)
{
    const char *cursor;
    int count;
    if (!*text || strlen(text) > 2) return 0;
    for (cursor = text; *cursor; cursor++) if (*cursor < '0' || *cursor > '9') return 0;
    count = atoi(text);
    return count > 0 && count <= LOG_PAGE ? count : 0;
}

int hd_game_log(creature *player, cmd *command)
{
    struct log_event entries[LOG_LIMIT];
    char verb[25], filter[25], count_text[25], extra, stamp[32];
    int words, count, i, printed = 0, limit = LOG_DEFAULT, mode = 0;
    if (!hd_staff_can_read_game_log(player)) {
        print(player->fd, "Staff permission required for game log review.\n");
        return 0;
    }
    if (strnlen(command->fullstr, sizeof(command->fullstr)) == sizeof(command->fullstr)) goto usage;
    words = sscanf(command->fullstr, "%24s %24s %24s %c", verb, filter, count_text, &extra);
    if (words < 1 || words > 3) goto usage;
    if (words > 1) {
        if (!strcasecmp(filter, "sessions")) mode = 1;
        else if (!strcasecmp(filter, "deaths")) mode = 2;
        else if (words == 2 && (limit = page_size(filter))) mode = 0;
        else goto usage;
    }
    if (words == 3 && !(limit = page_size(count_text))) goto usage;
    count = read_log(entries);
    if (count < 0) {
        print(player->fd, "Game log is unavailable. Ask the host to check the log storage.\n");
        return 0;
    }
    print(player->fd, "GAME LOG (UTC, newest first)\n");
    for (i = count - 1; i >= 0 && printed < limit; i--) {
        time_t when = (time_t)entries[i].timestamp;
        struct tm utc;
        int death = entries[i].kind == HD_GAME_DEATH;
        if ((mode == 1 && death) || (mode == 2 && !death)) continue;
        if (!gmtime_r(&when, &utc) || !strftime(stamp, sizeof(stamp), "%Y-%m-%d %H:%M:%S", &utc)) continue;
        print(player->fd, "%s  %s %s\n", stamp, entries[i].name, event_names[entries[i].kind]);
        printed++;
    }
    if (!printed) print(player->fd, "No matching game events have been recorded.\n");
    return 0;
usage:
    print(player->fd, "Use log [sessions|deaths] [1-30].\n");
    return 0;
}
