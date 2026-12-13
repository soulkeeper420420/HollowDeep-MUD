/* Repeatable contracts. This module is appended to bounty-command.inc.
 * One private ledger per character/contract stores period, progress and
 * lifetime reputation in the same atomic replacement. Single native writer.
 * Periods use UTC days and Monday-start UTC weeks. Never roll backward. */
#include <time.h>
#define HD_REPEAT_LIMIT 1000000UL

static const struct hd_repeat_definition {
    const char *id, *title, *suffix, *region, *board_name;
    unsigned int board, goal, reward, kind, first;
} hd_repeats[] = {
    {"daily-scout", "Daily ridge patrol", "repeat-scout", "Kista",
     "Kista Stables", 2002, 2, 1, 0, 0},
    {"daily-hunt", "Daily monster suppression", "repeat-hunt", "Oceancrest",
     "Oceancrest Guild Registry", 8600, 5, 1, 1, 0},
    {"weekly-kista", "Weekly Kista elite hunt", "repeat-kista", "Kista",
     "Kista Stables", 2002, 1, 3, 2, 2},
    {"weekly-ocean", "Weekly Oceancrest elite hunt", "repeat-ocean", "Oceancrest",
     "Oceancrest Guild Registry", 8600, 1, 3, 2, 4}
};
#define HD_REPEAT_COUNT (sizeof hd_repeats / sizeof hd_repeats[0])

struct hd_repeat_state {
    unsigned long period, earned;
    unsigned int accepted, progress, claimed;
};

static unsigned long hd_repeat_period(unsigned int i)
{
    time_t now = time(NULL);
    unsigned long day;
    if (now < 0) return 0;
    day = (unsigned long)now / 86400UL;
    if (day < 4 || day > HD_REPEAT_LIMIT) return 0;
    return hd_repeats[i].kind == 2 ? (day + 3) / 7 : day;
}

static int hd_repeat_line(char *out, size_t size, const struct hd_repeat_state *s)
{
    return snprintf(out, size, "HDREPEAT 1 %lu %lu %u %u %u\n",
                    s->period, s->earned, s->accepted, s->progress, s->claimed);
}

/* Strict bounded decimal parse: reject signs, overflow, extra bytes and
 * noncanonical records. Never silently reset a corrupt or future ledger. */
static int hd_repeat_parse(const char *line, struct hd_repeat_state *s)
{
    const char *p = line;
    unsigned long values[5];
    char canonical[128], *end;
    unsigned int i;
    if (strncmp(p, "HDREPEAT 1 ", 11)) return 0;
    p += 11;
    for (i = 0; i < 5; ++i) {
        if (*p < '0' || *p > '9') return 0;
        errno = 0;
        values[i] = strtoul(p, &end, 10);
        if (errno || values[i] > HD_REPEAT_LIMIT ||
            *end != (i == 4 ? '\n' : ' ')) return 0;
        p = end + 1;
    }
    if (*p || values[2] > 1 || values[3] > 5 || values[4] > 1) return 0;
    s->period = values[0]; s->earned = values[1];
    s->accepted = (unsigned int)values[2]; s->progress = (unsigned int)values[3];
    s->claimed = (unsigned int)values[4];
    hd_repeat_line(canonical, sizeof canonical, s);
    return !strcmp(canonical, line);
}

static int hd_repeat_load(creature *p, unsigned int i, unsigned long period,
                          struct hd_repeat_state *s)
{
    const struct hd_repeat_definition *d = &hd_repeats[i];
    char path[HD_PATH_BYTES], line[128];
    struct stat st;
    FILE *f;
    int fd, ok;
    memset(s, 0, sizeof *s);
    if (!period || !state_path(p, d->suffix, path, sizeof path) || !ensure_directory()) return 0;
    fd = open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) {
        if (errno != ENOENT) return 0;
        s->period = period; return 1;
    }
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_size <= 0 ||
        st.st_size >= (off_t)sizeof line) { close(fd); return 0; }
    f = fdopen(fd, "r");
    if (!f) { close(fd); return 0; }
    ok = fgets(line, sizeof line, f) != NULL &&
         strlen(line) == (size_t)st.st_size && fgetc(f) == EOF && !ferror(f) &&
         hd_repeat_parse(line, s);
    if (fclose(f)) ok = 0;
    if (!ok || !s->period || s->period > period ||
        s->progress > d->goal || (!s->accepted && s->progress) ||
        (s->claimed && (!s->accepted || s->progress != d->goal || s->earned < d->reward)) ||
        s->earned % d->reward || s->earned / d->reward > s->period) return 0;
    if (s->period < period) {
        s->period = period;
        s->accepted = s->progress = s->claimed = 0;
    }
    return 1;
}

