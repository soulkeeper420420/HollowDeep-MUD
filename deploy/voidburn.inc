/* Monster-only timers. Never retain a pointer across combat rounds. */
static int voidburn_tick(creature *m, long now)
{
    lasttime *burn = &m->lasttime[43];
    const char *name = (const char *)&m->lasttime[40];
    creature *p = NULL;
    ctag *cp;
    etag *enemy;
    int damage;
    if (m->type != MONSTER || burn->misc <= 0 || now < burn->ltime) return 0;
    if (burn->interval < 1 || burn->interval > 3 || now > burn->ltime + 3 ||
        m->hpcur < 1 || F_ISSET(m, MUNKIL) || F_ISSET(m, MTRADE) ||
        F_ISSET(m, MCHARM) || F_ISSET(m, MDMFOL) || m->following ||
        !memchr(name, 0, 3 * sizeof(lasttime))) goto cancel;
    for (cp = m->parent_rom->first_ply; cp; cp = cp->next_tag) {
        if (cp->crt && !strcmp(cp->crt->name, name)) {
            p = cp->crt;
            break;
        }
    }
    if (!p || p->type != PLAYER || p->fd < 0 || p->hpcur < 1) goto cancel;
    for (enemy = m->first_enm; enemy; enemy = enemy->next_tag)
        if (!strcmp(enemy->enemy, p->name)) break;
    if (!enemy) goto cancel;
    damage = MIN(m->hpcur, burn->misc);
    burn->ltime = now + 2;
    if (--burn->interval == 0) memset(&m->lasttime[40], 0, 4 * sizeof(lasttime));
    add_enm_dmg(p->name, m, damage);
    m->hpcur -= damage;
    ANSI(p->fd, MAGENTA);
    print(p->fd, "Your voidburn sears %m for %d damage.\n", m, damage);
    ANSI(p->fd, WHITE);
    if (m->hpcur < 1) {
        print(p->fd, "You killed %m.\n", m);
        die(m, p);
        return 1;
    }
    return 0;
cancel:
    memset(&m->lasttime[40], 0, 4 * sizeof(lasttime));
    return 0;
}
