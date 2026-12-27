/* Staff gameplay observation. Never intercept sockets, login input, chat, mail
 * or arbitrary background output. Session slots exist only in process memory. */
#include "mstruct.h"
#include "mextern.h"
#include "hollowdeep_staff.h"
#include "hollowdeep_home.h"
#include "native_spy.h"
#include <string.h>
#include <strings.h>
#include <time.h>
#include <stdint.h>
#include <stdio.h>

#define SPY_SECONDS 600
struct session { creature *actor, *target; int watcher; uint64_t expires; };
static struct session sessions[PMAX];
static unsigned char registered[PMAX];
static int scope_fd = -1, scope_safe, combat_scope, emitting;

static int valid(int fd) { return Tablesize > 0 && Tablesize <= PMAX && fd >= 0 && fd < Tablesize; }
static creature *online(int fd) {
    creature *p;
    if (!valid(fd) || !registered[fd] || !Ply[fd].io || !Ply[fd].extr ||
            !(Ply[fd].io->intrpt & 2) || Ply[fd].io->commands < 0) return NULL;
    p = Ply[fd].ply;
    return p && p->type == PLAYER && p->fd == fd && p->parent_rom ? p : NULL;
}
/* Both the character's saved room number and its active room object are
 * checked during transitions. The existing housing classifier also owns the
 * optional clan-hall classification; never mirror a reserved private room. */
static int public_room(const creature *p) {
    return p && p->parent_rom && !hd_home_is_room(p->rom_num) &&
           !hd_home_is_room(p->parent_rom->rom_num);
}
static int main_prompt(int fd) {
    creature *p=online(fd);
    return public_room(p) && !F_ISSET(p,PREADI) && Ply[fd].io->fn == command && Ply[fd].io->fnparam == 1;
}
static time_t now(void) {
#ifdef HOLLOWDEEP_SPY_TEST_TIME
    extern time_t hd_spy_test_now(void);
    return hd_spy_test_now();
#else
    struct timespec ts;
    return clock_gettime(CLOCK_MONOTONIC, &ts) == 0 && ts.tv_sec >= 0 ? ts.tv_sec : (time_t)-1;
#endif
}
static void clear_session(int fd, int departing) {
    struct session s;
    if (fd < 0 || fd >= PMAX || !sessions[fd].actor) return;
    s = sessions[fd]; memset(&sessions[fd], 0, sizeof(sessions[fd]));
    if (fd != departing && online(fd) == s.target)
        print(fd, "[Staff observation ended.]\n",0,0,0,0,0,0);
    if (s.watcher != departing && online(s.watcher) == s.actor)
        print(s.watcher, "[Spy observation ended.]\n",0,0,0,0,0,0);
}
static int active(int fd) {
    struct session *s;
    time_t t;
    if (!valid(fd) || !(s = &sessions[fd])->actor) return 0;
    t = now();
    if (t < 0 || (uint64_t)t >= s->expires || !main_prompt(fd) || !main_prompt(s->watcher) ||
            online(fd) != s->target || online(s->watcher) != s->actor ||
            !hd_staff_spy_pair(s->actor, s->target)) {
        clear_session(fd, -1); return 0;
    }
    return 1;
}
void hd_spy_logout(int fd) {
    int i;
    if (fd < 0 || fd >= PMAX) return;
    registered[fd] = 0;
    if (scope_fd == fd) hd_spy_end();
    for (i = 0; i < PMAX; i++) if (i == fd || (sessions[i].actor && sessions[i].watcher == fd)) clear_session(i, fd);
}
void hd_spy_login(int fd) { hd_spy_logout(fd); if (valid(fd)) registered[fd] = 1; }
void hd_spy_tick(void) {
    int i;
    for (i=0; i<PMAX; i++) if (sessions[i].actor) (void)active(i);
}
/* Only these reviewed ordinary gameplay commands may expose arguments and
 * synchronous rendered output. All other resolved commands show name only. */
static int gameplay(int number) {
    switch (number) {
        case 1: case 2: case 5: case 6: case 7: case 9: case 10: case 11:
        case 12: case 13: case 15: case 18: case 19: case 21: case 22:
        case 23: case 24: case 26: case 30: case 31: case 32: case 33:
        case 34: case 35: case 36: case 37: case 38: case 39: case 40:
        case 41: case 42: case 43: case 44: case 45: case 46: case 47:
        case 48: case 49: case 50: case 51: case 52: case 58: case 60:
        case 62: case 63: case 64: case 65: case 66: case 67: case 70:
        case 81: case 82: case 83: case 90: case 91: case 97: case 242:
            return 1;
        default: return 0;
    }
}
/* Strip control bytes (including terminal escape sequences' introducers).
 * Literal output format; do not evaluate player-supplied format strings. */
