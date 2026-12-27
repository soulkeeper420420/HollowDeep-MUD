/* HollowDeep Party Finder: transient, opt-in, no player/world writes. */
#include "finder.h"
#include <stdio.h>
#include <string.h>

static const char *const activities[] = {"all", "hunt", "quest", "bounty", "elite", "explore", "training"};
static const char *const regions[] = {"any", "oceancrest", "brownhaven", "kista"};
#define COUNT(a) (sizeof(a) / sizeof((a)[0]))
#define WORD_BYTES 24U
#define WORD_COUNT 5U

void hd_finder_init(struct hd_finder_board *b)
{
    memset(b, 0, sizeof(*b));
}

void hd_finder_depart(struct hd_finder_board *b, uint64_t session)
{
    size_t i;
    if (!session) return;
    for (i = 0; i < HD_FINDER_CAPACITY; ++i)
        if (b->offers[i].session == session) memset(&b->offers[i], 0, sizeof(b->offers[i]));
}

static int valid_name(const char name[HD_FINDER_NAME_BYTES])
{
    size_t i;
    if (name[0] < 'A' || name[0] > 'Z') return 0;
    for (i = 1; i < HD_FINDER_NAME_BYTES; ++i) {
        if (!name[i]) return i >= 3;
        if (name[i] < 'a' || name[i] > 'z') return 0;
    }
    return 0;
}

static int eligible(const struct hd_finder_player *p)
{
    return p && p->eligible == 1 && p->session && p->level > 0 && p->level <= 32767U && valid_name(p->name);
}

static int current(const char *name, uint64_t session, hd_finder_lookup lookup,
                   void *ctx, struct hd_finder_player *p)
{
    memset(p, 0, sizeof(*p));
    return lookup && lookup(ctx, name, p) == 1 && eligible(p) &&
           p->session == session && strcmp(p->name, name) == 0;
}

static void sweep(struct hd_finder_board *b, uint64_t now, hd_finder_lookup lookup, void *ctx)
{
    size_t i;
    struct hd_finder_player p;
    /* Fail closed if a misconfigured clock goes backward. Never extend offers. */
    if (b->initialized && now < b->clock) hd_finder_init(b);
    b->clock = now;
    b->initialized = 1;
    for (i = 0; i < HD_FINDER_CAPACITY; ++i) {
        struct hd_finder_offer *o = &b->offers[i];
        if (o->session && (now < o->posted || now - o->posted >= HD_FINDER_LIFETIME ||
            !current(o->name, o->session, lookup, ctx, &p))) memset(o, 0, sizeof(*o));
    }
}

static int choice(const char *s, const char *const *options, size_t n)
{
    size_t i;
    for (i = 0; i < n; ++i) if (strcmp(s, options[i]) == 0) return (int)i;
    return -1;
}

static void usage(hd_finder_output out, void *ctx)
{
    out(ctx, "Party Finder | Your listing lasts 15 minutes and ends on disconnect.\n");
    out(ctx, "  hparty offer <hunt|quest|bounty|elite|explore|training> <any|oceancrest|brownhaven|kista>\n");
    out(ctx, "  hparty find [all|activity] [page]\n  hparty off\n");
    out(ctx, "Listings are voluntary. Use tell and follow to arrange a party; no automatic join.\n");
}

/* Strict bounded ASCII tokenization. Never process an incomplete command, tabs,
 * control codes, punctuation, extra words, or oversized tokens. */
static int words(const char *s, size_t bound, char w[WORD_COUNT][WORD_BYTES])
{
    size_t i = 0, n = 0, k = 0;
    unsigned char c;
    if (!s || !bound) return -1;
    memset(w, 0, WORD_COUNT * WORD_BYTES);
    while (i < bound && (c = (unsigned char)s[i++]) != 0) {
        if (c == ' ') { if (k) { ++n; k = 0; } continue; }
        if (c >= 'A' && c <= 'Z') c = (unsigned char)(c + 'a' - 'A');
        if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9')) || n >= WORD_COUNT || k >= WORD_BYTES - 1U) return -1;
        w[n][k++] = (char)c;
    }
    if (!i || i > bound || s[i - 1] != '\0') return -1;
    return (int)(n + (k != 0));
}

static int page_number(const char *s)
{
    unsigned int p = 0;
    if (!*s || *s == '0') return -1;
    while (*s) {
        if (*s < '0' || *s > '9' || p >= 10U) return -1;
        p = p * 10U + (unsigned int)(*s++ - '0');
    }
    return p <= (HD_FINDER_CAPACITY + HD_FINDER_PAGE_SIZE - 1U) / HD_FINDER_PAGE_SIZE ? (int)p : -1;
}

