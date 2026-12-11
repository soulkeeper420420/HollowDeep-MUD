/* Run the real home handler and native parser against controlled transaction
 * and movement boundaries. Real socket identities make quote replay checks
 * exercise the same descriptor binding as the server. No player files exist. */
#ifdef HD74_PRIVATE_NATIVE
#include "hd_player_store.h"
#else
#include "mstruct.h"
#endif
#include "hollowdeep_home.h"
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

extern void parse(char *, cmd *);
static unsigned checks;
static char output[PMAX][8192];
#define CHECK(test) do { if (!(test)) { \
    fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #test); \
    exit(1); } ++checks; } while (0)

void print(int fd, const char *format, ...)
{
    va_list args;
    size_t used;
    CHECK(fd >= 0 && fd < PMAX);
    used = strlen(output[fd]);
    va_start(args, format);
    (void)vsnprintf(output[fd] + used, sizeof output[fd] - used, format, args);
    va_end(args);
}

#ifdef HD_HOME_NATIVE
#ifdef HD_CLAN_HALLS
#include "hollowdeep_social.h"
#endif
struct { creature *ply; iobuf *io; extra *extr; } Ply[PMAX];
int Tablesize = PMAX;
static struct context {
    creature player;
    iobuf io;
    extra transient;
    ctag tag;
    int sockets[2], connected;
} contexts[3];
#define OWNER (&contexts[0].player)
#define GUEST (&contexts[1].player)
#define STRANGER (&contexts[2].player)
static room registry, start, homes[HD_HOME_PLOT_COUNT];
static xtag exits[HD_HOME_PLOT_COUNT];
static __typeof__(*exits[0].ext) exit_data[HD_HOME_PLOT_COUNT];
#ifdef HD_CLAN_HALLS
static room guild_registry, hall[HD_CLAN_HALL_WINGS];
static xtag hall_exits[HD_CLAN_HALL_WINGS];
static __typeof__(*exits[0].ext) hall_exit_data[HD_CLAN_HALL_WINGS];
static int hall_access;
#endif

static hd_home_record records[3];
static int durable[3];
static int mutation_result, travel_result, location_result;
static int purchases, changes, deposits, withdrawals, saves, movements;
static int flushes, disconnected, lookups, receipt_ready, read_error;
static int registry_missing, start_missing, initialized;
static object item;
static otag item_tag;
static time_t clock_now;

time_t home_runtime_time(time_t *value)
{
    if (value) *value = clock_now;
    return clock_now;
}

static int index_name(const char *name)
{
    int i;
    for (i = 0; i < 3; ++i)
        if (!strcmp(name, contexts[i].player.name)) return i;
    return -1;
}

static int index_player(const creature *player)
{
    int i;
    for (i = 0; i < 3; ++i)
        if (player == &contexts[i].player) return i;
    return -1;
}

static void unlink_player(creature *player)
{
    ctag **at;
    if (!player->parent_rom) return;
    at = &player->parent_rom->first_ply;
    while (*at && (*at)->crt != player) at = &(*at)->next_tag;
    CHECK(*at != NULL);
    *at = (*at)->next_tag;
    contexts[index_player(player)].tag.next_tag = NULL;
    player->parent_rom = NULL;
}

static void place_player(creature *player, room *location)
{
    int i = index_player(player);
    CHECK(i >= 0);
    if (player->parent_rom) unlink_player(player);
    contexts[i].tag.crt = player;
    contexts[i].tag.next_tag = location->first_ply;
    location->first_ply = &contexts[i].tag;
    player->parent_rom = location;
    player->rom_num = location->rom_num;
}

void output_buf(void) { ++flushes; }
void disconnect(int fd)
{
    int i;
    CHECK(fd >= 0 && fd < PMAX && Ply[fd].ply);
    i = index_player(Ply[fd].ply);
    CHECK(i >= 0 && hd_home_pending_reload(Ply[fd].ply));
    unlink_player(Ply[fd].ply);
    contexts[i].connected = 0;
    ++disconnected;
}

#ifdef HD_CLAN_HALLS
int hd_clan_hall_room(int number)
{
    return number >= HD_CLAN_HALL_FIRST && number < HD_CLAN_HALL_END;
}
int hd_clan_hall_member(const creature *player, int number)
{
    return hall_access && player == OWNER && number >= HD_CLAN_HALL_FIRST &&
        number < HD_CLAN_HALL_FIRST + HD_CLAN_HALL_WINGS;
}
#endif

