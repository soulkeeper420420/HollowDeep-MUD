/* Included by the staged hollowdeep_game.c after the native identify helpers.
 * Share only a visible carried/equipped object through an existing chat handler.
 * Never fabricate an object template ID or expose internal marker keys. */
#include <stdarg.h>
#include <errno.h>
#include <ctype.h>

extern int say(creature *, cmd *);
extern int broadsend(creature *, cmd *);
extern int gtalk(creature *, cmd *);

static int showid_append(char *dest, size_t capacity, const char *fmt, ...)
{
    size_t used = strlen(dest);
    int n;
    va_list args;
    if (used >= capacity) return 0;
    va_start(args, fmt);
    n = vsnprintf(dest + used, capacity - used, fmt, args);
    va_end(args);
    if (n < 0 || (size_t)n >= capacity - used) {
        dest[used] = 0;
        return 0;
    }
    return 1;
}

static int showid_channel(const char *name)
{
    if (!strcasecmp(name, "say")) return 4;
    if (!strcasecmp(name, "broadcast")) return 59;
    if (!strcasecmp(name, "gtalk") || !strcasecmp(name, "group")) return 57;
    return 0;
}

static int showid_name(char *name, const object *item)
{
    size_t i, n = strnlen(item->name, sizeof(item->name));
    if (!n || n == sizeof(item->name)) return 0;
    for (i = 0; i < n; ++i) {
        unsigned char c = (unsigned char)item->name[i];
        /* Do not pass terminal control bytes, line breaks, modem escapes or
         * ambiguous quoting into any existing public chat handler. */
        if (c < 32 || c > 126 || c == '"' || c == '\\') name[i] = '?';
        else name[i] = (char)c;
    }
    name[n] = 0;
    return strstr(name, "++") == NULL;
}

static int showid_card(char *message, size_t cap, const object *item)
{
    static const char *const types[] = {
        "sharp weapon", "thrusting weapon", "blunt weapon", "pole weapon", "missile weapon",
        "armor", "potion", "scroll", "wand", "container", "money", "key", "light source", "miscellaneous"
    };
    static const struct { unsigned int flag; const char *name; } flags[] = {
        {OENCHA,"Enchanted"}, {OCURSE,"Cursed"}, {ONOFIX,"No repair"},
        {ONSHAT,"No shatter"}, {OALCRT,"Always critical"}, {OLUCKY,"Lucky"},
        {OINVIS,"Invisible"}, {OWTLES,"Weightless"}, {OCLIMB,"Climbing"},
        {OLIGHT,"Light source"}, {ONOMAG,"No mages"}, {OGOODO,"Good only"},
        {OEVILO,"Evil only"}, {OPLDGK,"Pledge required"}, {ONOFEM,"Male only"},
        {ONOMAL,"Female only"}
    };
    unsigned int type = (unsigned char)item->type, i, marks;
    const char *slot = wear_slot((unsigned char)item->wearflag);
    char name[sizeof(item->name)+1];
    int omitted = 0;
    if (!showid_name(name, item) || type >= sizeof(types)/sizeof(types[0])) return 0;
    message[0] = 0;
    if (!showid_append(message, cap, "[ID] %s [%s]", name, types[type])) return 0;
    if (slot && !showid_append(message, cap, " [%s]", slot)) return 0;
    if (item->adjustment && !showid_append(message, cap, " [%+d]", item->adjustment)) return 0;
    if (type <= MISSILE || type == ARMOR) {
        if (!showid_append(message, cap, " %d/%d", item->shotscur, item->shotsmax)) return 0;
        if (type == ARMOR && !showid_append(message, cap, " %d AC", item->armor)) return 0;
        if (type <= MISSILE && !showid_append(message, cap, " %dd%d%+d dmg", item->ndice,item->sdice,item->pdice)) return 0;
    } else if (type == WAND || type == KEY || type == LIGHTSOURCE) {
        if (!showid_append(message, cap, " %d/%d uses", item->shotscur,item->shotsmax)) return 0;
    }
    if (!showid_append(message, cap, " | %ld gold | %d lb", item->value,item->weight)) return 0;
    /* Include public item restrictions/marks when they fit. Reserve space for
     * an honest omission notice, and never expose the bound owner's identity. */
    if (cap <= 16 || strlen(message) >= cap-16) return 0;
    for (i = 0; i < sizeof(flags)/sizeof(flags[0]); ++i)
        if (F_ISSET(item,flags[i].flag) &&
            !showid_append(message, cap-16, " | %s",flags[i].name)) omitted = 1;
    marks = hi_mask(item);
    if (marks == HI_INVALID) return 0;
    for (i = 0; i < 10; ++i)
        if ((marks & (1u<<i)) &&
            !showid_append(message, cap-16, " | %s",hi_names[i])) omitted = 1;
    if (slot) omitted = 1; /* size/class eligibility remains in full identify */
    if (omitted && !showid_append(message, cap, " | more: id")) return 0;
    return 1;
}