int hd_finder_command(struct hd_finder_board *b, const struct hd_finder_player *actor,
                      const char *input, size_t bound, uint64_t now, hd_finder_lookup lookup,
                      void *lookup_ctx, hd_finder_output out, void *out_ctx)
{
    struct hd_finder_player p;
    char w[WORD_COUNT][WORD_BYTES], line[160];
    int n, activity, region, page;
    size_t i, slot = HD_FINDER_CAPACITY, free_slot = HD_FINDER_CAPACITY, count = 0, shown = 0;
    unsigned int minutes, pages;
    n = words(input, bound, w);
    if (n < 2 || strcmp(w[0], "hparty") ||
        (strcmp(w[1], "finder") && strcmp(w[1], "offer") && strcmp(w[1], "find") && strcmp(w[1], "off"))) return 0;
    if (!out || !b) return 1;
    if (!eligible(actor) || !current(actor->name, actor->session, lookup, lookup_ctx, &p)) {
        out(out_ctx, "Party Finder is available to visible, eligible online adventurers only.\n");
        return 1;
    }
    sweep(b, now, lookup, lookup_ctx);
    for (i = 0; i < HD_FINDER_CAPACITY; ++i) {
        if (b->offers[i].session == actor->session) slot = i;
        if (!b->offers[i].session && free_slot == HD_FINDER_CAPACITY) free_slot = i;
    }
    if (!strcmp(w[1], "finder") && n == 2) { usage(out, out_ctx); return 1; }
    if (!strcmp(w[1], "off") && n == 2) {
        hd_finder_depart(b, actor->session);
        out(out_ctx, slot == HD_FINDER_CAPACITY ? "You have no active listing.\n" : "Your Party Finder listing was removed.\n");
        return 1;
    }
    if (!strcmp(w[1], "offer") && n == 4) {
        activity = choice(w[2], activities, COUNT(activities));
        region = choice(w[3], regions, COUNT(regions));
        if (activity <= 0 || region < 0) { usage(out, out_ctx); return 1; }
        if (slot != HD_FINDER_CAPACITY && now - b->offers[slot].posted < HD_FINDER_REFRESH) {
            out(out_ctx, "Wait 30 seconds between listing updates, or use hparty off.\n"); return 1;
        }
        if (slot == HD_FINDER_CAPACITY) slot = free_slot;
        if (slot == HD_FINDER_CAPACITY) { out(out_ctx, "Party Finder is full. Try again later.\n"); return 1; }
        memset(&b->offers[slot], 0, sizeof(b->offers[slot]));
        memcpy(b->offers[slot].name, actor->name, strlen(actor->name) + 1U);
        b->offers[slot].session = actor->session;
        b->offers[slot].posted = now;
        b->offers[slot].activity = (unsigned int)activity;
        b->offers[slot].region = (unsigned int)region;
        out(out_ctx, "Your listing is active for 15 minutes. Use hparty off to remove it.\n");
        return 1;
    }
    if (!strcmp(w[1], "find") && n <= 4) {
        activity = n >= 3 ? choice(w[2], activities, COUNT(activities)) : 0;
        page = n == 4 ? page_number(w[3]) : 1;
        if (activity < 0 || page < 1) { usage(out, out_ctx); return 1; }
        out(out_ctx, "Party Finder | Adventurer | Level | Activity | Region | Time remaining\n");
        for (i = 0; i < HD_FINDER_CAPACITY; ++i) {
            const struct hd_finder_offer *o = &b->offers[i];
            if (!o->session || (activity && o->activity != (unsigned int)activity) ||
                !current(o->name, o->session, lookup, lookup_ctx, &p)) continue;
            ++count;
            if (count <= ((size_t)page - 1U) * HD_FINDER_PAGE_SIZE || shown == HD_FINDER_PAGE_SIZE) continue;
            ++shown;
            minutes = (unsigned int)((HD_FINDER_LIFETIME - (now - o->posted) + 59U) / 60U);
            snprintf(line, sizeof(line), "  %-19s | %5u | %-8s | %-12s | %2u min%s\n", p.name, p.level,
                     activities[o->activity], regions[o->region], minutes, o->session == actor->session ? " (you)" : "");
            out(out_ctx, line);
        }
        pages = (unsigned int)((count + HD_FINDER_PAGE_SIZE - 1U) / HD_FINDER_PAGE_SIZE);
        if (!count) out(out_ctx, "No active listings match.\n");
        else if (!shown) out(out_ctx, "No listings on that page.\n");
        if (pages) {
            snprintf(line, sizeof(line), "%zu matching | %u page%s | use hparty find <activity> <page>\n", count, pages, pages == 1U ? "" : "s");
            out(out_ctx, line);
        }
        return 1;
    }
    usage(out, out_ctx);
    return 1;
}
