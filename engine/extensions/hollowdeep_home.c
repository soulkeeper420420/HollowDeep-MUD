/* Personal homes with explicit visitors and owner-only atomic storage. */
#ifdef HD74_PRIVATE_NATIVE
#include "hd_player_store.h"
#else
#include "mstruct.h"
#endif
#include "hollowdeep_home.h"
#ifdef HD_CLAN_HALLS
#include "hollowdeep_social.h"
#endif
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

extern void print(int, const char *, ...);

static int personal_room(int number)
{
    return number >= (int)HD_HOME_FIRST_ROOM &&
           number < (int)(HD_HOME_FIRST_ROOM + HD_HOME_PLOT_COUNT);
}

int hd_home_is_room(int number)
{
#ifdef HD_CLAN_HALLS
    if (hd_clan_hall_room(number)) return 1;
#endif
    return personal_room(number);
}

int hd_home_build_reserved(int number)
{
#ifdef HD_CLAN_HALLS
    if (number == HD_CLAN_HALL_APPROACH || number == HD_CLAN_HALL_REGISTRY) return 1;
#endif
    return number == (int)HD_HOME_REGISTRY_ROOM || hd_home_is_room(number);
}

int hd_home_exit_reserved(int source, const char *name, int destination)
{
    return hd_home_build_reserved(source) || hd_home_build_reserved(destination) ||
        (source == 2034 && name && !strncmp(name, "residences", sizeof "residences"));
}

#ifdef HD_HOME_NATIVE
extern int Tablesize;
extern struct { creature *ply; iobuf *io; extra *extr; } Ply[PMAX];
extern void output_buf(void);
extern void disconnect(int);
extern int load_rom(int, room **);
extern void del_ply_rom(creature *, room *);
extern void add_ply_rom(creature *, room *);
extern int hd79_breath_precommit(creature *, room *);
extern int is_enm_crt(char *, creature *);
extern creature *find_who(char *);
extern object *find_obj(creature *, otag *, char *, int);

struct home_pending {
    int active, reload;
    unsigned plot;
    const creature *owner;
    const iobuf *io;
    const extra *extr;
    dev_t device;
    ino_t inode;
    time_t issued;
    long gold;
    int level, class_id, room_id;
    char name[HD_HOME_NAME_BYTES], token[33];
};
static struct home_pending pending[PMAX];
/* A permit lives only across the synchronous movement/login call stack. It
 * cannot be obtained by a native teleport, follower, trap or staff command. */
static struct { const creature *player; int room; } entering[PMAX];

static int home_name(const char *input, char output[HD_HOME_NAME_BYTES])
{
    size_t i, length;
    char name[HD_HOME_NAME_BYTES] = {0};
    if (!input || (length = strnlen(input, HD_HOME_NAME_BYTES)) < 3 ||
        length >= HD_HOME_NAME_BYTES) return 0;
    for (i = 0; i < length; ++i) {
        unsigned char c = (unsigned char)input[i];
        if (c >= 'A' && c <= 'Z') c = (unsigned char)(c + 'a' - 'A');
        if (c < 'a' || c > 'z') return 0;
        name[i] = (char)(i ? c : c - 'a' + 'A');
    }
    memcpy(output, name, sizeof name);
    return 1;
}

static int home_player(const creature *player)
{
    char name[HD_HOME_NAME_BYTES];
    return player && player->type == PLAYER && home_name(player->name, name) &&
           !strcmp(name, player->name);
}

static int home_socket(const creature *player, struct stat *identity)
{
    int kind, fd = player ? player->fd : -1;
    socklen_t size = sizeof kind;
    if (!home_player(player) || fd < 0 || fd >= PMAX || fd >= Tablesize ||
        Ply[fd].ply != player || !Ply[fd].io || !Ply[fd].extr ||
        fstat(fd, identity) || !S_ISSOCK(identity->st_mode)) return 0;
    return getsockopt(fd, SOL_SOCKET, SO_TYPE, &kind, &size) == 0 &&
           size == sizeof kind && kind == SOCK_STREAM;
}

static int home_room_safe(const creature *player, const ctag *entry)
{
    unsigned members = 0;
    while (entry) {
        const etag *enemy;
        unsigned enemies = 0;
        if (++members > CMAX + PMAX || !entry->crt) return 0;
        for (enemy = entry->crt->first_enm; enemy; enemy = enemy->next_tag)
            if (++enemies > CMAX + PMAX ||
                strnlen(enemy->enemy, sizeof enemy->enemy) == sizeof enemy->enemy)
                return 0;
        if (is_enm_crt((char *)player->name, entry->crt)) return 0;
        entry = entry->next_tag;
    }
    return 1;
}

static const char *home_ready(const creature *player)
{
    struct stat identity;
    if (!home_socket(player, &identity))
        return "Housing could not verify this connection. Reconnect before trying again.";
    if (player->class < ASSASSIN || player->class >= CARETAKER)
        return "Housing requires an adventuring character.";
    if (!F_ISSET(player, PSECOK))
        return "Housing approval is pending. Try again shortly.";
    if (!player->parent_rom || player->parent_rom->rom_num != player->rom_num ||
        player->hpmax <= 0 || player->hpcur <= 0 || player->hpcur > player->hpmax ||
        player->mpmax < 0 || player->mpcur < 0 || player->mpcur > player->mpmax ||
        player->gold < 0 || player->gold > 2147483647L)
        return "Housing requires a living character with valid location and resources.";
    if (Ply[player->fd].extr->alias_crt || Ply[player->fd].extr->first_charm ||
        F_ISSET(player, PALIAS) || F_ISSET(player, PCHARM) || player->following || player->first_fol)
        return "Leave following groups and dismiss active companions before using housing.";
    if (player->first_enm || !home_room_safe(player, player->parent_rom->first_mon) ||
        !home_room_safe(player, player->parent_rom->first_ply))
        return "Housing is unavailable during combat or while someone here is targeting you.";
    return NULL;
}