int load_rom(int number, room **out)
{
    if (number == 8500 && !registry_missing) { *out = &registry; return 0; }
    if (number == 1 && !start_missing) { *out = &start; return 0; }
#ifdef HD_CLAN_HALLS
    if (number == HD_CLAN_HALL_REGISTRY) { *out = &guild_registry; return 0; }
    if (number >= HD_CLAN_HALL_FIRST && number < HD_CLAN_HALL_FIRST + HD_CLAN_HALL_WINGS) {
        *out = &hall[number - HD_CLAN_HALL_FIRST]; return 0;
    }
#endif
    if (number >= 8501 && number <= 8564) { *out = &homes[number - 8501]; return 0; }
    return -1;
}
void del_ply_rom(creature *player, room *location)
{
    CHECK(player->parent_rom == location);
    unlink_player(player);
}
void add_ply_rom(creature *player, room *location)
{
    room *resolved = hd_home_resolve_entry(player, location);
    if (!resolved) return;
    place_player(player, resolved);
    ++movements;
}
int hd79_breath_precommit(creature *player, room *destination)
{
    int i = index_player(player);
    CHECK(i >= 0);
    if (!hd_home_precommit_allowed(player, destination)) return -1;
    if (travel_result) return travel_result;
    durable[i] = destination->rom_num;
    return 0;
}
int hd_store_save_live_player(const char *name, creature *proposed)
{
    int i = index_name(name);
    CHECK(i >= 0 && proposed != &contexts[i].player);
    CHECK(!strcmp(name, proposed->name));
    CHECK(proposed->parent_rom && proposed->parent_rom->rom_num == proposed->rom_num);
    ++saves;
    if (location_result == HD_STORE_OK || location_result == HD_STORE_UNCERTAIN)
        durable[i] = proposed->rom_num;
    return location_result;
}
creature *find_who(char *name)
{
    int i = index_name(name);
    return i >= 0 && contexts[i].connected ? &contexts[i].player : NULL;
}
object *find_obj(creature *player, otag *entry, char *keyword, int number)
{
    (void)player;
    ++lookups;
    while (entry) {
        if ((!strcmp(entry->obj->key[0], keyword) || !strcmp(entry->obj->name, keyword)) && --number == 0)
            return entry->obj;
        entry = entry->next_tag;
    }
    return NULL;
}

int hd_home_read(const char *name, hd_home_record *out)
{
    int i = index_name(name);
    if (read_error || i < 0) return HD_HOME_FAILURE;
    if (!records[i].plot_id) return HD_HOME_NONE;
    *out = records[i];
    return HD_HOME_OK;
}
int hd_home_owner(unsigned plot, char out[HD_HOME_NAME_BYTES])
{
    int i;
    if (read_error || !plot || plot > HD_HOME_PLOT_COUNT) return HD_HOME_FAILURE;
    for (i = 0; i < 3; ++i)
        if (records[i].plot_id == plot) {
            memset(out, 0, HD_HOME_NAME_BYTES);
            strcpy(out, contexts[i].player.name);
            return HD_HOME_OK;
        }
    return HD_HOME_NONE;
}
int hd_home_directory(char out[HD_HOME_PLOT_COUNT][HD_HOME_NAME_BYTES])
{
    int i;
    if (read_error) return HD_HOME_FAILURE;
    memset(out, 0, HD_HOME_PLOT_COUNT * HD_HOME_NAME_BYTES);
    for (i = 0; i < 3; ++i)
        if (records[i].plot_id) strcpy(out[records[i].plot_id - 1], contexts[i].player.name);
    return HD_HOME_OK;
}
int hd_home_vault_list(const hd_home_record *record,
                       hd_home_item out[HD_HOME_STORAGE_NODES], unsigned *total)
{
    if (read_error) return HD_HOME_FAILURE;
    memset(out, 0, HD_HOME_STORAGE_NODES * sizeof *out);
    *total = record->vault_count;
    if (record->vault_count) {
        strcpy(out[0].name, item.name);
        out[0].nodes = 1;
        out[0].weight = item.weight;
    }
    return HD_HOME_OK;
}
int hd_home_travel_ready(const creature *player)
{
    (void)player;
    return receipt_ready ? HD_HOME_OK : HD_HOME_FAILURE;
}

