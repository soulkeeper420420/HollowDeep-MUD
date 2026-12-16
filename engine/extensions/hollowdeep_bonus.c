/* Persistent, bounded reward events. Apply only to newly earned monster
 * kill XP and newly generated monster gold, never trades or existing coins. */
#include "mstruct.h"
#include "hollowdeep_staff.h"
#include "hollowdeep_bonus.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <time.h>
#include "hd_flags.h"

extern void print(int fd, const char *format, ...);

#define HD_LONG_MAX 2147483647L
struct bonus_timer { int factor, role, last_minutes; unsigned long until; };
struct bonus_state { struct bonus_timer xp, gold; int upgrade; };
static const struct bonus_timer idle = {1, 0, 0, 0};
struct bonus_preset { const char *key, *title; int xp, gold, minutes; };
static const struct bonus_preset presets[] = {
    {"lantern", "Lantern Night", 2, 1, 30},
    {"payday", "Miner's Payday", 1, 2, 30},
    {"festival", "Realm Festival", 2, 2, 20}
};

static int factor_limit(int role)
{
    switch (role) {
    case HD_ROLE_MOD: case HD_ROLE_IMPLEMENTOR: return 5;
    case HD_ROLE_ADMIN: case HD_ROLE_OWNER: return 20;
    default: return 0;
    }
}

static int minutes_limit(int role)
{
    switch (role) {
    case HD_ROLE_MOD: case HD_ROLE_IMPLEMENTOR: return 60;
    case HD_ROLE_ADMIN: case HD_ROLE_OWNER: return 1440;
    default: return 0;
    }
}

static unsigned long event_time(void)
{
#ifdef HOLLOWDEEP_STAFF_TEST_TIME
    extern long hd_staff_test_now(void);
    long now = hd_staff_test_now();
#else
    time_t now = time(NULL);
#endif
    return now > 0 && (unsigned long)now <= HD_LONG_MAX ? (unsigned long)now : 0;
}

extern int Tablesize;
extern struct { creature *ply; iobuf *io; extra *extr; } Ply[PMAX];

/* V1/V2 stored only a final-minute warning bit. V3 persists the lowest
 * remaining-minute count already announced, for each independent timer. */
static int valid_timer(const struct bonus_timer *t,int version)
{
    return t->until ? t->until <= HD_LONG_MAX && t->factor >= 1 &&
        t->factor <= factor_limit(t->role) &&
        (version < 3 ? (t->last_minutes == 0 || t->last_minutes == 1) :
            (t->last_minutes >= 1 && t->last_minutes <= 1440))
        : t->factor == 1 && !t->role && !t->last_minutes;
}
static unsigned long minutes_left(const struct bonus_timer *t,unsigned long now)
{
    return t->until > now ? (t->until-now+59)/60 : 0;
}
static void upgrade_timer(struct bonus_timer *t,unsigned long now)
{
    unsigned long left;
    int warned;
    if (!t->until) return;
    left=minutes_left(t,now);
    warned=t->last_minutes;
    if (!left) t->last_minutes=1;
    else if (left==1 && !warned) t->last_minutes=2;
    else if (warned) t->last_minutes=1;
    else t->last_minutes=(int)(left>1440?1440:left);
}

static int load_bonus(struct bonus_state *s,unsigned long now)
{
    int fd, version, ok = 0;
    FILE *file;
    char magic[24], extra;
    struct bonus_timer *x = &s->xp, *g = &s->gold;
    *x = *g = idle;
    s->upgrade=0;
    fd = hd_staff_open_data("bonus.db");
    if (fd < 0) return fd == -1;
    file = fdopen(fd, "r");
    if (!file) { close(fd); return 0; }
    if (fscanf(file, "%23s %d", magic, &version) == 2 && !strcmp(magic, "HOLLOWDEEP_BONUS")) {
        if (version == 1 && fscanf(file, "%d %d %lu %d", &x->factor, &g->factor, &x->until, &x->role) == 4) {
            g->until = x->until;
            g->role = x->role;
            ok = valid_timer(x,version) && valid_timer(g,version);
            if (g->factor == 1) *g = idle;
            else if (x->factor == 1) *x = idle;
        } else if ((version == 2 || version == 3) && fscanf(file, "%d %lu %d %d %d %lu %d %d",
                   &x->factor, &x->until, &x->role, &x->last_minutes,
                   &g->factor, &g->until, &g->role, &g->last_minutes) == 8)
            ok = valid_timer(x,version) && valid_timer(g,version);
    }
    ok = ok && fscanf(file, " %c", &extra) == EOF && !ferror(file);
    ok = fclose(file) == 0 && ok;
    if (ok && version < 3 && (x->until || g->until)) {
        upgrade_timer(x,now);
        upgrade_timer(g,now);
        s->upgrade=1;
    }
    return ok;
}