static int hd_repeat_save(creature *p, unsigned int i, const struct hd_repeat_state *s)
{
    char path[HD_PATH_BYTES], temporary[HD_PATH_BYTES], line[128];
    int fd, dirfd, length, ok;
    FILE *f;
    if (!state_path(p, hd_repeats[i].suffix, path, sizeof path) || !ensure_directory()) return 0;
    length = hd_repeat_line(line, sizeof line, s);
    if (length <= 0 || length >= (int)sizeof line ||
        snprintf(temporary, sizeof temporary, "%s/.repeat-XXXXXX",
                 HOLLOWDEEP_DATA_DIR) >= (int)sizeof temporary) return 0;
    dirfd = open(HOLLOWDEEP_DATA_DIR, O_RDONLY | O_DIRECTORY | O_NOFOLLOW);
    if (dirfd < 0) return 0;
    fd = mkstemp(temporary);
    if (fd < 0) { close(dirfd); return 0; }
    f = fdopen(fd, "w");
    if (!f) { close(fd); unlink(temporary); close(dirfd); return 0; }
    ok = fputs(line, f) >= 0;
    if (fflush(f) || fsync(fd)) ok = 0;
    if (fclose(f)) ok = 0;
    if (!ok || rename(temporary, path)) { unlink(temporary); close(dirfd); return 0; }
    /* A failed directory sync after rename is uncertain, not a retry of an
     * independent reward. Subsequent commands read the replacement record. */
    ok = fsync(dirfd) == 0;
    if (close(dirfd)) ok = 0;
    return ok;
}

static void hd_repeat_error(creature *p)
{
    print(p->fd, "Repeatable contract ledger unavailable; check bounty status before retrying.\n");
}

static const struct hd_bounty_definition *hd_repeat_target(unsigned int i, unsigned long period)
{
    return &hd_bounties[hd_repeats[i].first + period % 2];
}

static void hd_repeat_objective(creature *p, unsigned int i, const struct hd_repeat_state *s)
{
    const struct hd_repeat_definition *d = &hd_repeats[i];
    if (d->kind == 0) {
        if (s->progress < d->goal) print(p->fd, "  Next: %s\n", hd_bounties[0].places[s->progress]);
    } else if (d->kind == 1) {
        print(p->fd, "  Defeat ordinary XP-bearing monsters anywhere in the realm.\n");
    } else {
        const struct hd_bounty_definition *b = hd_repeat_target(i, s->period);
        print(p->fd, "  Target: %s (%s)\n", b->boss, b->places[0]);
    }
}

static int hd_repeat_totals(creature *p, unsigned int *kista, unsigned int *ocean)
{
    struct hd_repeat_state s;
    unsigned int i;
    *kista = *ocean = 0;
    for (i = 0; i < HD_REPEAT_COUNT; ++i) {
        if (!hd_repeat_load(p, i, hd_repeat_period(i), &s)) return 0;
        if (!strcmp(hd_repeats[i].region, "Kista")) *kista += (unsigned int)s.earned;
        else *ocean += (unsigned int)s.earned;
    }
    return 1;
}