int hd_home_purchase(creature *player, unsigned plot, hd_home_record *out)
{
    int i = index_player(player);
    char owner[HD_HOME_NAME_BYTES];
    CHECK(i >= 0 && player->rom_num == 8500 && player->level >= 5 && player->gold >= HD_HOME_PRICE);
    ++purchases;
    if (records[i].plot_id || hd_home_owner(plot, owner) != HD_HOME_NONE) return HD_HOME_CONFLICT;
    if (mutation_result != HD_HOME_OK && mutation_result != HD_HOME_UNCERTAIN) return mutation_result;
    records[i].plot_id = (uint16_t)plot;
    records[i].revision = 1;
    *out = records[i];
    if (mutation_result == HD_HOME_OK) player->gold -= HD_HOME_PRICE;
    return mutation_result;
}
int hd_home_guest_change(creature *player, uint32_t revision,
                          const char *guest, int allow, hd_home_record *out)
{
    int i = index_player(player), who = index_name(guest);
    unsigned n;
    hd_home_record next;
    CHECK(i >= 0 && records[i].revision == revision);
    ++changes;
    if (mutation_result != HD_HOME_OK) return mutation_result;
    if (who < 0 || who == i) return HD_HOME_FAILURE;
    next = records[i];
    for (n = 0; n < next.guest_count && strcmp(next.guests[n], guest); ++n) { }
    if (allow) {
        if (n < next.guest_count || n == HD_HOME_GUEST_MAX) return HD_HOME_FAILURE;
        strcpy(next.guests[next.guest_count++], guest);
    } else {
        if (n == next.guest_count) return HD_HOME_FAILURE;
        memmove(next.guests[n], next.guests[n + 1], (next.guest_count - n - 1) * HD_HOME_NAME_BYTES);
        memset(next.guests[--next.guest_count], 0, HD_HOME_NAME_BYTES);
    }
    ++next.revision;
    records[i] = next;
    *out = next;
    return HD_HOME_OK;
}
int hd_home_deposit(creature *player, uint32_t revision, object *candidate, hd_home_record *out)
{
    int i = index_player(player);
    CHECK(i >= 0 && records[i].revision == revision && candidate == &item);
    CHECK(player->rom_num == 8500 + records[i].plot_id && player->first_obj == &item_tag);
    ++deposits;
    if (mutation_result != HD_HOME_OK) return mutation_result;
    player->first_obj = NULL;
    item.parent_crt = NULL;
    records[i].vault_count = 1;
    ++records[i].revision;
    *out = records[i];
    return HD_HOME_OK;
}
int hd_home_withdraw(creature *player, uint32_t revision, unsigned slot, hd_home_record *out)
{
    int i = index_player(player);
    CHECK(i >= 0 && records[i].revision == revision && player->rom_num == 8500 + records[i].plot_id);
    ++withdrawals;
    if (mutation_result != HD_HOME_OK) return mutation_result;
    if (slot != 1 || records[i].vault_count != 1 || player->first_obj) return HD_HOME_FAILURE;
    player->first_obj = &item_tag;
    item.parent_crt = player;
    records[i].vault_count = 0;
    ++records[i].revision;
    *out = records[i];
    return HD_HOME_OK;
}

static void setup(void)
{
    static const char *const names[] = {"Owner", "Guest", "Stranger"};
    unsigned i;
    int j;
    for (j = 0; j < PMAX; ++j) hd_home_forget(j);
    if (initialized)
        for (i = 0; i < 3; ++i) {
            CHECK(close(contexts[i].sockets[0]) == 0);
            CHECK(close(contexts[i].sockets[1]) == 0);
        }
    memset(contexts, 0, sizeof contexts);
    memset(Ply, 0, sizeof Ply);
    memset(records, 0, sizeof records);
    memset(output, 0, sizeof output);
    memset(&registry, 0, sizeof registry);
    memset(&start, 0, sizeof start);
    memset(homes, 0, sizeof homes);
    memset(exits, 0, sizeof exits);
    memset(exit_data, 0, sizeof exit_data);
    registry.rom_num = 8500; start.rom_num = 1;
    for (i = 0; i < HD_HOME_PLOT_COUNT; ++i) {
        homes[i].rom_num = (short)(8501 + i);
        F_SET(&homes[i], RNOKIL); F_SET(&homes[i], RNOTEL);
        F_SET(&homes[i], RNOMAG); F_SET(&homes[i], RNOLEA); F_SET(&homes[i], RNDOOR);
        exits[i].ext = &exit_data[i];
        strcpy(exits[i].ext->name, "out"); exits[i].ext->room = 8500;
        homes[i].first_ext = &exits[i];
    }
    for (i = 0; i < 3; ++i) {
        creature *player = &contexts[i].player;
        CHECK(socketpair(AF_UNIX, SOCK_STREAM, 0, contexts[i].sockets) == 0);
        CHECK(contexts[i].sockets[0] < PMAX);
        strcpy(player->name, names[i]);
        player->type = PLAYER; player->class = FIGHTER; player->level = 5;
        player->fd = (short)contexts[i].sockets[0]; player->gold = 123456;
        player->hpcur = player->hpmax = 100; player->mpcur = player->mpmax = 20;
        F_SET(player, PSECOK);
        contexts[i].connected = 1;
        Ply[player->fd].ply = player; Ply[player->fd].io = &contexts[i].io;
        Ply[player->fd].extr = &contexts[i].transient;
        place_player(player, &registry); durable[i] = 8500;
    }
    memset(&item, 0, sizeof item); memset(&item_tag, 0, sizeof item_tag);
    strcpy(item.name, "test stone"); strcpy(item.key[0], "stone");
    item.type = MISC; item.weight = 2; item.parent_crt = OWNER;
    item_tag.obj = &item; OWNER->first_obj = &item_tag;
    purchases = changes = deposits = withdrawals = saves = movements = flushes = disconnected = lookups = 0;
    read_error = registry_missing = start_missing = 0;
    receipt_ready = 1; travel_result = 0;
    mutation_result = HD_HOME_OK; location_result = HD_STORE_OK;
    clock_now = 1800000000;
    initialized = 1;
}