int hd_showid(creature *player, cmd *command)
{
    char verb[25], first[25], second[25], third[25], extra, *keyword, *selector = NULL, *end;
    char message[sizeof(command->fullstr)-12];
    const char *channel;
    long selection = 1;
    int n, number, length;
    object *item;
    cmd routed;
    if (!player || !command || player->type != PLAYER || !player->parent_rom ||
        F_ISSET(player, PALIAS)) return 0;
    if (strnlen(command->fullstr,sizeof(command->fullstr)) == sizeof(command->fullstr)) goto usage;
    n = sscanf(command->fullstr,"%24s %24s %24s %24s %c",verb,first,second,third,&extra);
    if (n != 3 && n != 4) goto usage;
    number = showid_channel(first);
    if (number) {
        keyword = second;
        if (n == 4) selector = third;
    } else {
        number = showid_channel(n == 4 ? third : second);
        if (!number) goto usage;
        keyword = first;
        if (n == 4) selector = second;
    }
    if (!*keyword || strlen(keyword) >= sizeof(((object *)0)->key[0])) goto usage;
    if (selector) {
        if (strspn(selector,"0123456789") != strlen(selector)) goto usage;
        errno = 0;
        selection = strtol(selector,&end,10);
        if (errno || *end || selection < 1 || selection > 10000) goto usage;
    }
    for (end = keyword; *end; ++end) *end = (char)tolower((unsigned char)*end);
    /* Match the moderation gate used by process_cmd for the actual channel.
     * The real channel retains silence, authorization, daily quota, recipient
     * visibility and group rules. No synthetic recipient loops. */
    if (hd_staff_blocks_command(player,number)) return 0;
    if (F_ISSET(player,PBLIND)) { print(player->fd,"You're blind!\n"); return 0; }
    item = owned_item(player,keyword,selection);
    if (!item) { print(player->fd,"You aren't carrying or wearing a visible item by that name.\n"); return 0; }
    if (!showid_card(message,sizeof(message),item)) {
        print(player->fd,"That item cannot be safely shared. Use identify privately.\n");
        return 0;
    }
    memset(&routed,0,sizeof(routed));
    channel = number == 4 ? "say" : number == 59 ? "broadcast" : "gtalk";
    length = snprintf(routed.fullstr,sizeof(routed.fullstr),"%s %s",channel,message);
    if (length < 0 || (size_t)length >= sizeof(routed.fullstr)) return 0;
    routed.num = 2;
    strcpy(routed.str[0],channel);
    routed.val[0] = routed.val[1] = 1;
    if (number == 4) return say(player,&routed);
    if (number == 59) return broadsend(player,&routed);
    return gtalk(player,&routed);
usage:
    print(player->fd,"Use showid <say|broadcast|gtalk> <item keyword> [number].\n");
    return 0;
}
