extern void hd_train_voidrealm(creature *, creature *, int, int);

static creature *voidrealm_target(creature *p, cmd *command, int index)
{
    creature *m;
    if (command->num != index + 1) return NULL;
    m = find_crt(p, p->parent_rom->first_mon, command->str[index], command->val[index]);
    if (!m || m->type != MONSTER || m->hpcur < 1 || F_ISSET(m, MUNKIL) ||
        F_ISSET(m, MTRADE) || F_ISSET(m, MCHARM) || F_ISSET(m, MDMFOL) || m->following)
        return NULL;
    return m;
}

static int voidrealm_attack(creature *p, cmd *command, int how, int kind)
{
    static const int costs[] = {24, 8, 22};
    static const char *const names[] = {"harm", "drain-mana", "drain-soul"};
    int damage, transfer, rank;
    creature *m;
    if (!p || p->type != PLAYER || !p->parent_rom || p->hpcur <= 0) return 0;
    if (how == CAST && !S_ISSET(p, 67 + kind)) {
        print(p->fd, "You don't know that spell.\n");
        return 0;
    }
    m = voidrealm_target(p, command, 2);
    if (!m) {
        print(p->fd, "Choose a hostile monster here.\n");
        return 0;
    }
    if (kind == 1 && (m->mpcur <= 0 || p->mpcur >= p->mpmax)) {
        print(p->fd, "There is no mana to transfer.\n");
        return 0;
    }
    if (how == CAST && p->mpcur < costs[kind]) {
        print(p->fd, "Not enough magic points.\n");
        return 0;
    }
    F_CLR(p, PHIDDN);
    F_CLR(p, PINVIS);
    if (how == CAST) {
        p->mpcur -= costs[kind];
        if (spell_fail(p, how)) return 0;
    }
    add_enm_crt(p->name, m);
    rank = how == CAST ? mprofic(p, VOID_REALM) : 0;
    if (kind == 1) {
        transfer = MIN(14 + rank / 20, MIN(m->mpcur, p->mpmax - p->mpcur));
        if (F_ISSET(m, MRMAGI)) transfer /= 2;
        if (how == CAST) hd_train_voidrealm(p, m, transfer, MAX(m->hpmax, m->mpmax));
        m->mpcur -= transfer;
        p->mpcur += transfer;
        print(p->fd, "You drain %d MP from %m.\n", transfer, m);
        return 1;
    }
    if (kind == 0) damage = dice(4, 6, 24 + rank / 4);
    else damage = dice(3, 6, 15 + rank / 6);
    if (F_ISSET(m, MRMAGI))
        damage -= (damage * 2 * MIN(50, MAX(0, m->piety + m->intelligence))) / 100;
    damage = MIN(m->hpcur, damage);
    add_enm_dmg(p->name, m, damage);
    m->hpcur -= damage;
    print(p->fd, "Your %s hits %m for %d damage.\n", names[kind], m, damage);
    if (how == CAST) hd_train_voidrealm(p, m, damage, m->hpmax);
    if (kind == 2) {
        transfer = MIN(damage / 2, MAX(0, p->hpmax - p->hpcur));
        p->hpcur += transfer;
        print(p->fd, "You recover %d HP.\n", transfer);
    }
    if (m->hpcur < 1) {
        print(p->fd, "You killed %m.\n", m);
        die(m, p);
        return 2;
    }
    return 1;
}

int hd_harm(creature *p, cmd *c, int how) { return voidrealm_attack(p, c, how, 0); }
int hd_drain_mana(creature *p, cmd *c, int how) { return voidrealm_attack(p, c, how, 1); }
int hd_drain_soul(creature *p, cmd *c, int how) { return voidrealm_attack(p, c, how, 2); }