static int save_bonus(const struct bonus_state *s)
{
    char data[128];
    const struct bonus_timer *x = &s->xp, *g = &s->gold;
    int size;
    if (!x->until && !g->until)
        size = snprintf(data, sizeof data, "HOLLOWDEEP_BONUS 1 1 1 0 0\n");
    else size = snprintf(data, sizeof data, "HOLLOWDEEP_BONUS 3 %d %lu %d %d %d %lu %d %d\n",
                         x->factor, x->until, x->role, x->last_minutes,
                         g->factor, g->until, g->role, g->last_minutes);
    return size > 0 && size < (int)sizeof data && hd_staff_write_data("bonus.db", data, (unsigned long)size);
}

enum notice { START, WARNING, END, COUNTDOWN };
static void announce(int xp, enum notice type, int factor, int minutes)
{
    int i;
    char text[128], border[128], message[400];
    if (type == START)
        snprintf(text, sizeof text, "### %dx %s next %d minute%s! ###", factor,
                 xp ? "bonus experience" : "goldbonus", minutes, minutes == 1 ? "" : "s");
    else if (type == WARNING)
        snprintf(text, sizeof text, "### Last minute of %s! ###", xp ? "experience bonus" : "goldbonus");
    else if (type == COUNTDOWN)
        snprintf(text, sizeof text, "### %dx %s: %d minutes remaining! ###",
                 factor, xp ? "experience bonus" : "goldbonus", minutes);
    else snprintf(text, sizeof text, "### %s has ended. ###", xp ? "Experience bonus" : "Goldbonus");
    memset(border, '#', strlen(text));
    border[strlen(text)] = 0;
    if (type == WARNING || type == COUNTDOWN) snprintf(message, sizeof message, "%s", text);
    else snprintf(message, sizeof message, "%s\n%s\n%s", border, text, border);
    for (i = 0; i < Tablesize && i < PMAX; i++) {
        creature *who = Ply[i].ply;
        int ansi;
        if (!who || who->fd != i || F_ISSET(who, PNOBRD)) continue;
        hd_bank preferences;
        if (who->type == PLAYER && hd_bank_read(&preferences, 'P', who->name) &&
            hd_bit(&preferences, HD_MUTE_BONUS)) continue;
        ansi = F_ISSET(who, PANSIC);
        print(i, "\n%s%s%s\n", ansi ? (xp ? "\033[1;31m" : "\033[1;33m") : "",
              message, ansi ? "\033[0m" : "");
    }
}

/* Commit transitions before broadcasting so reconnects and restarts do
 * not repeat a minute. If a heartbeat is late, report only the current
 * count, never a burst of stale notices. */
static int advance(struct bonus_timer *t, unsigned long now)
{
    unsigned long left;
    if (!t->until) return 0;
    left=minutes_left(t,now);
    if (!left) { *t = idle; return END; }
    if (left >= (unsigned long)t->last_minutes) return 0;
    t->last_minutes=(int)left;
    return left==1 ? WARNING : COUNTDOWN;
}

void hd_bonus_tick(void)
{
    struct bonus_state s;
    unsigned long now = event_time();
    static int initialized;
    int xp, gold, changed;
    if (!now || !load_bonus(&s,now)) return;
    changed=s.upgrade;
    if (!initialized) {
        /* Clear expired offline timers individually, without announcing
         * a historical end even when the other timer is still active. */
        if (s.xp.until && s.xp.until<=now) { s.xp=idle; changed=1; }
        if (s.gold.until && s.gold.until<=now) { s.gold=idle; changed=1; }
    }
    xp = advance(&s.xp, now);
    gold = advance(&s.gold, now);
    if ((changed || xp || gold) && !save_bonus(&s)) return;
    initialized=1;
    if (gold) announce(0, gold, s.gold.factor, s.gold.last_minutes);
    if (xp) announce(1, xp, s.xp.factor, s.xp.last_minutes);
}