static int call(creature *player, const char *line)
{
    cmd command;
    char text[256];
    CHECK(strlen(line) < sizeof text);
    strcpy(text, line);
    memset(&command, 0, sizeof command);
    snprintf(command.fullstr, sizeof command.fullstr, "%s", line);
    parse(text, &command);
    output[player->fd][0] = 0;
    return hd_home(player, &command);
}
static void contains(creature *player, const char *text)
{
    if (!strstr(output[player->fd], text))
        fprintf(stderr, "Missing %s in %s\n", text, output[player->fd]);
    CHECK(strstr(output[player->fd], text) != NULL);
}
static void owned(void)
{
    setup(); records[0].plot_id = 1; records[0].revision = 1;
}
static void quote(char token[33])
{
    const char *where;
    CHECK(call(OWNER, "hhome buy") == 0);
    contains(OWNER, "HOME PURCHASE PREVIEW: plot 1 for 100,000 gold.");
    where = strstr(output[OWNER->fd], "To confirm: hhome confirm ");
    CHECK(where != NULL);
    memcpy(token, where + strlen("To confirm: hhome confirm "), 32); token[32] = 0;
    CHECK(purchases == 0 && OWNER->gold == 123456 && !records[0].plot_id);
}
static int confirm(const char *token)
{
    char line[80];
    snprintf(line, sizeof line, "hhome confirm %s", token);
    return call(OWNER, line);
}

static void test_purchase(void)
{
    char token[33], line[96];
    unsigned i;
    setup(); quote(token); CHECK(confirm(token) == 0);
    CHECK(purchases == 1 && OWNER->gold == 23456 && records[0].plot_id == 1);
    CHECK(contexts[0].connected && !hd_home_pending_reload(OWNER));
    CHECK(confirm(token) == 0 && purchases == 1); contains(OWNER, "no active");
    for (i = 0; i < 12; ++i) {
        iobuf replacement_io;
        extra replacement_extra;
        setup(); quote(token);
        switch (i) {
        case 0: --OWNER->gold; break;
        case 1: ++OWNER->level; break;
        case 2: OWNER->class = MAGE; break;
        case 3: place_player(OWNER, &start); break;
        case 4: clock_now += 120; break;
        case 5: --clock_now; break;
        case 6: Ply[OWNER->fd].io = &replacement_io; break;
        case 7: Ply[OWNER->fd].extr = &replacement_extra; break;
        case 8: token[0] = token[0] == 'a' ? 'b' : 'a'; break;
        case 9: token[0] = 'A'; break;
        case 10: F_CLR(OWNER, PSECOK); break;
        case 11: OWNER->following = GUEST; break;
        }
        CHECK(confirm(token) == 0 && purchases == 0 && !records[0].plot_id);
        CHECK(confirm(token) == 0 && purchases == 0); contains(OWNER, "no active");
    }
    setup(); quote(token); CHECK(call(OWNER, "hhome cancel") == 0);
    CHECK(confirm(token) == 0 && purchases == 0);
    setup(); quote(token);
    snprintf(line, sizeof line, "hhome confirm %s extra", token);
    CHECK(call(OWNER, line) == 0); CHECK(confirm(token) == 0 && purchases == 0);
    setup(); OWNER->level = 4; CHECK(call(OWNER, "hhome buy") == 0); contains(OWNER, "level 5");
    setup(); OWNER->gold = 99999; CHECK(call(OWNER, "hhome buy") == 0); contains(OWNER, "need 100,000");
    setup(); read_error = 1; CHECK(call(OWNER, "hhome buy") == 0); contains(OWNER, "could not be verified");
    setup(); quote(token); records[1].plot_id = 1; records[1].revision = 1;
    CHECK(confirm(token) == DISCONNECT && purchases == 1 && OWNER->gold == 123456);
    CHECK(hd_home_pending_reload(OWNER) && hd_home_blocks_save("Owner"));
    setup(); quote(token); clock_now += 119; CHECK(confirm(token) == 0 && purchases == 1);
}

