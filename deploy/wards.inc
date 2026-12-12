/* Ward state lives only in the connection's zero-initialized extra record. */
static extra *ward_state(creature *p)
{
    if (!p || p->type != PLAYER || p->fd < 0 || p->fd >= PMAX || Ply[p->fd].ply != p)
        return NULL;
    return Ply[p->fd].extr;
}

void hd_clear_wards(creature *p)
{
    extra *state = ward_state(p);
    if (state) {
        memset(state->ward_until, 0, sizeof state->ward_until);
        state->images = 0;
    }
}

static int ward_cast(creature *p, cmd *command, int how, int index)
{
    extra *state = ward_state(p);
    creature *recipient = p;
    long now = time(NULL);
    int cost = ward_table[index].cost;
    if (!state || p->hpcur < 1 || !p->parent_rom) return 0;
    if (how == CAST && !S_ISSET(p, 60 + index)) {
        print(p->fd, "You don't know that spell.\n");
        return 0;
    }
    if (index == 5) {
        if (command->num == 3) {
            command->str[2][0] = up(command->str[2][0]);
            recipient = find_crt(p, p->parent_rom->first_ply, command->str[2], command->val[2]);
        }
        if (!ward_state(recipient) || recipient->hpcur < 1 || !F_ISSET(recipient, PSILNC)) {
            print(p->fd, "Choose a silenced player here.\n");
            return 0;
        }
    } else if (command->num > 2) {
        print(p->fd, "Cast this ward on yourself without a target.\n");
        return 0;
    } else if (state->ward_until[index] > now) {
        print(p->fd, "That ward is already active.\n");
        return 0;
    }
    if (how == CAST) {
        if (p->mpcur < cost) {
            print(p->fd, "Not enough magic points.\n");
            return 0;
        }
        p->mpcur -= cost;
        if (spell_fail(p, how)) return 0;
    }
    if (index == 5) {
        F_CLR(recipient, PSILNC);
        memset(&recipient->lasttime[LT_SILNC], 0, sizeof recipient->lasttime[LT_SILNC]);
        print(recipient->fd, "Your voice returns!\n");
        if (recipient != p) print(p->fd, "You lift the silence.\n");
    } else {
        state->ward_until[index] = now + ward_table[index].duration;
        if (index == 3) state->images = 2;
        print(p->fd, "You invoke %s for %d seconds.\n", ward_table[index].name,
              ward_table[index].duration);
    }
    return 1;
}

/* Retaliation leaves a monster alive so its current combat turn can finish. */
static void backlash(creature *monster, creature *p, int amount)
{
    int dealt = MIN(amount, monster->hpcur - 1);
    if (dealt <= 0 || F_ISSET(monster, MUNKIL)) return;
    monster->hpcur -= dealt;
    print(p->fd, "Your ward deals %d damage to %m.\n", dealt, monster);
}

int hd_ward_melee(creature *monster, creature *p, int damage)
{
    extra *state = ward_state(p);
    long now = time(NULL);
    if (!state || damage <= 0 || monster->type != MONSTER || F_ISSET(monster, MDMFOL))
        return damage;
    if (state->ward_until[3] > now && state->images > 0) {
        if (--state->images == 0) state->ward_until[3] = 0;
        print(p->fd, "A mirror image shatters. %d remain.\n", state->images);
        return 0;
    }
    damage = hd_artifact_monster_hit(p, damage);
    if (damage > 0 && state->ward_until[2] > now) backlash(monster, p, MIN(damage, 8));
    return damage;
}

static int ward_magic(creature *caster, creature *p, int realm, int damage)
{
    extra *state = ward_state(p);
    long now = time(NULL);
    if (!state || damage <= 0 || caster->type != MONSTER || F_ISSET(caster, MDMFOL))
        return damage;
    if (state->ward_until[4] > now) {
        state->ward_until[4] = 0;
        print(p->fd, "Your ward reflects the spell.\n");
        backlash(caster, p, damage);
        return 0;
    }
    if ((realm == EARTH && state->ward_until[0] > now) ||
        (realm == WIND && state->ward_until[1] > now)) {
        print(p->fd, "Your ward softens the spell.\n");
        return damage - damage / 3;
    }
    return damage;
}