static int home_authorized(const creature *player, unsigned plot)
{
    hd_home_record record;
    char owner[HD_HOME_NAME_BYTES];
    unsigned i;
    if (!home_player(player) || hd_home_owner(plot, owner) != HD_HOME_OK ||
        hd_home_read(owner, &record) != HD_HOME_OK || record.plot_id != plot ||
        record.guest_count > HD_HOME_GUEST_MAX)
        return 0;
    if (!strcmp(player->name, owner)) return 1;
    for (i = 0; i < record.guest_count; ++i)
        if (!strcmp(player->name, record.guests[i])) return 1;
    return 0;
}

static int private_authorized(const creature *player, int number)
{
#ifdef HD_CLAN_HALLS
    if (hd_clan_hall_room(number)) return hd_clan_hall_member(player, number);
#endif
    return home_authorized(player, (unsigned)number - HD_HOME_REGISTRY_ROOM);
}

static int private_registry(int number)
{
#ifdef HD_CLAN_HALLS
    if (hd_clan_hall_room(number)) return HD_CLAN_HALL_REGISTRY;
#else
    (void)number;
#endif
    return HD_HOME_REGISTRY_ROOM;
}

static int private_origin(int source, int destination)
{
#ifdef HD_CLAN_HALLS
    if (hd_clan_hall_room(destination)) {
        if (source == HD_CLAN_HALL_REGISTRY) return
            (destination - HD_CLAN_HALL_FIRST) % HD_CLAN_HALL_WINGS == 0;
        return hd_clan_hall_room(source) &&
            (source - HD_CLAN_HALL_FIRST) / HD_CLAN_HALL_WINGS ==
            (destination - HD_CLAN_HALL_FIRST) / HD_CLAN_HALL_WINGS;
    }
#else
    (void)destination;
#endif
    return source == (int)HD_HOME_REGISTRY_ROOM;
}

/* The first release's houses are quiet, empty rooms with one public exit.
 * A changed template fails closed instead of admitting unexpected world content. */
static int home_template(const room *location)
{
    const unsigned required[] = {RNOKIL, RNOMAG, RNOTEL, RNOLEA, RNDOOR};
    unsigned char expected[sizeof location->flags] = {0};
    const xtag *exit;
    unsigned i;
    if (!location || !hd_home_is_room(location->rom_num) || location->trap ||
        location->trapexit || location->special || location->traffic ||
        location->lolevel || location->hilevel ||
        location->first_mon || location->first_obj ||
        !F_ISSET(location, RNOKIL) || !F_ISSET(location, RNOMAG) ||
        !F_ISSET(location, RNOTEL) || !F_ISSET(location, RNOLEA) ||
        !F_ISSET(location, RNDOOR)) return 0;
    for (i = 0; i < sizeof required / sizeof required[0]; ++i)
        expected[required[i] / 8U] |= (unsigned char)(1U << (required[i] % 8U));
    if (memcmp(location->flags, expected, sizeof expected)) return 0;
    for (i = 0; i < 10; ++i)
        if (location->random[i] || location->perm_mon[i].misc ||
            location->perm_obj[i].misc) return 0;
    exit = location->first_ext;
    return exit && exit->ext && !exit->next_tag &&
           strnlen(exit->ext->name, sizeof exit->ext->name) < sizeof exit->ext->name &&
           !strcmp(exit->ext->name, "out") &&
           exit->ext->room == private_registry(location->rom_num) &&
           !exit->ext->flags[0] && !exit->ext->flags[1] &&
           !exit->ext->flags[2] && !exit->ext->flags[3] && !exit->ext->key &&
           !exit->ext->ltime.interval && !exit->ext->ltime.ltime &&
           !exit->ext->ltime.misc;
}

static int home_entry_ready(const creature *player)
{
    struct stat identity;
    if (!home_socket(player, &identity) || player->class < ASSASSIN ||
        player->class >= CARETAKER || player->hpcur <= 0 || player->hpcur > player->hpmax ||
        F_ISSET(player, PPOISN) || F_ISSET(player, PDISEA) ||
        player->following || player->first_fol || player->first_enm ||
        F_ISSET(player, PALIAS) || F_ISSET(player, PCHARM) ||
        Ply[player->fd].extr->alias_crt || Ply[player->fd].extr->first_charm)
        return 0;
    return !player->parent_rom ||
        (player->rom_num == player->parent_rom->rom_num &&
         home_room_safe(player, player->parent_rom->first_ply) &&
         home_room_safe(player, player->parent_rom->first_mon));
}

static room *public_room(int registry)
{
    room *location = NULL;
    if (load_rom(registry, &location) == 0 && location && location->rom_num == registry) return location;
    location = NULL;
    if (load_rom(1, &location) == 0 && location && location->rom_num == 1) return location;
    return NULL;
}

static void home_fence(creature *player)
{
    struct home_pending *state;
    if (!home_player(player) || player->fd < 0 || player->fd >= PMAX) return;
    state = &pending[player->fd];
    memset(state, 0, sizeof *state);
    state->reload = 1;
    state->owner = player;
    memcpy(state->name, player->name, strlen(player->name) + 1);
}