static int integer(const char *text)
{
    const char *p;
    if (!*text || strlen(text) > 4) return -1;
    for (p = text; *p; p++) if (*p < '0' || *p > '9') return -1;
    return atoi(text);
}

int hbonus(creature *player, cmd *command)
{
    struct bonus_state state;
    char verb[25], action[25], kind[25], factor_text[25], minutes_text[25], extra, value[64];
    int words, role, factor, minutes, xp, gold, quick, both, stop;
    unsigned i;
    unsigned long now = event_time();
    if (strnlen(command->fullstr, sizeof(command->fullstr)) == sizeof(command->fullstr)) return 0;
    words = sscanf(command->fullstr, "%24s %24s %24s %24s %24s %c", verb, action, kind, factor_text, minutes_text, &extra);
    if (words < 1) goto usage;
    xp = !strcmp(verb, "*expbonus");
    gold = !strcmp(verb, "*goldbonus");
    quick = xp || gold;
    if (!quick && words >= 2 && !strcmp(action, "alerts") && player->type == PLAYER) {
        hd_bank b;
        if (words > 3 || (words == 3 && strcmp(kind, "on") && strcmp(kind, "off"))) {
            print(player->fd, "Use hbonus alerts [on|off].\n"); return 0;
        }
        if ((words == 3 && !hd_bank_update('P', player->name, HD_MUTE_BONUS, !strcmp(kind, "off"))) ||
            !hd_bank_read(&b, 'P', player->name)) {
            print(player->fd, "Bonus preferences unavailable.\n"); return 0;
        }
        print(player->fd, "Bonus alerts %s.%s\n", hd_bit(&b, HD_MUTE_BONUS) ? "off" : "on",
              F_ISSET(player, PNOBRD) ? " All broadcasts muted. Use clear nobroad to resume." : "");
        return 0;
    }
    if (!now || !load_bonus(&state,now)) {
        print(player->fd, "Bonus event data is unavailable. Normal rewards remain in effect.\n"); return 0;
    }
    if (state.xp.until <= now) state.xp = idle;
    if (state.gold.until <= now) state.gold = idle;
    if (words == 1 || (words == 2 && !strcmp(action, "status"))) {
        unsigned long until = state.xp.until ? state.xp.until : state.gold.until;
        if (!until) print(player->fd, "No active bonus event. Monster XP x1; monster gold x1.\n");
        else if (state.xp.until && state.gold.until && state.xp.until != state.gold.until)
            print(player->fd, "Monster XP x%d: %lu minute(s) left. Monster gold x%d: %lu minute(s) left.\n",
                  state.xp.factor, (state.xp.until-now+59)/60, state.gold.factor, (state.gold.until-now+59)/60);
        else print(player->fd, "BONUS EVENT: monster XP x%d; monster gold x%d; %lu minute(s) remaining.\n",
                   state.xp.factor, state.gold.factor, (until-now+59)/60);
        return 0;
    }
    role = hd_staff_role(player);
    if (!factor_limit(role)) { print(player->fd, "Moderator or Implementor permission required to manage bonus events.\n"); return 0; }
    if (!quick && words == 2 && !strcmp(action, "presets")) {
        print(player->fd, "REALM EVENT PRESETS\n");
        for (i = 0; i < sizeof presets / sizeof presets[0]; i++)
            print(player->fd, "%s (%s): monster XP x%d, monster gold x%d, %d minutes.\n",
                  presets[i].title, presets[i].key, presets[i].xp, presets[i].gold, presets[i].minutes);
        print(player->fd, "Use hbonus start <preset>.\n");
        return 0;
    }
    stop = words == 2 && !strcmp(action, "stop");
    both = !quick;
    factor = minutes = 0;
    if (stop) {
        xp = (both || xp) && state.xp.until;
        gold = (both || gold) && state.gold.until;
        if (hd_staff_rank(role)<hd_staff_rank(HD_ROLE_ADMIN) &&
            ((xp && hd_staff_rank(role) < hd_staff_rank(state.xp.role)) ||
             (gold && hd_staff_rank(role) < hd_staff_rank(state.gold.role)))) {
            print(player->fd, "Only staff of the event creator's rank or higher may stop this event.\n"); return 0;
        }
        snprintf(value, sizeof value, "%s", both ? "stop" : !strcmp(verb, "*expbonus") ? "stopxp" : "stopgold");
    } else {
        if (quick) {
            if (words != 3) goto usage;
            factor = integer(action); minutes = integer(kind);
        } else if (words == 3 && !strcmp(action, "start")) {
            for (i = 0; i < sizeof presets / sizeof presets[0]; i++)
                if (!strcmp(kind, presets[i].key)) break;
            if (i == sizeof presets / sizeof presets[0]) goto usage;
            xp = presets[i].xp > 1; gold = presets[i].gold > 1;
            factor = xp ? presets[i].xp : presets[i].gold;
            minutes = presets[i].minutes;
        } else if (words == 5 && !strcmp(action, "start")) {
            xp = !strcmp(kind, "xp") || !strcmp(kind, "both");
            gold = !strcmp(kind, "gold") || !strcmp(kind, "both");
            if (!xp && !gold) goto usage;
            factor = integer(factor_text); minutes = integer(minutes_text);
        } else goto usage;
        if (factor < 1 || factor > factor_limit(role) || minutes < 1 || minutes > minutes_limit(role)
                || now > HD_LONG_MAX - (unsigned long)minutes * 60) goto usage;
        if (((both || xp) && state.xp.until) || ((both || gold) && state.gold.until)) {
            print(player->fd, "An event is already active. Stop it before starting another; bonuses never stack.\n"); return 0;
        }
        if (!quick && words == 3) snprintf(value, sizeof value, "preset:%s", kind);
        else snprintf(value, sizeof value, "%s%d:%d", xp && gold ? "both" : xp ? "xp" : "gold", factor, minutes);
    }
    if (!hd_staff_authorize_action(player, role, "eventtry", player->name, value)) return 0;
    {
        struct bonus_timer t = {factor, role, minutes, now + (unsigned long)minutes * 60};
        if (xp) state.xp = stop ? idle : t;
        if (gold) state.gold = stop ? idle : t;
    }
    if (!save_bonus(&state)) { print(player->fd, "Event change could not be saved; previous event retained.\n"); return 0; }
    if (gold) announce(0, stop ? END : START, factor, minutes);
    if (xp) announce(1, stop ? END : START, factor, minutes);
    if (stop) print(player->fd, "Bonus event stopped.\n");
    else if (!quick) print(player->fd, "Bonus event started: XP x%d, gold x%d, %d minutes.\n", state.xp.factor, state.gold.factor, minutes);
    return 0;
usage:
    print(player->fd, "*expbonus <multiplier> <minutes> | *goldbonus <multiplier> <minutes>\nhbonus [status] | presets | start <preset> | start <xp|gold|both> <multiplier> <minutes> | stop\nModerators/Implementors: x1-x5, 1-60 minutes.\nAdmins/Owners: x1-x20, 1-1440 minutes.\n");
    return 0;
}

static long reward(long base, long current, int xp)
{
    struct bonus_state state;
    unsigned long now = event_time();
    long factor = 1, available;
    if (base <= 0 || current < 0 || current >= HD_LONG_MAX) return 0;
    if (now && load_bonus(&state,now)) {
        const struct bonus_timer *t = xp ? &state.xp : &state.gold;
        if (t->until > now) factor = t->factor;
    }
    available = HD_LONG_MAX - current;
    return base > available / factor ? available : base * factor;
}

long hd_bonus_xp(creature *player, long base) { return reward(base, player->experience, 1); }
long hd_bonus_gold(long base) { return reward(base, 0, 0); }

int hd_bonus_can_take_gold(creature *player, object *item)
{
    return item->type != MONEY || (item->value >= 0 && player->gold >= 0
            && player->gold <= HD_LONG_MAX && item->value <= HD_LONG_MAX - player->gold);
}