static void test_identity(void)
{
    char token[33];
    int rebound[2], fd;
    creature substitute;
    setup(); quote(token); fd = OWNER->fd;
    CHECK(socketpair(AF_UNIX, SOCK_STREAM, 0, rebound) == 0);
    CHECK(dup2(rebound[0], fd) == fd); CHECK(close(rebound[0]) == 0);
    CHECK(confirm(token) == 0 && purchases == 0); CHECK(close(rebound[1]) == 0);
    setup(); quote(token); substitute = *OWNER; Ply[OWNER->fd].ply = &substitute;
    CHECK(confirm(token) == 0 && purchases == 0);
    setup(); quote(token); strcpy(OWNER->name, "Changed");
    CHECK(confirm(token) == 0 && purchases == 0);
}

static void test_access(void)
{
    room *destination;
    owned();
    CHECK(hd_home_enter_allowed(OWNER, 8501));
    CHECK(!hd_home_enter_allowed(GUEST, 8501));
    CHECK(!hd_home_precommit_allowed(OWNER, &homes[0]));
    CHECK(!hd_home_native_route(OWNER, 8501));
    CHECK(!hd_home_view_allowed(OWNER, &homes[0]));
    CHECK(call(OWNER, "hhome allow gUeSt") == 0 && changes == 1);
    CHECK(records[0].guest_count == 1 && !strcmp(records[0].guests[0], "Guest"));
    CHECK(call(GUEST, "hhome enter Owner") == 0 && GUEST->parent_rom == &homes[0] && durable[1] == 8501);
    CHECK(hd_home_view_allowed(GUEST, &homes[0]));
    CHECK(!hd_home_view_allowed(STRANGER, &homes[0]));
    CHECK(call(GUEST, "hhome storage") == 0); contains(GUEST, "do not own a home");
    CHECK(call(GUEST, "hhome store stone") == 0 && deposits == 0);
    CHECK(call(OWNER, "hhome revoke Guest") == 0);
    CHECK(!records[0].guest_count && GUEST->parent_rom == &registry && durable[1] == 8500);
    CHECK(!disconnected && contexts[1].connected && !hd_home_pending_reload(GUEST));
    contains(GUEST, "no longer have access");
    CHECK(call(GUEST, "hhome enter Owner") == 0 && GUEST->parent_rom == &registry);
    receipt_ready = 0; CHECK(call(OWNER, "hhome enter") == 0);
    contains(OWNER, "Dismount and dismiss"); CHECK(OWNER->parent_rom == &registry);
    receipt_ready = 1; OWNER->level = 1;
    CHECK(call(OWNER, "home enter") == 0 && OWNER->parent_rom == &homes[0]);
    CHECK(call(OWNER, "hhome leave") == 0 && OWNER->parent_rom == &registry);
    unlink_player(OWNER); OWNER->rom_num = 8501; durable[0] = 8501;
    F_CLR(OWNER, PSECOK); destination = &homes[0];
    CHECK(hd_home_prepare_login(OWNER, &destination) && destination == &homes[0]);
    add_ply_rom(OWNER, destination); CHECK(OWNER->parent_rom == &homes[0] && saves == 0);
    unlink_player(GUEST); GUEST->rom_num = 8501; durable[1] = 8501;
    destination = &homes[0]; CHECK(hd_home_prepare_login(GUEST, &destination));
    CHECK(destination == &registry && GUEST->rom_num == 8500 && durable[1] == 8500 && saves == 1);
    add_ply_rom(GUEST, destination); CHECK(GUEST->parent_rom == &registry);
    unlink_player(OWNER); OWNER->rom_num = 8501;
    add_ply_rom(OWNER, &homes[0]);
    CHECK(OWNER->parent_rom == &registry && durable[0] == 8500 && saves == 2);
}

static void test_afflictions(void)
{
    const int flags[] = {PPOISN, PDISEA};
    unsigned i;
    for (i = 0; i < sizeof flags / sizeof flags[0]; ++i) {
        room *destination;
        owned(); F_SET(OWNER, flags[i]);
        CHECK(!hd_home_enter_allowed(OWNER, 8501));
        CHECK(call(OWNER, "hhome enter") == 0);
        contains(OWNER, "Recover from poison or disease before entering a home.");
        CHECK(!movements && !saves && OWNER->parent_rom == &registry && durable[0] == 8500);
        CHECK(F_ISSET(OWNER, flags[i]) && !hd_home_pending_reload(OWNER));
        F_CLR(OWNER, flags[i]); CHECK(call(OWNER, "hhome enter") == 0);
        F_SET(OWNER, flags[i]); CHECK(call(OWNER, "hhome leave") == 0);
        CHECK(OWNER->parent_rom == &registry && F_ISSET(OWNER, flags[i]) && !hd_home_pending_reload(OWNER));
        owned(); unlink_player(OWNER); OWNER->rom_num = durable[0] = 8501;
        records[0].vault_count = 1;
        F_CLR(OWNER, PSECOK); F_SET(OWNER, flags[i]); destination = &homes[0];
        CHECK(hd_home_prepare_login(OWNER, &destination));
        CHECK(destination == &registry && OWNER->rom_num == 8500 && durable[0] == 8500);
        CHECK(saves == 1 && !movements && F_ISSET(OWNER, flags[i]));
        CHECK(records[0].plot_id == 1 && records[0].vault_count == 1 && !hd_home_pending_reload(OWNER));
        add_ply_rom(OWNER, destination); CHECK(OWNER->parent_rom == &registry);
    }
}