#ifdef HD_CLAN_EXPEDITIONS
int hd_clan_vault_reload(creature *player)
{
    home_fence(player);
    print(player->fd, "Vault transfer needs verification. Reconnect and check the vault history.\n");
    output_buf();
    return DISCONNECT;
}

int hd_clan_sanctuary_reload(creature *player)
{
    home_fence(player);
    print(player->fd, "Sanctuary recovery needs verification. Reconnect before trying again.\n");
    output_buf();
    return DISCONNECT;
}
#endif

static int home_result(creature *player, int result, const char *success)
{
    if (result == HD_HOME_OK) { print(player->fd, "%s\n", success); return 0; }
    if (result == HD_HOME_FAILURE || result == HD_HOME_NONE) {
        print(player->fd, "Housing action was not saved. Your character and belongings are unchanged.\n");
        return 0;
    }
    home_fence(player);
    if (result == HD_HOME_CONFLICT)
        print(player->fd, "Your saved housing or character changed. Reconnect before trying again.\n");
    else
        print(player->fd, "Housing save could not be confirmed. Reconnect and check hhome status and hhome storage before trying again.\n");
    output_buf();
    return DISCONNECT;
}

static int home_transfer(creature *player, room *destination)
{
    int fd;
    if (!player || !player->parent_rom || !destination) return 0;
    fd = player->fd;
    if (fd < 0 || fd >= PMAX) return 0;
    if (hd_home_is_room(destination->rom_num)) {
        if (!private_origin(player->rom_num, destination->rom_num) || !home_template(destination) ||
            !hd_home_enter_allowed(player, destination->rom_num)) return 0;
        entering[fd].player = player;
        entering[fd].room = destination->rom_num;
    }
    if (hd79_breath_precommit(player, destination)) {
        memset(&entering[fd], 0, sizeof entering[fd]);
        (void)hd_home_travel_failure(player);
        return 0;
    }
    del_ply_rom(player, player->parent_rom);
    add_ply_rom(player, destination);
    memset(&entering[fd], 0, sizeof entering[fd]);
    if (hd_home_pending_reload(player) || player->parent_rom != destination ||
        player->rom_num != destination->rom_num) {
        (void)hd_home_travel_failure(player);
        return 0;
    }
    return 1;
}

static int home_eject(creature *player)
{
    room *destination = public_room(private_registry(player->rom_num));
#ifdef HD_CLAN_HALLS
    if (hd_clan_hall_room(player->rom_num))
        print(player->fd, "You no longer have access to this hall. Returning to the Guild Registry.\n");
    else
#endif
        print(player->fd, "You no longer have access to this home. Returning to the Housing Registry.\n");
    if (destination && home_transfer(player, destination)) return HD_HOME_COMMAND_BLOCKED;
    home_fence(player);
    print(player->fd, "Housing could not safely move this session. Reconnect to return to a public room.\n");
    output_buf();
    return DISCONNECT;
}

#ifdef HD_CLAN_HALLS
int hd_clan_hall_plot_ready(unsigned plot)
{
    int id, first;
    room *location;
    if (!plot || plot > HD_CLAN_HALL_PLOTS) return 0;
    first = HD_CLAN_HALL_FIRST + (int)(plot - 1) * HD_CLAN_HALL_WINGS;
    for (id = first; id < first + HD_CLAN_HALL_WINGS; id++) {
        location = NULL;
        if (load_rom(id, &location) < 0 || !home_template(location) || location->rom_num != id ||
            location->first_ply) return 0;
    }
    return 1;
}

int hd_clan_hall_move(creature *player, int number)
{
    room *destination = NULL;
    const char *reason = home_ready(player);
    if (reason) { print(player->fd, "%s\n", reason); return 0; }
    if (number == player->rom_num) { print(player->fd, "You are already there.\n"); return 0; }
    if ((number == HD_CLAN_HALL_REGISTRY &&
         !hd_clan_hall_member(player, player->rom_num)) ||
        (number != HD_CLAN_HALL_REGISTRY &&
         (!hd_clan_hall_room(number) || !hd_home_enter_allowed(player, number))) ||
        load_rom(number, &destination) < 0 || !destination || destination->rom_num != number) {
        print(player->fd, "That Oceancrest hall room is unavailable.\n");
        return 0;
    }
    if (!home_transfer(player, destination)) {
        if (hd_home_pending_reload(player)) return DISCONNECT;
        print(player->fd, "Hall travel could not be completed.\n");
        return 0;
    }
    print(player->fd, "%s\n", destination->name);
    return 0;
}

int hd_clan_hall_recheck(creature *player)
{
    if (player && hd_clan_hall_room(player->rom_num) &&
        !hd_clan_hall_member(player, player->rom_num)) return home_eject(player);
    return 0;
}
#endif

static int home_word(const char *text, const char *expected)
{
    while (*text && *expected) {
        unsigned char c = (unsigned char)*text++;
        if (c >= 'A' && c <= 'Z') c = (unsigned char)(c + 'a' - 'A');
        if (c != (unsigned char)*expected++) return 0;
    }
    return !*text && !*expected;
}

