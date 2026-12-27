/* Link actual staged command parser/renderer, with a fixed native clock. */
#include "mstruct.h"
#include <time.h>
#include <limits.h>
#include <stdio.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>

extern int skills(creature *, cmd *);
static creature p;
static long now = 10000;
static char output[4096];
static unsigned checks;
#define CHECK(test) do { ++checks; if (!(test)) { fprintf(stderr,"Cooldown failure %d: %s\n%s",__LINE__,#test,output); exit(1); } } while (0)
time_t hd_fixture_time(time_t *out)
{
    if(out) *out = (time_t)now;
    return (time_t)now;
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
    strcpy(command.fullstr,line);
    saved = command;
    output[0] = 0;
    skills(&p,&command);
    CHECK(memcmp(&p,&before,sizeof p) == 0);
    CHECK(memcmp(&saved,&command,sizeof command) == 0);
}
static void timer(int slot,long last,long span)
{
    p.lasttime[slot].ltime=last;
    p.lasttime[slot].interval=span;
}
#define HAS(s) CHECK(strstr(output,s) != NULL)
#define LACKS(s) CHECK(strstr(output,s) == NULL)

int main(void)
{
    p.type=PLAYER; p.fd=8; p.class=FIGHTER; p.level=1;
    timer(LT_ATTCK,9998,7); timer(LT_SPELL,9996,4);
    timer(LT_SERCH,9999,7); timer(LT_READS,9999,3);
    run("cooldowns");
    HAS("YOUR NATIVE COOLDOWNS"); HAS("attack (shared physical): 5 seconds remaining");
    HAS("cast (shared magic): timer clear"); HAS("search: 6 seconds remaining");
    HAS("read scroll: 2 seconds remaining"); HAS("hide: timer clear");
    LACKS("haste:"); LACKS("pray:"); LACKS("meditate:"); LACKS("peek:");
    HAS("Timer clear does not mean usable");
    run("skills cooldowns"); HAS("search: 6 seconds remaining");
    run("cooldowns Finderpeer"); HAS("Usage: cooldowns"); LACKS("YOUR NATIVE");
    run("cooldowns all"); HAS("Usage: cooldowns");
    run("skills"); HAS("YOUR AVAILABLE SKILLS"); HAS("Native cooldowns: cooldowns");
    run("skills all"); HAS("ALL NATIVE SKILLS");
    now=10006; run("cooldowns"); HAS("search: timer clear"); HAS("attack (shared physical): timer clear");
    p.class=RANGER; now=10000;
    timer(LT_TRACK,9999,-1); timer(LT_HASTE,9900,120); F_SET(&p,PHASTE);
    run("cooldowns"); HAS("track: timer clear"); HAS("haste: 500 seconds remaining (effect active)");
    F_CLR(&p,PHASTE); timer(LT_HASTE,9410,120);
    run("cooldowns"); HAS("haste: 10 seconds remaining"); LACKS("(effect active)");
    timer(LT_HASTE,9400,1000); F_SET(&p,PHASTE);
    run("cooldowns"); HAS("haste: timer clear (effect active)");
    p.class=CLERIC; timer(LT_PRAYD,9990,300); F_SET(&p,PPRAYD);
    timer(LT_TURNS,9995,30); run("cooldowns");
    HAS("pray: 590 seconds remaining (effect active)"); HAS("turn: 25 seconds remaining"); LACKS("haste:");
    p.class=PALADIN; run("cooldowns"); HAS("pray:"); HAS("turn:");
    p.class=THIEF; timer(LT_PEEKS,9998,5); timer(LT_STEAL,9997,5);
    timer(LT_PICKL,9999,10); run("cooldowns");
    HAS("peek: 3 seconds remaining"); HAS("steal: 2 seconds remaining"); HAS("pick: 9 seconds remaining");
    LACKS("meditate:");
    p.class=MONK; p.level=9; timer(LT_MEDIT,9997,5); timer(LT_TOUCH,9900,100);
    run("cooldowns"); HAS("meditate: 2 seconds remaining"); HAS("pick:"); LACKS("touch:"); LACKS("peek:");
    p.level=10; run("cooldowns"); HAS("touch: 500 seconds remaining");
    timer(LT_MEDIT,9990,120); run("cooldowns"); HAS("meditate: 110 seconds remaining");
    p.class=CARETAKER; run("cooldowns"); HAS("haste:"); HAS("pray:"); HAS("touch:");
    p.class=FIGHTER; timer(LT_PREPA,9998,15); F_SET(&p,PPREPA);
    run("cooldowns"); HAS("prepare: 13 seconds remaining (effect active)");
    timer(LT_SERCH,LONG_MAX,1); timer(LT_HIDES,LONG_MIN,-1);
    run("cooldowns"); HAS("search: timer unavailable"); HAS("hide: timer unavailable");
    now=-1; run("cooldowns"); HAS("Timer clock unavailable"); LACKS("search:");
    now=10000; p.type=MONSTER; run("cooldowns"); CHECK(!output[0]);
    p.type=PLAYER; p.fd=PMAX; run("cooldowns"); CHECK(!output[0]);
    p.fd=8; p.class=0; run("cooldowns"); CHECK(!output[0]);
    printf("Native cooldown command checks: %u passed\n",checks);
    return 0;
}