/* Return 1 when a repeatable command was consumed. */
static int hd_repeat_command(creature *p, cmd *c, const char *action)
{
    struct hd_repeat_state s;
    const struct hd_repeat_definition *d;
    unsigned int i;
    int here = p->parent_rom ? p->parent_rom->rom_num : 0;
    if (c->num == 2 && (!strcmp(action, "daily") || !strcmp(action, "weekly"))) {
        print(p->fd, "%s CONTRACTS (UTC reset)\n", !strcmp(action, "daily") ? "DAILY" : "WEEKLY");
        for (i = 0; i < HD_REPEAT_COUNT; ++i) {
            d = &hd_repeats[i];
            if ((d->kind == 2) != !strcmp(action, "weekly")) continue;
            if (!hd_repeat_load(p, i, hd_repeat_period(i), &s)) { hd_repeat_error(p); return 1; }
            print(p->fd, "%s - %s [%s]\n  %u/%u | %s | %u reputation\n",
                  d->id, d->title, s.claimed ? "claimed" : !s.accepted ? "available" :
                  s.progress == d->goal ? "ready to claim" : "active",
                  s.progress, d->goal, d->board_name, d->reward);
            hd_repeat_objective(p, i, &s);
        }
        return 1;
    }
    if (c->num != 3) return 0;
    for (i = 0; i < HD_REPEAT_COUNT; ++i)
        if (!strcmp(c->str[2], hd_repeats[i].id)) break;
    if (i == HD_REPEAT_COUNT) return 0;
    d = &hd_repeats[i];
    if (strcmp(action, "accept") && strcmp(action, "survey") && strcmp(action, "claim")) {
        hd_bounty_usage(p->fd); return 1;
    }
    if (!hd_bounty_hunter(p)) {
        print(p->fd, "Repeatable contracts require a living non-staff adventurer.\n"); return 1;
    }
    if (!hd_repeat_load(p, i, hd_repeat_period(i), &s)) { hd_repeat_error(p); return 1; }
    if (s.claimed) { print(p->fd, "Contract already claimed this period.\n"); return 1; }
    if (!strcmp(action, "accept")) {
        if (s.accepted) { print(p->fd, "Contract already accepted.\n"); return 1; }
        if (here != (int)d->board) { print(p->fd, "Visit the board at %s.\n", d->board_name); return 1; }
        s.accepted = 1;
    } else if (!s.accepted) {
        print(p->fd, "Accept this contract first.\n"); return 1;
    } else if (!strcmp(action, "survey")) {
        if (d->kind != 0) { print(p->fd, "This contract requires native monster defeats.\n"); return 1; }
        if (s.progress >= d->goal) { print(p->fd, "Return to the board to claim.\n"); return 1; }
        if (here != (int)hd_bounties[0].rooms[s.progress]) { hd_repeat_objective(p, i, &s); return 1; }
        ++s.progress;
    } else {
        if (here != (int)d->board) { print(p->fd, "Visit the board at %s.\n", d->board_name); return 1; }
        if (s.progress != d->goal) { print(p->fd, "Contract incomplete: %u/%u.\n", s.progress, d->goal); return 1; }
        if (s.earned > HD_REPEAT_LIMIT - d->reward) { hd_repeat_error(p); return 1; }
        s.claimed = 1; s.earned += d->reward;
    }
    if (!hd_repeat_save(p, i, &s)) { hd_repeat_error(p); return 1; }
    if (s.claimed) print(p->fd, "Contract complete: %s. Earned %u %s reputation.\n",
                         d->title, d->reward, d->region);
    else {
        print(p->fd, "%s: %s (%u/%u).\n", !strcmp(action, "accept") ? "Accepted" : "Checkpoint recorded",
              d->title, s.progress, d->goal);
        hd_repeat_objective(p, i, &s);
    }
    return 1;
}

static void hd_repeat_credit(creature *p, unsigned int i, creature *monster)
{
    const struct hd_repeat_definition *d = &hd_repeats[i];
    struct hd_repeat_state s;
    const struct hd_bounty_definition *b;
    if (!hd_repeat_load(p, i, hd_repeat_period(i), &s)) { hd_repeat_error(p); return; }
    if (!s.accepted || s.claimed || s.progress >= d->goal) return;
    if (d->kind == 2) {
        b = hd_repeat_target(i, s.period);
        if (monster->parent_rom->rom_num != (int)b->rooms[0] || strcmp(monster->name, b->boss)) return;
    }
    ++s.progress;
    if (!hd_repeat_save(p, i, &s)) { hd_repeat_error(p); return; }
    print(p->fd, "Bounty progress: %s (%u/%u).\n", d->title, s.progress, d->goal);
}

/* Ordinary kill credit is invoked once from the native monster death branch.
 * No player command calls this hook. A real replay must validate uniqueness. */
void hd_bounty_ordinary_defeated(creature *monster, creature *killer)
{
    const etag *entry;
    if (!monster || monster->type != MONSTER || !monster->parent_rom ||
        !killer || killer->parent_rom != monster->parent_rom ||
        F_ISSET(monster, MPERMT) || F_ISSET(monster, MTRADE) ||
        F_ISSET(monster, MDMFOL) || monster->experience <= 0 || !hd_bounty_hunter(killer)) return;
    for (entry = monster->first_enm; entry; entry = entry->next_tag)
        if (entry->damage > 0 && !strcmp(entry->enemy, killer->name)) break;
    if (entry) hd_repeat_credit(killer, 1, monster);
}

static void hd_repeat_elite_defeated(creature *boss, creature *killer, unsigned int index)
{
    /* The existing elite hook has already checked native identity and contribution. */
    hd_repeat_credit(killer, index < 4 ? 2 : 3, boss);
}