static int home_words(const cmd *command, char buffer[256], char *words[5])
{
    size_t length, i;
    char *cursor;
    int count = 0;
    if (!command || (length = strnlen(command->fullstr, sizeof command->fullstr)) >=
        sizeof command->fullstr - 1) return -1;
    for (i = 0; i < length; ++i) {
        unsigned char c = (unsigned char)command->fullstr[i];
        if ((c < 32 && c != '\t') || c == 127) return -1;
    }
    memcpy(buffer, command->fullstr, length + 1);
    cursor = buffer;
    while (*cursor) {
        char *start;
        while (*cursor == ' ' || *cursor == '\t') ++cursor;
        if (!*cursor) break;
        if (count == 5) return -1;
        start = words[count++] = cursor;
        while (*cursor && *cursor != ' ' && *cursor != '\t') ++cursor;
        if ((size_t)(cursor - start) > 32) return -1;
        if (*cursor) *cursor++ = 0;
    }
    return count;
}

static int home_number(const char *text, unsigned limit, unsigned *out)
{
    unsigned value = 0;
    if (!*text) return 0;
    while (*text) {
        unsigned digit;
        if (*text < '0' || *text > '9') return 0;
        digit = (unsigned)(*text++ - '0');
        if (digit > limit || value > (limit - digit) / 10U) return 0;
        value = value * 10U + digit;
    }
    if (!value || value > limit) return 0;
    *out = value;
    return 1;
}

static int home_nonce(char token[33])
{
    static const char hex[] = "0123456789abcdef";
    unsigned char data[16];
    struct stat identity;
    size_t used = 0, i;
    int fd = open("/dev/urandom", O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) return 0;
    if (fstat(fd, &identity) || !S_ISCHR(identity.st_mode)) { close(fd); return 0; }
    while (used < sizeof data) {
        ssize_t count = read(fd, data + used, sizeof data - used);
        if (count < 0 && errno == EINTR) continue;
        if (count <= 0) { close(fd); return 0; }
        used += (size_t)count;
    }
    if (close(fd)) return 0;
    for (i = 0; i < sizeof data; ++i) {
        token[2*i] = hex[data[i] >> 4]; token[2*i+1] = hex[data[i] & 15];
    }
    token[32] = 0;
    return 1;
}

static void home_usage(int fd)
{
    print(fd, "HOME: hhome status | list | buy | confirm <code> | cancel\n");
    print(fd, "hhome enter [owner] | leave | guests | allow <name> | revoke <name>\n");
    print(fd, "hhome storage | store <keyword> [number] | take <slot>\n");
    print(fd, "One permanent home costs 100,000 gold at level 5. Guests may visit; only you may use your storage.\n");
    print(fd, "Buy and enter at the Housing Registry. Home is an alias for hhome. See help hhome.\n");
}

static int home_read_self(creature *player, hd_home_record *record)
{
    int result = hd_home_read(player->name, record);
    if (result == HD_HOME_NONE) print(player->fd, "You do not own a home. Visit the Housing Registry and use hhome buy for a quote.\n");
    else if (result != HD_HOME_OK) print(player->fd, "Your housing record could not be verified. No housing action was taken.\n");
    return result;
}

static int home_status(creature *player)
{
    hd_home_record record;
    hd_home_item items[HD_HOME_STORAGE_NODES];
    unsigned nodes = 0;
    print(player->fd, "HOLLOWDEEP HOMES\n");
    if (home_read_self(player, &record) == HD_HOME_OK) {
        if (hd_home_vault_list(&record, items, &nodes) != HD_HOME_OK) {
            print(player->fd, "Your stored items could not be verified. Ask staff to inspect the record.\n");
            return 0;
        }
        print(player->fd, "Owner: %s. Home plot: %u. Guests: %u/8.\n", player->name, record.plot_id, record.guest_count);
        print(player->fd, "Storage: %u/20 objects across %u slots; nested contents count toward capacity.\n", nodes, record.vault_count);
        print(player->fd, "Ownership is permanent and survives remort. There is no rent or automatic repossession.\n");
    }
    print(player->fd, "Home price: 100,000 gold. Purchase level: 5. Enter homes from the Housing Registry.\n");
    return 0;
}

static int home_list(creature *player)
{
    char owners[HD_HOME_PLOT_COUNT][HD_HOME_NAME_BYTES];
    unsigned i, free_plots = 0;
    if (hd_home_directory(owners) != HD_HOME_OK) {
        print(player->fd, "The home directory could not be verified. No plot was offered.\n"); return 0;
    }
    print(player->fd, "HOLLOWDEEP HOME DIRECTORY\n");
    for (i = 0; i < HD_HOME_PLOT_COUNT; ++i)
        if (owners[i][0]) print(player->fd, "Plot %u: %s (owner or named guests only).\n", i + 1, owners[i]);
        else ++free_plots;
    print(player->fd, "Available plots: %u of %u. A home costs 100,000 gold.\n", free_plots, HD_HOME_PLOT_COUNT);
    return 0;
}

