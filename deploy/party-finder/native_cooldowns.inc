/* Read-only view of the audited native timer gates. No reset, update, save
 * or broadcast. 600-second reuse gates are independent of buff durations. */
#include <limits.h>
#include <time.h>

static int hd_cooldown_left(long last, long span, long now)
{
    long end;
    if (now < 0 ||
        (span > 0 && last > LONG_MAX - span) ||
        (span < 0 && last < LONG_MIN - span))
        return -1;
    end = last + span;
    if (end <= now) return 0;
    if (end - now > INT_MAX) return -1;
    return (int)(end - now);
}

static void hd_cooldown_line(const creature *p, const char *label,
                             int slot, long fixed, int active, long now)
{
    long span = fixed ? fixed : p->lasttime[slot].interval;
    int left = hd_cooldown_left(p->lasttime[slot].ltime, span, now);
    if (left < 0) print(p->fd, "  %s: timer unavailable", label);
    else if (left == 0) print(p->fd, "  %s: timer clear", label);
    else print(p->fd, "  %s: %d seconds remaining", label, left);
    if (active) print(p->fd, " (effect active)");
    print(p->fd, "\n");
}

static int hd_cooldown_view_at(const creature *p, long now)
{
    int staff;
    if (!p || p->type != PLAYER || p->fd < 0 || p->fd >= PMAX ||
        p->class < ASSASSIN || p->class > DM || p->level < 1)
        return 0;
    staff = p->class >= CARETAKER;
    print(p->fd, "YOUR NATIVE COOLDOWNS\n");
    if (now < 0) {
        print(p->fd, "Timer clock unavailable.\n");
        return 0;
    }
    hd_cooldown_line(p, "attack (shared physical)", LT_ATTCK, 0, 0, now);
    hd_cooldown_line(p, "cast (shared magic)", LT_SPELL, 0, 0, now);
    hd_cooldown_line(p, "read scroll", LT_READS, 0, 0, now);
    hd_cooldown_line(p, "hide", LT_HIDES, 0, 0, now);
    hd_cooldown_line(p, "search", LT_SERCH, 0, 0, now);
    hd_cooldown_line(p, "prepare", LT_PREPA, 0, F_ISSET(p, PPREPA) != 0, now);
    if (p->class == RANGER || staff) {
        hd_cooldown_line(p, "track", LT_TRACK, 0, 0, now);
        hd_cooldown_line(p, "haste", LT_HASTE, 600, F_ISSET(p, PHASTE) != 0, now);
    }
    if (p->class == CLERIC || p->class == PALADIN || staff) {
        hd_cooldown_line(p, "pray", LT_PRAYD, 600, F_ISSET(p, PPRAYD) != 0, now);
        hd_cooldown_line(p, "turn", LT_TURNS, 0, 0, now);
    }
    if (p->class == THIEF || staff) {
        hd_cooldown_line(p, "peek", LT_PEEKS, 0, 0, now);
        hd_cooldown_line(p, "steal", LT_STEAL, 0, 0, now);
    }
    if (p->class == THIEF || p->class == MONK || staff)
        hd_cooldown_line(p, "pick", LT_PICKL, 0, 0, now);
    if (p->class == MONK || staff) {
        hd_cooldown_line(p, "meditate", LT_MEDIT, 0, 0, now);
        if (p->level >= 10)
            hd_cooldown_line(p, "touch", LT_TOUCH, 600, 0, now);
    }
    print(p->fd, "Timer clear does not mean usable: targets, equipment, resources, effects, room rules and daily limits still apply.\n");
    print(p->fd, "Only verified native timers are shown. Other abilities may have separate restrictions. Use skills and help <skill>.\n");
    return 0;
}
