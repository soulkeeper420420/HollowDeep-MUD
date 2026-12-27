/* Link the real native_bridge against the real mstruct/mtype declarations;
 * synthetic authenticated slots only; no native world/saves/files or sockets. */
#include "mstruct.h"
#include "native_bridge.h"
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>

/* Match mextern.h's actual table symbol in a separate translation unit. */
int Tablesize = PMAX;
struct {
    creature *ply;
    iobuf *io;
    extra *extr;
} Ply[PMAX];

static creature players[5];
static room rooms[5];
static iobuf ios[5];
static extra extras[5];
static int staff_ok[5];
static char message[4096];
static int expected_fd, output_fault;
static unsigned int checks;
#define CHECK(x) do { ++checks; if (!(x)) { fprintf(stderr, "FAILED %d: %s\n", __LINE__, #x); return 1; } } while (0)
int hd_staff_party_finder_eligible(creature *p)
{
    return p->fd >= 0 && p->fd < 5 ? staff_ok[p->fd] : 0;
}
void print(int fd, const char *format, ...)
{
    va_list ap;
    size_t used = strlen(message);
    if (fd != expected_fd || strcmp(format, "%s")) output_fault = 1;
    va_start(ap, format);
    vsnprintf(message + used, sizeof(message) - used, format, ap);
    va_end(ap);
}
static void attach(int slot, const char *name, int level)
{
    creature *p = &players[slot];
    memset(p, 0, sizeof(*p));
    strcpy(p->name, name);
    p->type = PLAYER;
    p->fd = (short)slot;
    p->hpcur = 10;
    p->level = (char)level;
    p->parent_rom = &rooms[slot];
    Ply[slot].ply = p;
    Ply[slot].io = &ios[slot];
    Ply[slot].extr = &extras[slot];
    ios[slot].commands = 0;
    staff_ok[slot] = 1;
    hd_finder_native_login(slot);
}
static int run(int slot, const char *line)
{
    cmd c;
    memset(&c, 0, sizeof(c));
    if (strlen(line) >= sizeof(c.fullstr)) abort();
    strcpy(c.fullstr, line);
    message[0] = 0;
    expected_fd = slot;
    return hd_finder_native_command(&players[slot], &c);
}
static int has(const char *s) { return strstr(message, s) != NULL; }

int main(void)
{
    attach(0, "Viewer", 4);
    attach(1, "Arden", 8);
    attach(2, "Briar", 6);
    CHECK(!run(0, "hparty"));
    CHECK(!run(0, "group"));
    CHECK(run(0, "hparty finder") && has("15 minutes"));
    CHECK(run(1, "hparty offer bounty oceancrest") && has("active for 15"));
    CHECK(run(0, "hparty find") && has("Arden") && has("oceancrest"));
    F_SET(&players[1], PINVIS);
    CHECK(run(0, "hparty find") && !has("Arden") && has("No active listings"));
    F_CLR(&players[1], PINVIS);
    CHECK(run(1, "hparty offer bounty oceancrest") && has("active for 15"));
    F_SET(&players[1], PDMINV);
    hd_finder_native_withdraw(&players[1]);
    F_CLR(&players[1], PDMINV);
    CHECK(run(0, "hparty find") && !has("Arden"));
    CHECK(run(1, "hparty offer hunt any") && has("active for 15"));
    F_SET(&players[1], PINVIS);
    hd_finder_native_observe();
    F_CLR(&players[1], PINVIS);
    CHECK(run(0, "hparty find") && !has("Arden"));
    CHECK(run(1, "hparty offer hunt any") && has("active for 15"));
    staff_ok[1] = 0;
    hd_finder_native_withdraw_name("Arden");
    staff_ok[1] = 1;
    CHECK(run(0, "hparty find") && !has("Arden"));
    staff_ok[1] = 0;
    CHECK(run(1, "hparty offer hunt any") && has("eligible"));
    staff_ok[1] = 1;
    CHECK(run(1, "hparty offer hunt any") && has("active for 15"));
    players[1].hpcur = 0;
    hd_finder_native_withdraw(&players[1]);
    players[1].hpcur = 10;
    CHECK(run(0, "hparty find") && !has("Arden"));
    players[1].class = CARETAKER;
    CHECK(run(1, "hparty offer hunt any") && has("eligible"));
    players[1].class = 0;
    players[1].parent_rom = NULL;
    CHECK(run(1, "hparty offer hunt any") && has("eligible"));
    players[1].parent_rom = &rooms[1];
    CHECK(run(1, "hparty offer hunt any") && has("active for 15"));
    F_SET(&players[0], PBLIND);
    CHECK(run(0, "hparty find") && has("eligible") && !has("Arden"));
    F_CLR(&players[0], PBLIND);
    CHECK(run(0, "hparty find") && has("Arden"));
    hd_finder_native_logout(1);
    CHECK(run(0, "hparty find") && !has("Arden"));
    attach(1, "Arden", 8);
    CHECK(run(1, "hparty find") && !has("Arden"));
    CHECK(run(1, "hparty offer hunt any") && has("active for 15"));
    attach(3, "Arden", 8); /* same character reauthenticated on new FD */
    CHECK(run(0, "hparty find") && !has("Arden"));
    CHECK(run(1, "hparty offer hunt any") && has("eligible"));
    CHECK(run(3, "hparty offer hunt any") && has("active for 15"));
    ios[3].commands = -1;
    CHECK(run(0, "hparty find") && !has("Arden"));
    CHECK(!run(3, "hparty offer hunt any"));
    attach(3, "Doran", 4);
    CHECK(run(3, "hparty offer explore kista") && has("active for 15"));
    CHECK(run(0, "hparty find explore") && has("Doran") && !has("Arden"));
    Tablesize = PMAX + 1;
    CHECK(!run(0, "hparty find"));
    Tablesize = PMAX;
    CHECK(run(0, "hparty find") && has("Doran"));
    Ply[3].ply = NULL;
    CHECK(run(0, "hparty find") && !has("Doran"));
    CHECK(!output_fault);
    printf("Native Finder bridge: %u checks passed\n", checks);
    return 0;
}