static int home_quote(creature *player)
{
    struct home_pending shown;
    struct stat identity;
    hd_home_record record;
    char owners[HD_HOME_PLOT_COUNT][HD_HOME_NAME_BYTES];
    const char *reason = home_ready(player);
    unsigned plot;
    int result;
    if (reason) { print(player->fd, "%s\n", reason); return 0; }
    if (player->rom_num != (int)HD_HOME_REGISTRY_ROOM || player->level < (int)HD_HOME_PURCHASE_LEVEL) {
        print(player->fd, "Home purchases require level 5 at the Housing Registry.\n"); return 0;
    }
    if (player->gold < HD_HOME_PRICE) { print(player->fd, "You need 100,000 gold to buy a home.\n"); return 0; }
    result = hd_home_read(player->name, &record);
    if (result == HD_HOME_OK) { print(player->fd, "You already own a home. Each character may own one.\n"); return 0; }
    if (result != HD_HOME_NONE || hd_home_directory(owners) != HD_HOME_OK || !home_socket(player, &identity)) {
        print(player->fd, "Housing records could not be verified. No gold was taken.\n"); return 0;
    }
    for (plot = 0; plot < HD_HOME_PLOT_COUNT && owners[plot][0]; ++plot) { }
    if (plot == HD_HOME_PLOT_COUNT) { print(player->fd, "All home plots are owned. No gold was taken.\n"); return 0; }
    memset(&shown, 0, sizeof shown);
    shown.issued = time(NULL);
    if (shown.issued <= 0 || !home_nonce(shown.token)) {
        print(player->fd, "Housing could not create a secure purchase quote. No gold was taken.\n"); return 0;
    }
    shown.active = 1; shown.plot = plot + 1; shown.owner = player;
    shown.io = Ply[player->fd].io; shown.extr = Ply[player->fd].extr;
    shown.device = identity.st_dev; shown.inode = identity.st_ino;
    shown.gold = player->gold; shown.level = player->level;
    shown.class_id = player->class; shown.room_id = player->rom_num;
    memcpy(shown.name, player->name, strlen(player->name) + 1);
    pending[player->fd] = shown;
    print(player->fd, "HOME PURCHASE PREVIEW: plot %u for 100,000 gold.\n", shown.plot);
    print(player->fd, "Gold: %ld to %ld. Includes 20 stored objects and 8 named guests.\n", player->gold, player->gold - HD_HOME_PRICE);
    print(player->fd, "Permanent ownership; no rent, resale or transfer in this release. The plot remains available to other buyers until confirmed.\n");
    print(player->fd, "This quote expires in 120 seconds and works once. No gold has been taken.\n");
    print(player->fd, "To confirm: hhome confirm %s\n", shown.token);
    print(player->fd, "To cancel: hhome cancel\n");
    return 0;
}

static int home_confirm(creature *player, const char *token)
{
    struct home_pending *shown = &pending[player->fd];
    struct stat identity;
    hd_home_record record;
    const char *reason;
    time_t now = time(NULL);
    unsigned i, plot;
    if (!shown->active) { print(player->fd, "There is no active home purchase quote. Use hhome buy.\n"); return 0; }
    shown->active = 0;
    if (strlen(token) != 32) goto invalid;
    for (i = 0; i < 32; ++i)
        if (!((token[i] >= '0' && token[i] <= '9') || (token[i] >= 'a' && token[i] <= 'f'))) goto invalid;
    if (memcmp(token, shown->token, 32) || now <= 0 || now < shown->issued ||
        difftime(now, shown->issued) >= HD_HOME_CONFIRM_SECONDS || shown->owner != player ||
        strcmp(shown->name, player->name) || !home_socket(player, &identity) ||
        shown->io != Ply[player->fd].io || shown->extr != Ply[player->fd].extr ||
        shown->device != identity.st_dev || shown->inode != identity.st_ino ||
        shown->gold != player->gold || shown->level != player->level ||
        shown->class_id != player->class || shown->room_id != player->rom_num)
        goto invalid;
    reason = home_ready(player);
    if (reason) { print(player->fd, "%s Start a fresh quote when ready.\n", reason); return 0; }
    plot = shown->plot;
    return home_result(player, hd_home_purchase(player, plot, &record),
                       "Home purchased for 100,000 gold. Ownership saved. Use hhome enter from the Housing Registry.");
invalid:
    print(player->fd, "Home confirmation is invalid, expired or no longer matches this character. Use hhome buy for a fresh quote.\n");
    return 0;
}

static int home_enter(creature *player, const char *target)
{
    hd_home_record record;
    char owner[HD_HOME_NAME_BYTES];
    room *destination = NULL;
    const char *reason = home_ready(player);
    if (reason) { print(player->fd, "%s\n", reason); return 0; }
    if (player->rom_num != (int)HD_HOME_REGISTRY_ROOM) {
        print(player->fd, "Enter homes from the Housing Registry.\n"); return 0;
    }
    if (F_ISSET(player, PPOISN) || F_ISSET(player, PDISEA)) {
        print(player->fd, "Recover from poison or disease before entering a home.\n");
        return 0;
    }
    if (!home_name(target ? target : player->name, owner) ||
        hd_home_read(owner, &record) != HD_HOME_OK ||
        !home_authorized(player, record.plot_id)) {
        print(player->fd, "That home is unavailable or you do not have guest permission.\n"); return 0;
    }
    if (load_rom((int)HD_HOME_REGISTRY_ROOM + record.plot_id, &destination) < 0 ||
        !home_template(destination)) {
        print(player->fd, "That home could not be safely loaded. No movement occurred.\n"); return 0;
    }
    if (hd_home_travel_ready(player) != HD_HOME_OK) {
        print(player->fd, "Dismount and dismiss active companions; finish any pending recovery before entering a home.\n"); return 0;
    }
    if (!home_transfer(player, destination)) {
        if (hd_home_pending_reload(player)) return DISCONNECT;
        print(player->fd, "Home travel could not be completed. Check your location before trying again.\n"); return 0;
    }
    print(player->fd, "You entered %s's home. Guests may visit; storage belongs to the owner.\n", owner);
    return 0;
}

