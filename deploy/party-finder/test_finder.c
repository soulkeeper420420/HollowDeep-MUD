#include "adapter.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

struct character { char name[20]; unsigned level; int online, eligible; };
static struct character online[HD_FINDER_SESSIONS];
static struct hd_finder_adapter adapter;
static char output[4096];
static unsigned checks;
#define CHECK(x) do { ++checks; if (!(x)) { fprintf(stderr, "CHECK FAILED: %s:%d: %s\n", __FILE__, __LINE__, #x); return 1; } } while (0)

static int read_slot(void *ctx, unsigned slot, const char *name, unsigned *level, int *eligible)
{
    struct character *c = &online[slot];
    (void)ctx;
    if (!c->online || strcmp(name, c->name)) return 0;
    *level = c->level; *eligible = c->eligible; return 1;
}
static void print_line(void *ctx, const char *text)
{
    size_t n = strlen(output), len = strlen(text);
    (void)ctx;
    assert(n + len < sizeof(output));
    memcpy(output + n, text, len + 1U);
}
static int run(unsigned slot, uint64_t now, const char *cmd)
{
    output[0] = 0;
    return hd_finder_adapter_command(&adapter, slot, cmd, strlen(cmd) + 1U, now, print_line, NULL);
}
static int contains(const char *text) { return strstr(output, text) != NULL; }
static unsigned listings(void)
{
    unsigned i, n = 0;
    for (i = 0; i < HD_FINDER_CAPACITY; ++i) if (adapter.board.offers[i].session) ++n;
    return n;
}
static int login(unsigned slot, const char *name, unsigned level)
{
    struct character *c = &online[slot];
    memset(c, 0, sizeof(*c));
    if (strlen(name) >= sizeof(c->name)) return 0;
    strcpy(c->name, name); c->level = level; c->online = c->eligible = 1;
    return hd_finder_adapter_login(&adapter, slot, name, strlen(name) + 1U);
}
static void reset(void)
{
    memset(online, 0, sizeof(online));
    hd_finder_adapter_init(&adapter, read_slot, NULL);
}
int main(void)
{
    unsigned i; char name[20]; uint64_t generation;
    const char raw[] = {'h','p','a','r','t','y',' ','o','f','f'};
    reset();
    CHECK(login(1, "Arden", 12)); CHECK(login(2, "Briar", 7)); CHECK(login(3, "Cedar", 3));
    CHECK(!run(1, 100, "hparty")); CHECK(!run(1, 100, "group")); CHECK(!run(1, 100, "party"));
    CHECK(run(1, 100, "hparty finder") && contains("15 minutes"));
    CHECK(run(1, 100, "hparty find") && contains("No active listings"));
    CHECK(run(1, 100, "hparty offer hunt oceancrest") && contains("active for 15") && listings() == 1);
    CHECK(run(2, 101, "hparty find hunt") && contains("Arden") && contains("12") && contains("oceancrest"));
    CHECK(run(1, 102, "HPARTY FIND ALL") && contains("(you)"));
    online[1].level = 13;
    CHECK(run(2, 102, "hparty find hunt") && contains("13"));
    online[1].level = 12;
    CHECK(run(2, 102, "hparty find quest") && contains("No active listings"));
    CHECK(run(1, 129, "hparty offer quest kista") && contains("Wait 30 seconds"));
    CHECK(run(1, 130, "hparty offer quest kista") && listings() == 1 && contains("active for 15"));
    CHECK(run(2, 131, "hparty find quest") && contains("kista"));
    CHECK(run(1, 132, "hparty offer elite anywhere") && contains("Party Finder |") && listings() == 1);
    CHECK(run(1, 132, "hparty offer all any") && listings() == 1);
    CHECK(run(1, 132, "hparty offer elite any extra") && listings() == 1);
    CHECK(!run(1, 132, "hparty offer hunt oceancrest\033"));
    CHECK(!run(1, 132, "hparty off\n"));
    CHECK(!hd_finder_adapter_command(&adapter, 1, raw, sizeof(raw), 132, print_line, NULL));
    CHECK(listings() == 1);
    CHECK(run(2, 133, "hparty off") && contains("no active") && listings() == 1);
    CHECK(run(1, 134, "hparty off") && contains("removed") && listings() == 0);
    CHECK(run(2, 135, "hparty offer bounty brownhaven") && listings() == 1);
    CHECK(run(3, 1034, "hparty find") && contains("Briar") && contains("1 min"));
    CHECK(run(3, 1035, "hparty find") && !contains("Briar") && listings() == 0);
    CHECK(run(2, 1040, "hparty offer elite any") && listings() == 1);
    online[2].eligible = 0;
    CHECK(run(3, 1041, "hparty find") && !contains("Briar") && listings() == 0);
    CHECK(run(2, 1042, "hparty offer elite any") && contains("eligible") && listings() == 0);
    online[2].eligible = 1;
    CHECK(run(2, 1043, "hparty offer elite any") && listings() == 1);
    online[2].online = 0;
    CHECK(run(3, 1044, "hparty find") && !contains("Briar") && listings() == 0);
    CHECK(login(2, "Briar", 8));
    CHECK(run(2, 1045, "hparty offer elite any") && listings() == 1);
    generation = adapter.slots[2].generation;
    CHECK(login(2, "Briar", 8) && adapter.slots[2].generation != generation && listings() == 0);
    CHECK(run(2, 1046, "hparty offer elite any") && listings() == 1);
    CHECK(login(4, "Briar", 8) && adapter.slots[2].generation == 0 && listings() == 0);
    CHECK(run(2, 1047, "hparty offer elite any") && contains("eligible") && listings() == 0);
    CHECK(run(4, 1048, "hparty offer training oceancrest") && listings() == 1);
    hd_finder_adapter_logout(&adapter, 4);
    CHECK(listings() == 0);
    CHECK(run(4, 1049, "hparty find") && contains("eligible"));
    CHECK(run(1, 1050, "hparty offer explore any") && listings() == 1);
    hd_finder_adapter_withdraw(&adapter, 1);
    CHECK(listings() == 0 && adapter.slots[1].generation != 0);
    CHECK(run(1, 1051, "hparty offer explore any") && listings() == 1);
    CHECK(run(3, 1049, "hparty find") && listings() == 0); /* backward clock sweeps all */
    CHECK(run(3, 1051, "hparty find all 0") && contains("Listings are voluntary"));
    CHECK(run(3, 1051, "hparty find all 99") && contains("Listings are voluntary"));
    CHECK(run(3, 1051, "hparty find all 1a") && contains("Listings are voluntary"));
    CHECK(run(3, 1051, "hparty find unknown") && contains("Listings are voluntary"));
    CHECK(!hd_finder_adapter_login(&adapter, HD_FINDER_SESSIONS, "Other", 6));
    CHECK(!hd_finder_adapter_login(&adapter, 6, "No", 3));
    CHECK(!hd_finder_adapter_login(&adapter, 6, "Bad\033", 5));
    CHECK(!hd_finder_adapter_login(&adapter, 6, "Other", 5));
    CHECK(run(6, 1052, "hparty offer hunt any") && contains("eligible"));
    reset(); CHECK(login(0, "Viewer", 20));
    for (i = 1; i <= HD_FINDER_CAPACITY + 1U; ++i) {
        snprintf(name, sizeof(name), "Scout%c%c", 'a' + (i / 26U), 'a' + (i % 26U));
        CHECK(login(i, name, i));
        CHECK(run(i, 500, "hparty offer hunt any"));
        CHECK(contains(i <= HD_FINDER_CAPACITY ? "active for 15" : "full"));
    }
    CHECK(listings() == HD_FINDER_CAPACITY);
    CHECK(run(0, 501, "hparty find hunt 1") && contains("64 matching | 7 pages") && contains("Scoutab") && !contains("Scoutal"));
    CHECK(run(0, 501, "hparty find hunt 2") && contains("Scoutal") && !contains("Scoutab"));
    CHECK(run(0, 501, "hparty find all 7") && contains("64 matching") && contains("Scoutcm"));
    CHECK(run(0, 501, "hparty find all 8") && contains("Listings are voluntary"));
    hd_finder_adapter_logout(&adapter, 1);
    CHECK(run(HD_FINDER_CAPACITY + 1U, 502, "hparty offer elite any") && contains("active for 15") && listings() == HD_FINDER_CAPACITY);
    CHECK(run(0, 503, "hparty find elite") && contains("1 matching") && contains("Scoutcn"));
    reset(); CHECK(login(0, "Viewer", 10)); CHECK(login(1, "Arden", 2));
    CHECK(run(1, UINT64_MAX - 5U, "hparty offer hunt any") && listings() == 1);
    CHECK(run(0, UINT64_MAX, "hparty find") && contains("Arden"));
    CHECK(run(0, 0, "hparty find") && listings() == 0);
    CHECK(run(1, 1, "hparty offer hunt any") && listings() == 1);
    online[1].level = 0;
    CHECK(run(0, 2, "hparty find") && !contains("Arden") && listings() == 0);
    online[1].level = 2;
    CHECK(run(1, 3, "hparty offer hunt any") && listings() == 1);
    strcpy(online[1].name, "Other");
    CHECK(run(0, 4, "hparty find") && !contains("Arden") && listings() == 0);
    adapter.sequence = UINT64_MAX; CHECK(!login(2, "Cedar", 3));
    CHECK(run(2, 1, "hparty offer hunt any") && contains("eligible"));
    printf("Party Finder: %u checks passed\n", checks);
    return 0;
}
