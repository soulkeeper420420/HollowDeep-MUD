#include "adapter.h"
#include <string.h>

void hd_finder_adapter_init(struct hd_finder_adapter *a, hd_finder_read_slot read_slot, void *ctx)
{
    memset(a, 0, sizeof(*a));
    a->read_slot = read_slot;
    a->native_ctx = ctx;
    hd_finder_init(&a->board);
}

void hd_finder_adapter_withdraw(struct hd_finder_adapter *a, unsigned int slot)
{
    if (slot < HD_FINDER_SESSIONS) hd_finder_depart(&a->board, a->slots[slot].generation);
}

void hd_finder_adapter_logout(struct hd_finder_adapter *a, unsigned int slot)
{
    if (slot >= HD_FINDER_SESSIONS) return;
    hd_finder_adapter_withdraw(a, slot);
    memset(&a->slots[slot], 0, sizeof(a->slots[slot]));
}

int hd_finder_adapter_login(struct hd_finder_adapter *a, unsigned int slot, const char *name, size_t bound)
{
    size_t n = 0, i;
    if (slot >= HD_FINDER_SESSIONS) return 0;
    hd_finder_adapter_logout(a, slot);
    if (!name || !bound || a->sequence == UINT64_MAX) return 0;
    while (n < bound && n < HD_FINDER_NAME_BYTES && name[n]) ++n;
    if (n < 3 || n == bound || n == HD_FINDER_NAME_BYTES || name[0] < 'A' || name[0] > 'Z') return 0;
    for (i = 1; i < n; ++i) if (name[i] < 'a' || name[i] > 'z') return 0;
    /* A character displaced by authenticated reconnect cannot retain a listing. */
    for (i = 0; i < HD_FINDER_SESSIONS; ++i)
        if (a->slots[i].generation && strcmp(a->slots[i].name, name) == 0)
            hd_finder_adapter_logout(a, (unsigned int)i);
    memcpy(a->slots[slot].name, name, n + 1U);
    a->slots[slot].generation = ++a->sequence;
    return 1;
}

static int snapshot(struct hd_finder_adapter *a, unsigned int slot, struct hd_finder_player *p)
{
    struct hd_finder_session *s = &a->slots[slot];
    memset(p, 0, sizeof(*p));
    if (!s->generation || !a->read_slot || a->read_slot(a->native_ctx, slot, s->name, &p->level, &p->eligible) != 1) return 0;
    memcpy(p->name, s->name, sizeof(p->name));
    p->session = s->generation;
    return 1;
}

static int lookup(void *ctx, const char *name, struct hd_finder_player *p)
{
    struct hd_finder_adapter *a = ctx;
    unsigned int i;
    for (i = 0; i < HD_FINDER_SESSIONS; ++i)
        if (a->slots[i].generation && strcmp(a->slots[i].name, name) == 0)
            return snapshot(a, i, p);
    return 0;
}

int hd_finder_adapter_command(struct hd_finder_adapter *a, unsigned int slot, const char *command,
                              size_t bound, uint64_t now, hd_finder_output out, void *ctx)
{
    struct hd_finder_player p;
    memset(&p, 0, sizeof(p));
    if (slot < HD_FINDER_SESSIONS) (void)snapshot(a, slot, &p);
    return hd_finder_command(&a->board, &p, command, bound, now, lookup, a, out, ctx);
}