static int home_leave(creature *player)
{
    room *destination;
    const char *reason;
    if (!personal_room(player->rom_num)) { print(player->fd, "You are not inside a home.\n"); return 0; }
    reason = home_ready(player);
    if (reason) { print(player->fd, "%s\n", reason); return 0; }
    destination = public_room(HD_HOME_REGISTRY_ROOM);
    if (!destination || !home_transfer(player, destination)) {
        if (hd_home_pending_reload(player)) return DISCONNECT;
        print(player->fd, "Home travel could not be completed. Check your location before trying again.\n"); return 0;
    }
    print(player->fd, "You returned to the Housing Registry.\n");
    return 0;
}

static int home_guests(creature *player)
{
    hd_home_record record;
    unsigned i;
    if (home_read_self(player, &record) != HD_HOME_OK) return 0;
    print(player->fd, "YOUR HOME GUESTS: %u/8. Guests may enter and visit; they cannot use your storage.\n", record.guest_count);
    for (i = 0; i < record.guest_count; ++i) print(player->fd, "%s\n", record.guests[i]);
    return 0;
}

static int home_guest_change(creature *player, const char *name, int allow)
{
    hd_home_record record, next;
    char guest[HD_HOME_NAME_BYTES];
    const char *reason = home_ready(player);
    int result;
    if (reason) { print(player->fd, "%s\n", reason); return 0; }
    if (!home_name(name, guest) || !strcmp(guest, player->name)) {
        print(player->fd, "Choose another saved character using its full name, 3-19 letters.\n"); return 0;
    }
    if (home_read_self(player, &record) != HD_HOME_OK) return 0;
    result = hd_home_guest_change(player, record.revision, guest, allow, &next);
    if (result == HD_HOME_OK && !allow) {
        creature *online = find_who(guest);
        if (online && online != player && online->rom_num == (int)HD_HOME_REGISTRY_ROOM + record.plot_id &&
            home_eject(online) == DISCONNECT) disconnect(online->fd);
    }
    return home_result(player, result, allow ?
                       "Guest permission saved. The guest may visit but cannot use your storage." :
                       "Guest permission revoked. The guest no longer has access to your home.");
}

static int home_storage(creature *player)
{
    hd_home_record record;
    hd_home_item items[HD_HOME_STORAGE_NODES];
    unsigned i, nodes;
    if (home_read_self(player, &record) != HD_HOME_OK) return 0;
    if (hd_home_vault_list(&record, items, &nodes) != HD_HOME_OK) {
        print(player->fd, "Your stored items could not be verified. No storage action was taken.\n"); return 0;
    }
    print(player->fd, "YOUR HOME STORAGE: %u/20 objects in %u slots.\n", nodes, record.vault_count);
    for (i = 0; i < record.vault_count; ++i)
        print(player->fd, "Slot %u: %s (%u objects; weight %ld).\n", i + 1, items[i].name, items[i].nodes, items[i].weight);
    print(player->fd, "Store or retrieve only while inside your own home. Use the displayed slot number to retrieve an item.\n");
    return 0;
}

static int home_inventory(const otag *entry, const object **seen, unsigned *used, unsigned depth)
{
    while (entry) {
        const object *item = entry->obj;
        unsigned i;
        if (!item || depth > 32 || *used >= 256 || strnlen(item->name, sizeof item->name) == sizeof item->name)
            return 0;
        for (i = 0; i < 3; ++i) if (strnlen(item->key[i], sizeof item->key[i]) == sizeof item->key[i]) return 0;
        for (i = 0; i < *used; ++i) if (seen[i] == item) return 0;
        seen[(*used)++] = item;
        if (!home_inventory(item->first_obj, seen, used, depth + 1)) return 0;
        entry = entry->next_tag;
    }
    return 1;
}

static int home_item_action(creature *player, const char *keyword, unsigned number, int retrieve)
{
    hd_home_record record, next;
    object *item;
    const object *seen[256];
    unsigned used = 0;
    char key[33];
    size_t i;
    const char *reason = home_ready(player);
    if (reason) { print(player->fd, "%s\n", reason); return 0; }
    if (home_read_self(player, &record) != HD_HOME_OK) return 0;
    if (player->rom_num != (int)HD_HOME_REGISTRY_ROOM + record.plot_id) {
        print(player->fd, "Only the owner may use storage, while inside their own home.\n"); return 0;
    }
    if (retrieve)
        return home_result(player, hd_home_withdraw(player, record.revision, number, &next),
                           "Item retrieved. Your inventory and home storage were saved together.");
    if (!keyword || !home_inventory(player->first_obj, seen, &used, 1)) {
        print(player->fd, "Your carried inventory could not be verified. No item was moved.\n"); return 0;
    }
    for (i = 0; keyword[i] && i < sizeof key - 1; ++i)
        key[i] = keyword[i] >= 'A' && keyword[i] <= 'Z' ? (char)(keyword[i] + 'a' - 'A') : keyword[i];
    key[i] = 0;
    item = find_obj(player, player->first_obj, key, (int)number);
    if (!item) { print(player->fd, "That unequipped item is not in your carried inventory.\n"); return 0; }
    return home_result(player, hd_home_deposit(player, record.revision, item, &next),
                       "Item stored. Your inventory and home storage were saved together.");
}
#endif

int hd_home_enter_allowed(const creature *player, int number)
{
    if (!hd_home_is_room(number)) return 1;
#ifdef HD_HOME_NATIVE
    return home_entry_ready(player) &&
           private_authorized(player, number) &&
           hd_home_travel_ready(player) == HD_HOME_OK;
#else
    (void)player;
    return 0;
#endif
}