static void test_storage(void)
{
    const char *const malformed[] = {
        "hhome take 0", "hhome take -1", "hhome take 21", "hhome take 1x",
        "hhome take 99999999999999999999999999999999", "hhome take the 1",
        "hhome store stone 0", "hhome store stone -1", "hhome store stone 257",
        "hhome store stone 1 extra", "hhome store the stone", "hhome store stone\033"
    };
    unsigned i;
    owned(); CHECK(call(OWNER, "hhome storage") == 0); contains(OWNER, "0/20");
    CHECK(call(OWNER, "hhome store stone") == 0 && !deposits);
    CHECK(call(OWNER, "hhome enter") == 0);
    for (i = 0; i < sizeof malformed / sizeof malformed[0]; ++i)
        CHECK(call(OWNER, malformed[i]) == 0 && !deposits && !withdrawals);
    CHECK(call(OWNER, "hhome store STONE 1") == 0 && deposits == 1 && OWNER->first_obj == NULL);
    CHECK(records[0].vault_count == 1 && contexts[0].connected && !hd_home_pending_reload(OWNER));
    CHECK(call(OWNER, "hhome storage") == 0); contains(OWNER, "Slot 1: test stone");
    CHECK(call(OWNER, "hhome take 1") == 0 && withdrawals == 1 && OWNER->first_obj == &item_tag);
    CHECK(!records[0].vault_count && contexts[0].connected && !hd_home_pending_reload(OWNER));
    item_tag.next_tag = &item_tag; lookups = 0;
    CHECK(call(OWNER, "hhome store stone") == 0 && !lookups && deposits == 1);
    contains(OWNER, "could not be verified"); item_tag.next_tag = NULL;
    memset(item.name, 'a', sizeof item.name);
    CHECK(call(OWNER, "hhome store stone") == 0 && !lookups && deposits == 1);
    strcpy(item.name, "test stone"); memset(item.key[1], 'b', sizeof item.key[1]);
    CHECK(call(OWNER, "hhome store stone") == 0 && !lookups && deposits == 1);
}

static void test_failures(void)
{
    const int results[] = {HD_HOME_FAILURE, HD_HOME_UNCERTAIN, HD_HOME_CONFLICT};
    unsigned i;
    room *destination;
    for (i = 0; i < sizeof results / sizeof results[0]; ++i) {
        owned(); CHECK(call(OWNER, "hhome enter") == 0);
        mutation_result = results[i];
        CHECK(call(OWNER, "hhome store stone") == (i ? DISCONNECT : 0));
        CHECK(OWNER->first_obj == &item_tag && !records[0].vault_count);
        CHECK(hd_home_pending_reload(OWNER) == (i != 0));
        CHECK(hd_home_blocks_save("Owner") == (i != 0));
        CHECK(!hd_home_blocks_save("Guest"));
        if (i) {
            CHECK(hd_home_command_guard(OWNER, 244, "hhome") == DISCONNECT);
            CHECK(call(OWNER, "hhome cancel") == DISCONNECT && flushes > 0);
            hd_home_forget(OWNER->fd);
            CHECK(!hd_home_pending_reload(OWNER) && !hd_home_blocks_save("Owner"));
        } else CHECK(contexts[0].connected);
    }
    owned(); travel_result = -1;
    CHECK(call(OWNER, "hhome enter") == DISCONNECT);
    CHECK(hd_home_pending_reload(OWNER) && OWNER->parent_rom == &registry && durable[0] == 8500 && !movements);
    owned(); CHECK(call(OWNER, "hhome allow Guest") == 0);
    CHECK(call(GUEST, "hhome enter Owner") == 0); travel_result = -1;
    CHECK(call(OWNER, "hhome revoke Guest") == 0);
    CHECK(!records[0].guest_count && !contexts[1].connected && disconnected == 1);
    CHECK(hd_home_pending_reload(GUEST) && !hd_home_pending_reload(OWNER));
    owned(); unlink_player(GUEST); GUEST->rom_num = 8501;
    destination = &homes[0]; location_result = HD_STORE_UNCERTAIN;
    CHECK(!hd_home_prepare_login(GUEST, &destination) && hd_home_pending_reload(GUEST));
    CHECK(!movements && GUEST->rom_num == 8501 && durable[1] == 8500);
    owned(); registry_missing = 1; unlink_player(GUEST); GUEST->rom_num = 8501;
    destination = &homes[0]; CHECK(hd_home_prepare_login(GUEST, &destination));
    CHECK(destination == &start && durable[1] == 1);
    owned(); registry_missing = start_missing = 1;
    unlink_player(GUEST); GUEST->rom_num = 8501; destination = &homes[0];
    CHECK(!hd_home_prepare_login(GUEST, &destination) && hd_home_pending_reload(GUEST));
    CHECK(!saves && !movements);
}

