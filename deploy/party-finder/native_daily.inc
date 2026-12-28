/* Read-only view of the public native dec_daily counters.
 * The engine refreshes lazily when localtime(tm_yday) differs, not on
 * login, UTC midnight, an elapsed 24 hours, or the calendar year alone. */
#include <time.h>

static void hd_daily_line(const creature *p, const char *label, int slot,
                          const struct tm *today, const char *restriction)
{
    const struct daily *counter = &p->daily[slot];
    time_t when = (time_t)counter->ltime;
    struct tm previous;
    int maximum = counter->max, remaining = counter->cur, refresh;
    if (maximum < 0 || remaining < 0 || counter->ltime < 0 ||
        (long)when != counter->ltime || !localtime_r(&when, &previous)) {
        print(p->fd, "  %s: quota unavailable", label);
    } else {
        refresh = previous.tm_yday != today->tm_yday;
        if (refresh) remaining = maximum;
        print(p->fd, "  %s: %d/%d remaining", label, remaining, maximum);
        if (refresh) print(p->fd, " (refreshes on next counted action)");
        else if (remaining > maximum) print(p->fd, " (stored count above current maximum)");
    }
    if (restriction) print(p->fd, " [%s]", restriction);
    print(p->fd, "\n");
}

static const char *hd_daily_spell_gate(int native_staff, int permitted, int learned)
{
    if (native_staff) return "native staff quota bypass for casting";
    if (!permitted) return "not your casting class";
    if (!learned) return "spell not learned";
    return NULL;
}

static int hd_daily_view_at(const creature *p, time_t now)
{
    struct tm today;
    int staff;
    if (!p || p->type != PLAYER || p->fd < 0 || p->fd >= PMAX ||
        p->class < ASSASSIN || p->class > DM || p->level < 1)
        return 0;
    print(p->fd, "YOUR NATIVE DAILY USES\n");
    if (now < (time_t)0 || !localtime_r(&now, &today)) {
        print(p->fd, "Daily quota clock unavailable.\n");
        return 0;
    }
    staff = p->class >= CARETAKER;
    hd_daily_line(p, "broadcast", DL_BROAD, &today, NULL);
    hd_daily_line(p, "enchant", DL_ENCHA, &today,
        hd_daily_spell_gate(staff, p->class == MAGE, S_ISSET(p, SENCHA)));
    hd_daily_line(p, "full heal", DL_FHEAL, &today,
        hd_daily_spell_gate(staff, p->class == CLERIC || p->class == PALADIN, S_ISSET(p, SFHEAL)));
    hd_daily_line(p, "magic track", DL_TRACK, &today,
        hd_daily_spell_gate(staff, p->class == RANGER, S_ISSET(p, STRACK)));
    hd_daily_line(p, "bard charm", DL_CHARM, &today,
        staff ? "native staff quota bypass" : p->class != BARD ? "bard only" : NULL);
    hd_daily_line(p, "defecate (social)", DL_DEFEC, &today,
        p->level < 4 ? "level 4 required" : NULL);
    print(p->fd, "Quotas refresh on a counted action when the server's local day-of-year differs. This view never spends or resets them.\n");
    print(p->fd, "Stored uses are not readiness. Class, learned spells, mana, cooldowns, targets and other conditions still apply. Some attempts and spell items can spend uses.\n");
    print(p->fd, "Magic track is the spell, not the ranger's track skill. Use cooldowns for reuse timers.\n");
    return 0;
}
