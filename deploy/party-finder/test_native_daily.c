/* Actual staged command dispatcher and native dec_daily, no player files. */
#include "mstruct.h"
#include <time.h>
#include <stdio.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>

extern int skills(creature *, cmd *);
extern int dec_daily(struct daily *);
static creature p;
static time_t now;
static char output[4096];
static unsigned checks;
#define CHECK(test) do { ++checks; if (!(test)) { fprintf(stderr,"Daily failure %d: %s\n%s",__LINE__,#test,output); exit(1); } } while (0)
#define HAS(s) CHECK(strstr(output,s) != NULL)
#define LACKS(s) CHECK(strstr(output,s) == NULL)

time_t hd_fixture_time(time_t *out)
{
    if (out) *out = now;
    return now;
}
void print(int fd, const char *format, ...)
{
    va_list ap;
    size_t n = strlen(output);
    int wrote;
    CHECK(fd == p.fd);
    va_start(ap,format);
    wrote = vsnprintf(output+n,sizeof output-n,format,ap);
    va_end(ap);
    CHECK(wrote >= 0 && (size_t)wrote < sizeof output-n);
}
static void run(const char *line)
{
    creature before;
    cmd command, saved;
    memcpy(&before,&p,sizeof p);
    memset(&command,0,sizeof command);
    CHECK(strlen(line) < sizeof command.fullstr);
    strcpy(command.fullstr,line);
    saved = command;
    output[0] = 0;
    skills(&p,&command);
    CHECK(memcmp(&p,&before,sizeof p) == 0);
    CHECK(memcmp(&saved,&command,sizeof command) == 0);
}
static time_t at(int year, int month, int day, int hour, int minute)
{
    struct tm tm = {0};
    tm.tm_year = year-1900; tm.tm_mon = month-1; tm.tm_mday = day;
    tm.tm_hour = hour; tm.tm_min = minute; tm.tm_isdst = -1;
    return mktime(&tm);
}
static void counters(long stamp)
{
    static const int limits[] = {5,3,3,3,1,5};
    unsigned i;
    for (i=0;i<sizeof limits/sizeof limits[0];i++) {
        p.daily[i].max = limits[i];
        p.daily[i].cur = limits[i]-1;
        p.daily[i].ltime = stamp;
    }
}
static void parity(time_t last, time_t query, int maximum, int remaining)
{
    char expected[100];
    struct daily copy;
    int success, uses;
    now = query;
    p.daily[DL_BROAD].ltime = (long)last;
    p.daily[DL_BROAD].max = (char)maximum;
    p.daily[DL_BROAD].cur = (char)remaining;
    copy = p.daily[DL_BROAD];
    success = dec_daily(&copy);
    uses = copy.cur + (success ? 1 : 0);
    snprintf(expected,sizeof expected,"broadcast: %d/%d remaining",uses,maximum);
    run("daily"); HAS(expected);
    if (copy.ltime != (long)last) HAS("refreshes on next counted action");
}
int main(void)
{
    int max, cur;
    /* Server local date, deliberately not UTC. */
    CHECK(setenv("TZ","EST5EDT,M3.2.0,M11.1.0",1)==0);
    tzset();
    p.type=PLAYER; p.fd=8; p.class=FIGHTER; p.level=1;
    now=at(2026,12,27,10,0); counters((long)now);
    run("daily"); HAS("YOUR NATIVE DAILY USES");
    HAS("broadcast: 4/5 remaining"); HAS("enchant: 2/3 remaining [not your casting class]");
    HAS("full heal: 2/3 remaining [not your casting class]");
    HAS("magic track: 2/3 remaining [not your casting class]");
    HAS("bard charm: 4/5 remaining [bard only]");
    HAS("defecate (social): 0/1 remaining [level 4 required]");
    HAS("Magic track is the spell"); HAS("Stored uses are not readiness");
    LACKS("refreshes on next counted action");
    run("skills daily"); HAS("broadcast: 4/5 remaining");
    run("daily Finderpeer"); HAS("Usage: daily"); LACKS("YOUR NATIVE");
    run("skills daily Finderpeer"); HAS("skills | skills all"); LACKS("YOUR NATIVE");
    run("skills"); HAS("YOUR AVAILABLE SKILLS"); HAS("Daily quotas: daily");
    run("skills all"); HAS("ALL NATIVE SKILLS");
    run("cooldowns"); HAS("YOUR NATIVE COOLDOWNS");
    p.class=MAGE; run("daily"); HAS("enchant: 2/3 remaining [spell not learned]");
    S_SET(&p,SENCHA); run("daily"); HAS("enchant: 2/3 remaining\n");
    p.class=CLERIC; run("daily"); HAS("full heal: 2/3 remaining [spell not learned]");
    S_SET(&p,SFHEAL); run("daily"); HAS("full heal: 2/3 remaining\n");
    p.class=PALADIN; run("daily"); HAS("full heal: 2/3 remaining\n");
    p.class=RANGER; run("daily"); HAS("magic track: 2/3 remaining [spell not learned]");
    S_SET(&p,STRACK); run("daily"); HAS("magic track: 2/3 remaining\n");
    p.class=BARD; p.level=4; run("daily"); HAS("bard charm: 4/5 remaining\n");
    HAS("defecate (social): 0/1 remaining\n");
    p.class=CARETAKER; run("daily");
    HAS("enchant: 2/3 remaining [native staff quota bypass for casting]");
    HAS("bard charm: 4/5 remaining [native staff quota bypass]");
    HAS("broadcast: 4/5 remaining\n");
    p.class=DM; run("daily"); HAS("[native staff quota bypass for casting]");
    p.class=FIGHTER;
    /* Exhaustive actual dec_daily parity on same and changed local day, UTC
     * boundary without local date change, rollback, leap year and same yday
     * one year later. Quota is projected, never actually reset in p. */
    for (max=0;max<=35;max++) {
        for(cur=0;cur<=max+1;cur++) {
            parity(at(2026,12,27,0,0),at(2026,12,27,23,59),max,cur);
            parity(at(2026,12,27,23,59),at(2026,12,28,0,0),max,cur);
        }
    }
    parity(at(2026,12,27,18,59),at(2026,12,27,19,0),5,2);
    parity(at(2026,12,28,0,0),at(2026,12,27,23,59),5,1);
    parity(at(2025,12,27,1,0),at(2026,12,27,1,0),5,1);
    parity(at(2024,2,28,23,59),at(2024,2,29,0,0),5,0);
    parity(at(2026,3,8,1,59),at(2026,3,8,3,0),5,2);
    parity(at(2026,12,31,23,59),at(2027,1,1,0,0),5,0);
    now=at(2026,12,27,10,0); counters((long)now);
    p.daily[DL_BROAD].cur=6; run("daily"); HAS("stored count above current maximum");
    p.daily[DL_BROAD].cur=-1; run("daily"); HAS("broadcast: quota unavailable");
    p.daily[DL_BROAD].cur=2; p.daily[DL_BROAD].max=-1; run("daily"); HAS("broadcast: quota unavailable");
    p.daily[DL_BROAD].max=5; p.daily[DL_BROAD].ltime=-1; run("daily"); HAS("broadcast: quota unavailable");
    now=(time_t)-1; run("daily"); HAS("Daily quota clock unavailable"); LACKS("broadcast:");
    now=at(2026,12,27,10,0);
    p.type=MONSTER; run("daily"); CHECK(!output[0]);
    p.type=PLAYER; p.fd=PMAX; run("daily"); CHECK(!output[0]);
    p.fd=8; p.class=0; run("daily"); CHECK(!output[0]);
    printf("Native daily command checks: %u passed\n",checks);
    return 0;
}