static void test_command_guards(void)
{
    const int blocked[] = {5, 7, 9, 10, 12, 13, 18, 19, 21, 22, 23, 26, 31, 46, 104, 105, 137, 243};
    const char *const unsafe_social[] = {"mount", "stable", "retrieve", "raise", "sing", "defecate", "unknown"};
    unsigned i;
    owned(); CHECK(call(OWNER, "hhome enter") == 0);
    for (i = 0; i < sizeof blocked / sizeof blocked[0]; ++i)
        CHECK(hd_home_command_guard(OWNER, blocked[i], "probe") == HD_HOME_COMMAND_BLOCKED);
    for (i = 0; i < sizeof unsafe_social / sizeof unsafe_social[0]; ++i)
        CHECK(hd_home_command_guard(OWNER, 100, unsafe_social[i]) == HD_HOME_COMMAND_BLOCKED);
    CHECK(hd_home_command_guard(OWNER, 100, "smile") == 0);
    CHECK(hd_home_command_guard(OWNER, 100, "rest") == 0);
    CHECK(hd_home_command_guard(OWNER, 100, NULL) == HD_HOME_COMMAND_BLOCKED);
    CHECK(hd_home_command_guard(OWNER, 244, "hhome") == 0);
    CHECK(hd_home_command_guard(OWNER, 1, "out") == 0);
    homes[0].traffic = 1;
    CHECK(hd_home_command_guard(OWNER, 3, "look") == HD_HOME_COMMAND_BLOCKED);
    CHECK(OWNER->parent_rom == &registry && durable[0] == 8500 && !hd_home_pending_reload(OWNER));
    CHECK(hd_home_command_guard(OWNER, 104, "*add") == HD_HOME_COMMAND_BLOCKED);
    CHECK(hd_home_command_guard(OWNER, 244, "hhome") == 0);
}