room *hd_home_resolve_entry(creature *player, room *destination)
{
    if (!destination || !hd_home_is_room(destination->rom_num)) return destination;
#ifdef HD_HOME_NATIVE
    int fd = player ? player->fd : -1;
    room *fallback;
    creature proposed;
    if (fd >= 0 && fd < PMAX && entering[fd].player == player &&
        entering[fd].room == destination->rom_num) {
        memset(&entering[fd], 0, sizeof entering[fd]);
        if (home_template(destination) && hd_home_enter_allowed(player, destination->rom_num))
            return destination;
    }
    if (player && player->fd >= 0) print(player->fd, "That home is private or unavailable. Returning to a public room.\n");
    fallback = public_room(private_registry(destination->rom_num));
    /* This is a final defense. Known routes reject before unlinking. A newly
     * added route cannot leave a stale private room in the durable snapshot. */
    if (!home_player(player) || !fallback) {
        if (player) (void)hd_home_travel_failure(player);
        return NULL;
    }
    proposed = *player;
    proposed.rom_num = fallback->rom_num;
    proposed.parent_rom = fallback;
    if (hd_store_save_live_player(player->name, &proposed) != HD_STORE_OK) {
        (void)hd_home_travel_failure(player);
        return NULL;
    }
    player->rom_num = fallback->rom_num;
    return fallback;
#else
    (void)player;
    return NULL;
#endif
}

int hd_home_native_route(creature *player, int number)
{
    if (!hd_home_is_room(number)) return 1;
    if (player && player->fd >= 0) {
#ifdef HD_CLAN_HALLS
        if (hd_clan_hall_room(number))
            print(player->fd, "Use hclan hall to enter or navigate Oceancrest guild halls.\n");
        else
#endif
            print(player->fd, "Enter homes with hhome enter at the Housing Registry.\n");
    }
    return 0;
}

int hd_home_precommit_allowed(const creature *player, const room *destination)
{
    if (!destination || !hd_home_is_room(destination->rom_num)) return destination != NULL;
#ifdef HD_HOME_NATIVE
    if (player && player->fd >= 0 && player->fd < PMAX &&
        entering[player->fd].player == player &&
        entering[player->fd].room == destination->rom_num &&
        private_origin(player->rom_num, destination->rom_num) && player->parent_rom &&
        home_template(destination) && hd_home_enter_allowed(player, destination->rom_num)) return 1;
#else
    (void)player;
#endif
    return 0;
}

int hd_home_prepare_login(creature *player, room **destination)
{
#ifdef HD_HOME_NATIVE
    creature proposed;
    room *safe;
    if (!home_player(player) || !destination || !*destination ||
        player->fd < 0 || player->fd >= PMAX) return 0;
    if (!hd_home_is_room((*destination)->rom_num) && !hd_home_is_room(player->rom_num)) return 1;
    if (home_template(*destination) && hd_home_enter_allowed(player, (*destination)->rom_num)) {
        entering[player->fd].player = player;
        entering[player->fd].room = (*destination)->rom_num;
        return 1;
    }
    safe = public_room(private_registry(hd_home_is_room((*destination)->rom_num) ?
                                       (*destination)->rom_num : player->rom_num));
    if (!safe) { (void)hd_home_travel_failure(player); return 0; }
    proposed = *player;
    proposed.rom_num = safe->rom_num;
    proposed.parent_rom = safe;
    if (hd_store_save_live_player(player->name, &proposed) != HD_STORE_OK) {
        (void)hd_home_travel_failure(player);
        return 0;
    }
    player->rom_num = safe->rom_num;
    *destination = safe;
    print(player->fd, "That home is private or unavailable. Returning to a public room.\n");
    return 1;
#else
    (void)player; (void)destination;
    return 1;
#endif
}

int hd_home_travel_failure(creature *player)
{
#ifdef HD_HOME_NATIVE
    home_fence(player);
    if (player && player->fd >= 0)
        print(player->fd, "Housing travel could not be confirmed. Reconnect to reload your saved location.\n");
    output_buf();
#else
    (void)player;
#endif
    return DISCONNECT;
}

int hd_home_view_allowed(const creature *viewer, const room *location)
{
    if (!location || !hd_home_is_room(location->rom_num)) return 1;
#ifdef HD_HOME_NATIVE
    if (viewer && viewer->parent_rom == location && viewer->rom_num == location->rom_num &&
        private_authorized(viewer, location->rom_num)) return 1;
    if (viewer && viewer->fd >= 0) {
#ifdef HD_CLAN_HALLS
        if (hd_clan_hall_room(location->rom_num))
            print(viewer->fd, "That guild hall is private.\n");
        else
#endif
            print(viewer->fd, "That home's contents are private.\n");
    }
#else
    (void)viewer;
#endif
    return 0;
}

