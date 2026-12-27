/* Ephemeral, leader-initiated ready checks. Included by native_bridge.c.
 * Uses authenticated Finder session generations rather than saved names or FDs.
 * No player, group, world, reward or staff records are written. */
#define READY_MAX 8
#define READY_SECONDS 60

struct ready_member {
    int fd;
    uint64_t generation;
    unsigned char response; /* 0 pending, 1 ready, 2 not ready */
};
struct ready_check {
    uint64_t started;
    room *location;
    unsigned int count;
    struct ready_member members[READY_MAX];
};
static struct ready_check ready_checks[HD_FINDER_SESSIONS];
static uint64_t ready_last[HD_FINDER_SESSIONS], ready_generation[HD_FINDER_SESSIONS];

static int ready_clock(uint64_t *now)
{
#ifdef HOLLOWDEEP_READY_TEST_TIME
    extern uint64_t hd_ready_test_now;
    *now = hd_ready_test_now;
    return 1;
#else
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) || ts.tv_sec < 0) return 0;
    *now = (uint64_t)ts.tv_sec;
    return 1;
#endif
}

static int ready_identity(creature *p, int full)
{
    unsigned int level;
    int eligible;
    const struct hd_finder_session *s;
    if (!p || authenticated(p->fd) != p || !public_body(p) || F_ISSET(p, PBLIND)) return 0;
    s = &finder.slots[p->fd];
    if (!s->generation || strnlen(p->name, sizeof(p->name)) >= HD_FINDER_NAME_BYTES ||
        strcmp(s->name, p->name)) return 0;
    return !full || (read_slot(NULL, (unsigned int)p->fd, s->name, &level, &eligible) && eligible == 1);
}

/* The original direct-follow roster is authoritative. Require reciprocal
 * follower records and live authenticated slots; never show hidden identities. */
static int ready_roster(creature *leader, struct ready_check *out, int full)
{
    ctag *tag;
    unsigned int i, visits = 0;
    int fd;
    memset(out, 0, sizeof(*out));
    if (!ready_identity(leader, full) ||
        (leader->following && leader->following != leader)) return 0;
    out->location = leader->parent_rom;
    out->members[0].fd = leader->fd;
    out->members[0].generation = finder.slots[leader->fd].generation;
    out->count = 1;
    for (tag = leader->first_fol; tag; tag = tag->next_tag) {
        creature *m = tag->crt;
        if (++visits > PMAX || !m) return 0;
        if (m->type != PLAYER) continue; /* pets/monsters are not party members */
        if (!ready_identity(m, full) || m->following != leader ||
            m->parent_rom != out->location || out->count >= READY_MAX) return 0;
        for (i = 0; i < out->count; ++i)
            if (out->members[i].fd == m->fd) return 0;
        out->members[out->count].fd = m->fd;
        out->members[out->count++].generation = finder.slots[m->fd].generation;
    }
    /* A stale/incomplete linked list must not silently omit a player. */
    for (fd = 0; fd < Tablesize; ++fd) {
        creature *m = authenticated(fd);
        if (!m || m == leader || m->following != leader) continue;
        for (i = 1; i < out->count && out->members[i].fd != fd; ++i) {}
        if (i == out->count) return 0;
    }
    return out->count >= 2;
}

static int ready_valid(struct ready_check *check, uint64_t now, int full)
{
    struct ready_check current;
    unsigned int i, j;
    if (!check->count || now < check->started ||
        now - check->started >= READY_SECONDS ||
        !ready_roster(authenticated(check->members[0].fd), &current, full) ||
        current.location != check->location || current.count != check->count) return 0;
    for (i = 0; i < check->count; ++i) {
        for (j = 0; j < current.count; ++j)
            if (check->members[i].fd == current.members[j].fd &&
                check->members[i].generation == current.members[j].generation) break;
        if (j == current.count) return 0;
    }
    return 1;
}

static void ready_withdraw(int fd)
{
    unsigned int i, j;
    for (i = 0; i < HD_FINDER_SESSIONS; ++i)
        for (j = 0; j < ready_checks[i].count; ++j)
            if (ready_checks[i].members[j].fd == fd) {
                ready_checks[i].count = 0;
                break;
            }
}
static void ready_observe(void)
{
    unsigned int i;
    uint64_t now;
    int valid_time = ready_clock(&now);
    for (i = 0; i < HD_FINDER_SESSIONS; ++i)
        if (ready_checks[i].count && (!valid_time || !ready_valid(&ready_checks[i], now, 0)))
            ready_checks[i].count = 0;
}