static void test_templates(void)
{
    unsigned i;
    ctag monster;
    xtag extra_exit;
    for (i = 0; i < 23; ++i) {
        room *destination;
        owned(); memset(&monster, 0, sizeof monster); memset(&extra_exit, 0, sizeof extra_exit);
        switch (i) {
        case 0: F_CLR(&homes[0], RNOKIL); break;
        case 1: F_CLR(&homes[0], RNOTEL); break;
        case 2: F_CLR(&homes[0], RNOMAG); break;
        case 3: F_CLR(&homes[0], RNOLEA); break;
        case 4: F_CLR(&homes[0], RNDOOR); break;
        case 5: homes[0].trap = 1; break;
        case 6: homes[0].special = 1; break;
        case 7: homes[0].random[9] = 1; break;
        case 8: homes[0].perm_obj[9].misc = 1; break;
        case 9: homes[0].perm_mon[9].misc = 1; break;
        case 10: exits[0].ext->room = 1; break;
        case 11: exits[0].next_tag = &extra_exit; break;
        case 12: exits[0].ext->flags[0] = 1; break;
        case 13: F_SET(&homes[0], RDARKR); break;
        case 14: homes[0].lolevel = 1; break;
        case 15: homes[0].hilevel = 60; break;
        case 16: exits[0].ext->ltime.interval = 1; break;
        case 17: exits[0].ext->ltime.ltime = 1; break;
        case 18: exits[0].ext->ltime.misc = 1; break;
        case 19: homes[0].flags[sizeof homes[0].flags - 1] = (char)0x80; break;
        case 20: homes[0].first_obj = &item_tag; break;
        case 21: homes[0].first_mon = &monster; break;
        case 22: homes[0].trapexit = 1; break;
        }
        CHECK(call(OWNER, "hhome enter") == 0 && OWNER->parent_rom == &registry && !movements && !saves);
        contains(OWNER, "could not be safely loaded");
        unlink_player(OWNER); OWNER->rom_num = 8501; destination = &homes[0];
        CHECK(hd_home_prepare_login(OWNER, &destination));
        CHECK(destination == &registry && durable[0] == 8500 && saves == 1);
    }
}
#ifdef HD_CLAN_HALLS
static void test_clan_halls(void)
{
    int i;
    room *destination;
    setup();
    memset(&guild_registry, 0, sizeof guild_registry);
    guild_registry.rom_num = HD_CLAN_HALL_REGISTRY;
    memset(hall, 0, sizeof hall);
    memset(hall_exits, 0, sizeof hall_exits);
    memset(hall_exit_data, 0, sizeof hall_exit_data);
    for (i = 0; i < HD_CLAN_HALL_WINGS; i++) {
        hall[i].rom_num = HD_CLAN_HALL_FIRST + i;
        F_SET(&hall[i], RNOKIL); F_SET(&hall[i], RNOTEL);
        F_SET(&hall[i], RNOMAG); F_SET(&hall[i], RNOLEA); F_SET(&hall[i], RNDOOR);
        hall[i].first_ext = &hall_exits[i]; hall_exits[i].ext = &hall_exit_data[i];
        strcpy(hall_exit_data[i].name, "out");
        hall_exit_data[i].room = HD_CLAN_HALL_REGISTRY;
    }
    unlink_player(OWNER); place_player(OWNER, &guild_registry);
    hall_access = 1;
    CHECK(hd_clan_hall_plot_ready(1) && !hd_clan_hall_plot_ready(2));
    CHECK(!hd_home_native_route(OWNER, hall[0].rom_num));
    CHECK(!hd_home_precommit_allowed(OWNER, &hall[0]));
    CHECK(hd_clan_hall_move(OWNER, hall[1].rom_num) == 0 && OWNER->parent_rom == &guild_registry);
    CHECK(hd_clan_hall_move(OWNER, hall[0].rom_num) == 0 && OWNER->parent_rom == &hall[0]);
    CHECK(!hd_clan_hall_plot_ready(1));
    CHECK(hd_home_view_allowed(OWNER, &hall[0]) && !hd_home_view_allowed(GUEST, &hall[0]));
    CHECK(hd_clan_hall_move(OWNER, hall[2].rom_num) == 0 && OWNER->parent_rom == &hall[2]);
    CHECK(durable[0] == hall[2].rom_num);
    CHECK(hd_home_command_guard(OWNER, 244, "hhome") == HD_HOME_COMMAND_BLOCKED);
    hall_access = 0;
    CHECK(hd_clan_hall_recheck(OWNER) == HD_HOME_COMMAND_BLOCKED);
    CHECK(OWNER->parent_rom == &guild_registry && durable[0] == guild_registry.rom_num);
    unlink_player(OWNER); OWNER->rom_num = hall[2].rom_num; destination = &hall[2];
    CHECK(hd_home_prepare_login(OWNER, &destination));
    CHECK(destination == &guild_registry && durable[0] == guild_registry.rom_num);
}
#endif

#endif

int main(void)
{
    CHECK(!hd_home_is_room(8500) && hd_home_is_room(8501));
    CHECK(hd_home_is_room(8564) && !hd_home_is_room(8565));
    CHECK(hd_home_build_reserved(8500) && hd_home_build_reserved(8564));
    CHECK(!hd_home_build_reserved(8499) && !hd_home_build_reserved(8565));
    CHECK(hd_home_exit_reserved(2034, "residences", 1));
    CHECK(!hd_home_exit_reserved(2034, "north", 2000));
    CHECK(hd_home_exit_reserved(2000, "north", 8501));
    CHECK(hd_home_exit_reserved(8500, "out", 2034));
    CHECK(!hd_home_exit_reserved(2000, NULL, 2001));
#ifdef HD_HOME_NATIVE
    test_purchase(); test_identity(); test_access(); test_afflictions();
    test_storage(); test_failures(); test_command_guards(); test_templates();
#ifdef HD_CLAN_HALLS
    test_clan_halls();
#endif
    {
        int i;
        for (i = 0; i < 3; ++i) {
            CHECK(close(contexts[i].sockets[0]) == 0);
            CHECK(close(contexts[i].sockets[1]) == 0);
        }
    }
    printf("%u native home runtime checks passed.\n", checks);
#else
    {
        creature player;
        room home, ordinary;
        cmd command;
        memset(&player, 0, sizeof player); memset(&home, 0, sizeof home);
        memset(&ordinary, 0, sizeof ordinary); memset(&command, 0, sizeof command);
        player.type = PLAYER; player.fd = 1; home.rom_num = 8501; ordinary.rom_num = 1;
        CHECK(hd_home(&player, &command) == 0);
        CHECK(strstr(output[1], "unavailable") != NULL);
        CHECK(!hd_home_enter_allowed(&player, 8501));
        CHECK(!hd_home_view_allowed(&player, &home));
        CHECK(hd_home_resolve_entry(&player, &home) == NULL);
        CHECK(hd_home_resolve_entry(&player, &ordinary) == &ordinary);
        CHECK(!hd_home_pending_reload(&player) && !hd_home_blocks_save("Owner"));
    }
    printf("%u portable home runtime checks passed.\n", checks);
#endif
    return 0;
}