int hd_home_command_guard(creature *player, int number, const char *resolved)
{
#ifdef HD_HOME_NATIVE
    if (hd_home_pending_reload(player)) return DISCONNECT;
    if (player && !hd_home_is_room(player->rom_num) && hd_home_build_reserved(player->rom_num)) {
        switch (number) {
        case 104: case 105: case 106: case 109: case 113: case 116: case 117:
        case 119: case 120: case 130: case 131: case 132: case 133: case 137:
            print(player->fd, "The Housing Registry and home rooms are reserved from building.\n");
            return HD_HOME_COMMAND_BLOCKED;
        default: break;
        }
    }
    if (!player || !hd_home_is_room(player->rom_num)) return 0;
    if (!home_template(player->parent_rom) ||
        !private_authorized(player, player->rom_num)) return home_eject(player);
#ifdef HD_CLAN_EXPEDITIONS
    if (number == 48 && hd_clan_workshop(player)) return 0;
#endif
#ifdef HD_CLAN_HALLS
    if (number == 244 && hd_clan_hall_room(player->rom_num)) {
        print(player->fd, "Use hclan hall for Oceancrest guild halls.\n");
        return HD_HOME_COMMAND_BLOCKED;
    }
#endif
    /* Resolve aliases before this allowlist. Native equipment actions can
     * drop items on alignment shocks, so those actions belong outside homes. */
    switch (number) {
    case 1: case 2: case 3: case 4: case 6: case 8: case 11: case 14: case 15:
    case 16: case 17: case 20: case 24: case 25: case 27: case 28: case 29:
    case 30: case 49: case 52: case 57: case 59: case 61: case 68: case 69:
    case 80: case 84: case 85: case 87: case 88: case 89: case 91: case 94:
    case 95: case 96: case 97: case 201: case 240: case 241:
    case 242: case 244: case 250: case 251:
        return 0;
    case 100:
        /* Number 100 also dispatches mounts, conjuration and Bard songs.
         * Native defecate creates a floor object. Never allow it wholesale. */
        if (resolved) {
            static const char *const social[] = {
                "nod", "smile", "wave", "sit", "stand", "sleep", "rest",
                "laugh", "cheer", "ponder", "think", "hum", "relax", "wink",
                "hug", "clap", "bow", "grin", "frown", "sigh", "shrug",
                "chuckle", "snicker", "giggle", "pat", "comfort",
                "yawn", "blush", "curtsy", "gasp", "dance", "snap", "mapradius"
            };
            unsigned i;
            for (i = 0; i < sizeof social / sizeof social[0]; ++i)
                if (!strcmp(resolved, social[i])) return 0;
        }
        /* Fall through to the same guidance for unsupported actions. */
        /* fallthrough */
    default:
        print(player->fd, "Homes are for visiting and safe storage. Use hhome store/take for items, or leave for equipment, combat and other actions.\n");
        return HD_HOME_COMMAND_BLOCKED;
    }
#else
    (void)player; (void)number; (void)resolved;
    return 0;
#endif
}

int hd_home_pending_reload(const creature *player)
{
#ifdef HD_HOME_NATIVE
    int fd = player ? player->fd : -1;
    return fd >= 0 && fd < PMAX && pending[fd].reload && pending[fd].owner == player;
#else
    (void)player; return 0;
#endif
}

int hd_home_blocks_save(const char *name)
{
#ifdef HD_HOME_NATIVE
    int fd;
    if (!name) return 0;
    for (fd = 0; fd < PMAX; ++fd)
        if (pending[fd].reload && !strcmp(pending[fd].name, name)) return 1;
#else
    (void)name;
#endif
    return 0;
}

void hd_home_forget(int fd)
{
#ifdef HD_HOME_NATIVE
    if (fd >= 0 && fd < PMAX) {
        memset(&pending[fd], 0, sizeof pending[fd]);
        memset(&entering[fd], 0, sizeof entering[fd]);
    }
#else
    (void)fd;
#endif
}

int hd_home(creature *player, cmd *command)
{
#ifdef HD_HOME_NATIVE
    char buffer[256], *words[5];
    unsigned number;
    int count;
    if (!home_player(player) || player->fd < 0 || player->fd >= PMAX) return 0;
    if (hd_home_pending_reload(player)) return DISCONNECT;
    count = home_words(command, buffer, words);
    if (count < 1 || (!home_word(words[0], "hhome") && !home_word(words[0], "home"))) {
        pending[player->fd].active = 0; home_usage(player->fd); return 0;
    }
    if (count == 1 || (count == 2 && home_word(words[1], "status"))) return home_status(player);
    if (count == 2 && home_word(words[1], "list")) return home_list(player);
    if (count == 2 && home_word(words[1], "cancel")) {
        hd_home_forget(player->fd); print(player->fd, "Home purchase quote canceled. No gold was taken.\n"); return 0;
    }
    if (count >= 2 && home_word(words[1], "buy")) {
        hd_home_forget(player->fd);
        if (count == 2) return home_quote(player);
    } else if (count >= 2 && home_word(words[1], "confirm")) {
        if (count == 3) return home_confirm(player, words[2]);
        pending[player->fd].active = 0;
    } else if ((count == 2 || count == 3) && home_word(words[1], "enter")) {
        return home_enter(player, count == 3 ? words[2] : NULL);
    } else if (count == 2 && home_word(words[1], "leave")) return home_leave(player);
    else if (count == 2 && home_word(words[1], "guests")) return home_guests(player);
    else if (count == 3 && home_word(words[1], "allow")) return home_guest_change(player, words[2], 1);
    else if (count == 3 && home_word(words[1], "revoke")) return home_guest_change(player, words[2], 0);
    else if (count == 2 && home_word(words[1], "storage")) return home_storage(player);
    else if ((count == 3 || count == 4) && home_word(words[1], "store")) {
        number = 1;
        if (count == 3 || home_number(words[3], 256, &number)) return home_item_action(player, words[2], number, 0);
    } else if (count == 3 && home_word(words[1], "take") && home_number(words[2], HD_HOME_STORAGE_NODES, &number))
        return home_item_action(player, NULL, number, 1);
    home_usage(player->fd);
    return 0;
#else
    (void)command;
    if (player && player->type == PLAYER)
        print(player->fd, "Player homes are unavailable in this build; they require the native atomic home store. No character was changed.\n");
    return 0;
#endif
}
