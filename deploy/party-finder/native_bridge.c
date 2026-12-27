/* Native connection adapter. Built only by the separate staging transform. */
#include "mstruct.h"
#include "mextern.h"
#include "native_bridge.h"
#include "adapter.h"
#include <time.h>
#include <string.h>
#include <stdio.h>

static struct hd_finder_adapter finder;
static int initialized;

/* Reject an unsupported connection-table layout entirely, not just high FDs. */
static int valid_slot(int fd)
{
    return Tablesize > 0 && Tablesize <= PMAX && Tablesize <= (int)HD_FINDER_SESSIONS &&
           fd >= 0 && fd < Tablesize;
}

static creature *authenticated(int fd)
{
    creature *p;
    if (!valid_slot(fd) || !Ply[fd].io || !Ply[fd].extr || Ply[fd].io->commands < 0)
        return NULL;
    p = Ply[fd].ply;
    return p && p->type == PLAYER && p->fd == fd ? p : NULL;
}

static int public_body(const creature *p)
{
    return p && p->class >= 0 && p->class < CARETAKER && p->hpcur > 0 &&
           p->parent_rom && p->level > 0 && !F_ISSET(p, PINVIS) && !F_ISSET(p, PDMINV);
}

static int read_slot(void *ctx, unsigned int slot, const char *name, unsigned int *level, int *eligible)
{
    creature *p;
    size_t length;
    (void)ctx;
    *eligible = 0;
    *level = 0;
    if (slot >= HD_FINDER_SESSIONS || !(p = authenticated((int)slot))) return 0;
    length = strnlen(p->name, sizeof(p->name));
    if (length >= HD_FINDER_NAME_BYTES || strcmp(p->name, name)) return 0;
    if (p->level > 0) *level = (unsigned int)p->level;
    /* Strictly public WHO intersection: neither magic nor DM invisibility,
     * no staff class or staff role, no death, no mute, and loaded into world. */
    if (public_body(p) && hd_staff_party_finder_eligible(p) == 1)
        *eligible = 1;
    return 1;
}

#include "native_ready.inc"
#include "native_event.inc"
#include "native_huntplan.inc"

static void init_once(void)
{
    if (!initialized) {
        hd_finder_adapter_init(&finder, read_slot, NULL);
        initialized = 1;
    }
}

void hd_finder_native_login(int fd)
{
    creature *p;
    init_once();
    if (!valid_slot(fd)) return;
    ready_withdraw(fd); event_withdraw(fd);
    hd_finder_adapter_logout(&finder, (unsigned int)fd);
    if ((p = authenticated(fd)))
        (void)hd_finder_adapter_login(&finder, (unsigned int)fd, p->name, sizeof(p->name));
}

void hd_finder_native_logout(int fd)
{
    /* Teardown must retire the registered generation even if Tablesize or
     * the native identity changed or the connection just became invalid. */
    if (initialized && fd >= 0 && fd < (int)HD_FINDER_SESSIONS) {
        ready_withdraw(fd); event_withdraw(fd);
        hd_finder_adapter_logout(&finder, (unsigned int)fd);
    }
}

void hd_finder_native_withdraw(creature *p)
{
    if (initialized && p && authenticated(p->fd) == p) {
        ready_withdraw(p->fd); event_withdraw(p->fd);
        hd_finder_adapter_withdraw(&finder, (unsigned int)p->fd);
    }
}

/* Successful mute or role changes may refer to an offline or hidden name.
 * Compare against registered canonical names, not arbitrary caller slots. */
void hd_finder_native_withdraw_name(const char *name)
{
    unsigned int i;
    if (!initialized || !name || !*name) return;
    for (i = 0; i < HD_FINDER_SESSIONS; ++i)
        if (finder.slots[i].generation && !strcmp(finder.slots[i].name, name)) {
            ready_withdraw((int)i); event_withdraw((int)i);
            hd_finder_adapter_withdraw(&finder, i);
        }
}

void hd_finder_native_observe(void)
{
    unsigned int i, slot;
    if (!initialized) return;
    ready_observe(); event_observe();
    for (i = 0; i < HD_FINDER_CAPACITY; ++i) {
        const struct hd_finder_offer *offer = &finder.board.offers[i];
        creature *p = NULL;
        if (!offer->session) continue;
        for (slot = 0; slot < HD_FINDER_SESSIONS; ++slot)
            if (finder.slots[slot].generation == offer->session) {
                p = authenticated((int)slot);
                break;
            }
        if (!public_body(p) || strnlen(p->name, sizeof(p->name)) >= HD_FINDER_NAME_BYTES ||
            strcmp(p->name, offer->name))
            memset(&finder.board.offers[i], 0, sizeof(finder.board.offers[i]));
    }
}

static void output(void *ctx, const char *text)
{
    int fd = *(const int *)ctx;
    print(fd, "%s", text, 0, 0, 0, 0, 0);
}

int hd_finder_native_command(creature *p, cmd *command)
{
    int fd;
    unsigned int slot;
    uint64_t now = 0;
    struct timespec clock;
    if (!p || !command || authenticated(p->fd) != p) return 0;
    init_once();
    if (ready_command(p, command->fullstr, sizeof(command->fullstr))) return 1;
    if (event_command(p, command->fullstr, sizeof(command->fullstr))) return 1;
    if (huntplan_command(p, command->fullstr, sizeof(command->fullstr))) return 1;
    fd = p->fd;
    slot = (unsigned int)fd;
    /* No wall-clock fallback: deny finder commands, while preserving ordinary
     * hparty behavior. WHO itself refuses blind viewers. */
    if (F_ISSET(p, PBLIND) || clock_gettime(CLOCK_MONOTONIC, &clock) != 0 || clock.tv_sec < 0)
        slot = HD_FINDER_SESSIONS;
    else
        now = (uint64_t)clock.tv_sec;
    return hd_finder_adapter_command(&finder, slot, command->fullstr,
                                     sizeof(command->fullstr), now, output, &fd);
}
