static creature *healing_leader(creature *p)
{
    int depth;
    for (depth = 0; p && p->type == PLAYER && p->following && depth < PMAX; depth++)
        p = p->following;
    return depth < PMAX && p && p->type == PLAYER ? p : NULL;
}

static int needs_room_heal(creature *p, creature *leader)
{
    return p && p->type == PLAYER && p->hpcur > 0 && p->hpcur < p->hpmax &&
           healing_leader(p) == leader;
}

int hd_room_heal(creature *p, cmd *command, int how)
{
    ctag *member;
    creature *leader, *target;
    int restored, count = 0;
    if (!p || p->type != PLAYER || !p->parent_rom || p->hpcur <= 0) return 0;
    if (p->class != CLERIC && p->class < CARETAKER) {
        print(p->fd, "Only clerics may cast room-heal.\n");
        return 0;
    }
    if (command->num != 2 || (how != CAST && how != SCROLL)) {
        print(p->fd, "Use room-heal without a target.\n");
        return 0;
    }
    if (how == CAST && !S_ISSET(p, 66)) {
        print(p->fd, "You don't know that spell.\n");
        return 0;
    }
    leader = healing_leader(p);
    if (!leader) return 0;
    for (member = p->parent_rom->first_ply; member; member = member->next_tag)
        if (needs_room_heal(member->crt, leader)) break;
    if (!member) {
        print(p->fd, "Nobody in your party here needs healing.\n");
        return 0;
    }
    if (how == CAST) {
        if (p->mpcur < 30) {
            print(p->fd, "Not enough magic points.\n");
            return 0;
        }
        p->mpcur -= 30;
        if (spell_fail(p, how)) return 0;
    }
    for (member = p->parent_rom->first_ply; member; member = member->next_tag) {
        target = member->crt;
        if (!needs_room_heal(target, leader)) continue;
        restored = MIN(40, target->hpmax - target->hpcur);
        target->hpcur += restored;
        print(target->fd, "Room-heal restores %d HP.\n", restored);
        count++;
    }
    print(p->fd, "Room-heal reached %d adventurer%s.\n", count, count == 1 ? "" : "s");
    return 1;
}