static void clean(char *out, size_t size, const char *text, int multiline) {
    size_t i=0;
    while (*text && i+1 < size) {
        unsigned char c=(unsigned char)*text++;
        if (c >= 32 && c <= 126) out[i++]=(char)c;
        else if (multiline && c=='\n') out[i++]='\n';
        else if (c=='\t') out[i++]=' ';
    }
    out[i]=0;
}
static void spy_emit(int fd, const char *kind, const char *text) {
    char safe[1024];
    int watcher;
    if (emitting || !active(fd)) return;
    watcher=sessions[fd].watcher;
    clean(safe,sizeof safe,text,1);
    if (!*safe) return;
    emitting=1;
    print(watcher,"[Spy %s %s] %s\n",sessions[fd].target->name,kind,safe,0,0,0);
    emitting=0;
}
void hd_spy_begin(int fd, int number, const char *resolved, const cmd *cmnd) {
    char input[256];
    hd_spy_end();
    scope_fd=fd;
    scope_safe=gameplay(number) && public_room(online(fd));
    if (!active(fd)) return;
    if (scope_safe && cmnd && memchr(cmnd->fullstr, 0, sizeof cmnd->fullstr)) {
        clean(input,sizeof input,cmnd->fullstr,0);
        spy_emit(fd,"command",input);
    } else spy_emit(fd,"command",resolved);
}
void hd_spy_unresolved(int fd) { hd_spy_end(); spy_emit(fd,"command","[unrecognized or ambiguous input omitted]"); }
void hd_spy_end(void) {
    int i, previous=scope_fd;
    scope_fd=-1; scope_safe=0; combat_scope=0;
    /* Check handler transitions immediately, not just on the next tick. */
    if (previous>=0) for (i=0;i<PMAX;i++)
        if (sessions[i].actor && (i==previous || sessions[i].watcher==previous)) (void)active(i);
}
void hd_spy_combat_begin(void) { hd_spy_end(); combat_scope=1; }
void hd_spy_output(int fd, const char *text) {
    /* A command that just entered a private room cannot export its view,
     * even before the normal end-of-command reconciliation runs. */
    if (!emitting && ((scope_safe && public_room(online(scope_fd))) || combat_scope))
        spy_emit(fd,"view",text);
}
int hd_spy_command(creature *actor, cmd *cmnd) {
    int i, fd=actor ? actor->fd : -1, target=-1;
    time_t t;
    const char *name;
    if (online(fd) != actor || !actor || !main_prompt(fd) ||
            hd_staff_rank(hd_staff_role(actor)) < hd_staff_rank(HD_ROLE_ADMIN)) {
        if (actor) print(fd,"Admin or owner permission required.\n",0,0,0,0,0,0);
        return 0;
    }
    if (cmnd->num > 2) goto usage;
    name=cmnd->num==2 ? cmnd->str[1] : "status";
    if (!strcasecmp(name,"off") || !strcasecmp(name,"status")) {
        for (i=0; i<PMAX; i++) if (sessions[i].actor==actor && sessions[i].watcher==fd && active(i)) {
            if (!strcasecmp(name,"off")) {
                (void)hd_staff_authorize_action(actor,HD_ROLE_ADMIN,"powertry",sessions[i].target->name,"spystop");
                clear_session(i,-1);
            } else print(fd,"Spy active on %s (gameplay only).\n",sessions[i].target->name,0,0,0,0,0);
            return 0;
        }
        print(fd,"No active observation. Use spy <character>.\n",0,0,0,0,0,0);
        return 0;
    }
    for (i=0; i<Tablesize; i++) if (main_prompt(i) && !strcasecmp(online(i)->name,name)) { target=i; break; }
    if (target<0 || target==fd || !hd_staff_spy_pair(actor,online(target))) {
        print(fd,"Choose an eligible online non-staff character by full name.\n",0,0,0,0,0,0); return 0;
    }
    for (i=0; i<PMAX; i++) if (sessions[i].actor && active(i) && (i==target || sessions[i].watcher==fd)) {
        print(fd,"An observation is already active. Use spy off first.\n",0,0,0,0,0,0); return 0;
    }
    t=now();
    if (t<0 || !hd_staff_authorize_action(actor,HD_ROLE_ADMIN,"powertry",online(target)->name,"spystart")) {
        print(fd,"Observation unavailable; audit or clock could not be verified.\n",0,0,0,0,0,0); return 0;
    }
    sessions[target].actor=actor; sessions[target].target=online(target); sessions[target].watcher=fd; sessions[target].expires=(uint64_t)t+SPY_SECONDS;
    /* Notification precedes any captured gameplay. No invisibility toggle. */
    print(target,"[Staff gameplay observation started by %s for up to 10 minutes. Private rooms, messages and credentials are excluded.]\n",actor->name,0,0,0,0,0);
    print(fd,"Spy active on %s. Gameplay only, up to 10 minutes. Use spy off.\n",sessions[target].target->name,0,0,0,0,0);
    return 0;
usage:
    print(fd,"spy <full character name> | spy status | spy off\n",0,0,0,0,0,0); return 0;
}