static void ready_print(int fd, const char *text)
{
    print(fd, "%s", text, 0, 0, 0, 0, 0);
}

static void ready_status(int fd, const struct ready_check *c, uint64_t now)
{
    unsigned int i, ready = 0;
    char line[128];
    for (i = 0; i < c->count; ++i) if (c->members[i].response == 1) ++ready;
    snprintf(line, sizeof(line), "Ready check: %u/%u ready (%u seconds left).\n",
             ready, c->count, (unsigned int)(READY_SECONDS - (now - c->started)));
    ready_print(fd, line);
    for (i = 0; i < c->count; ++i) {
        const struct ready_member *m = &c->members[i];
        snprintf(line, sizeof(line), "  %.19s: %s\n", finder.slots[m->fd].name,
                 m->response == 1 ? "Ready" : m->response == 2 ? "Not ready" : "Pending");
        ready_print(fd, line);
    }
    if (ready == c->count) ready_print(fd, "Everyone is ready. Travel and combat remain manual.\n");
}

static int ready_command(creature *p, const char *line, size_t capacity)
{
    char verb[25], action[25], extra;
    struct ready_check *check, fresh;
    creature *leader;
    unsigned int i;
    uint64_t now;
    int words;
    if (strnlen(line, capacity) == capacity) return 0;
    words = sscanf(line, "%24s %24s %c", verb, action, &extra);
    if (words < 2 || strcmp(verb, "hparty") ||
        (strcmp(action, "readycheck") && strcmp(action, "ready") &&
         strcmp(action, "notready") && strcmp(action, "readystatus") &&
         strcmp(action, "readycancel"))) return 0;
    if (words != 2) {
        ready_print(p->fd, "Use hparty readycheck, ready, notready, readystatus or readycancel.\n");
        return 1;
    }
    if (!ready_clock(&now) || !ready_identity(p, 1)) {
        ready_print(p->fd, "Ready checks are available to eligible online adventurers only.\n");
        return 1;
    }
    leader = p->following && p->following != p ? p->following : p;
    if (authenticated(leader->fd) != leader) {
        ready_print(p->fd, "No active ready check for your party.\n");
        return 1;
    }
    check = &ready_checks[leader->fd];
    if (check->count && !ready_valid(check, now, 1)) check->count = 0;
    if (!strcmp(action, "readycheck")) {
        if (leader != p) {
            ready_print(p->fd, "Only the party leader may start a ready check.\n");
            return 1;
        }
        if (check->count) {
            ready_status(p->fd, check, now);
            return 1;
        }
        if (!ready_roster(leader, &fresh, 1)) {
            ready_print(p->fd, "Gather 2-8 eligible party members in the same room first.\n");
            return 1;
        }
        if (ready_generation[p->fd] == finder.slots[p->fd].generation &&
            (now < ready_last[p->fd] || now - ready_last[p->fd] < READY_SECONDS)) {
            ready_print(p->fd, "Wait 60 seconds between ready checks.\n");
            return 1;
        }
        ready_generation[p->fd] = finder.slots[p->fd].generation;
        ready_last[p->fd] = now;
        fresh.started = now;
        fresh.members[0].response = 1;
        *check = fresh;
        for (i = 1; i < check->count; ++i)
            ready_print(check->members[i].fd, "Your party leader started a ready check. Type hparty ready or hparty notready within 60 seconds.\n");
        ready_status(p->fd, check, now);
        return 1;
    }
    if (!check->count) {
        ready_print(p->fd, "No active ready check for your party.\n");
        return 1;
    }
    for (i = 0; i < check->count; ++i)
        if (check->members[i].fd == p->fd &&
            check->members[i].generation == finder.slots[p->fd].generation) break;
    if (i == check->count) {
        ready_print(p->fd, "No active ready check for your party.\n");
        return 1;
    }
    if (!strcmp(action, "readycancel")) {
        if (p != leader) ready_print(p->fd, "Only the party leader may cancel the ready check.\n");
        else {
            check->count = 0;
            ready_print(p->fd, "Ready check cancelled.\n");
        }
        return 1;
    }
    if (!strcmp(action, "ready")) check->members[i].response = 1;
    if (!strcmp(action, "notready")) check->members[i].response = 2;
    ready_status(p->fd, check, now);
    return 1;
}
