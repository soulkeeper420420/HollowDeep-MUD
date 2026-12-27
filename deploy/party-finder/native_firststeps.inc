/* Personal, read-only onboarding. No automatic actions, completion flags,
 * rewards, world lookup, item names, or other-character information. */
static void hd_steps_health(const creature *p)
{
    if (p->hpmax <= 0 || p->hpcur < 0 || p->hpcur > p->hpmax ||
        p->mpmax < 0 || p->mpcur < 0 || p->mpcur > p->mpmax) {
        print(p->fd,"  Health/mana state unusual; check score before acting.\n");
        return;
    }
    print(p->fd,"  HP %d/%d | MP %d/%d\n",p->hpcur,p->hpmax,p->mpcur,p->mpmax);
    if (!p->hpcur) print(p->fd,"  No HP: do not start a fight. Follow the game's recovery instructions.\n");
    else if ((int)p->hpcur*2 <= p->hpmax)
        print(p->fd,"  Low HP: recover before starting another fight.\n");
    if (p->mpmax && !p->mpcur) print(p->fd,"  No mana: check spells and recover before casting.\n");
    if (F_ISSET(p,PPOISN)) print(p->fd,"  Poisoned: check effects and seek a cure.\n");
    if (F_ISSET(p,PBLIND)) print(p->fd,"  Blinded: recover your sight before exploring.\n");
}

static void hd_steps_gear(const creature *p)
{
    const object *weapon=p->ready[WIELD-1];
    if (p->class == MONK) {
        print(p->fd,"  Monk: check equipment for boots and follow help wield for your class.\n");
        if (!weapon && !p->ready[HELD-1]) print(p->fd,"  Wielded and held slots are empty; bare-handed combat is normal for Monks.\n");
    } else if (!weapon) {
        print(p->fd,"  No wielded item. Check inventory for a suitable weapon; use wield <keyword>.\n");
    }
    if (weapon) {
        if (weapon->wearflag != WIELD)
            print(p->fd,"  Wielded slot has unusual equipment; check equipment.\n");
        else if (weapon->shotscur <= 0)
            print(p->fd,"  Wielded item is spent or broken; inspect condition and help repair.\n");
        else print(p->fd,"  Wielded slot occupied. Check equipment and id for condition and restrictions.\n");
    }
    print(p->fd,"  inventory | equipment | id <keyword> | compare <keyword>\n");
    print(p->fd,"  wear <keyword> for armor; check requirements before equipping.\n");
}

static void hd_steps_combat(const creature *p)
{
    hd_steps_health(p);
    if (p->first_enm) print(p->fd,"  Enemy list not empty: pay attention to combat before using menus.\n");
    print(p->fd,"  look before moving; huntguide suggests documented encounters by level.\n");
    print(p->fd,"  kill <monster keyword> starts combat; do not assume a matching level guarantees a win.\n");
    print(p->fd,"  Read help flee before combat. Fleeing may drop your wielded weapon.\n");
    print(p->fd,"  After a kill: look, loot corpses, loot corpse <number>, get gold.\n");
    print(p->fd,"  Unattended monster corpses and dropped loot can expire; pick up gear promptly.\n");
}

static void hd_steps_magic(const creature *p)
{
    print(p->fd,"  spells lists available magic; skills lists class abilities; cooldowns shows reuse timers.\n");
    if (S_ISSET(p,SVIGOR)) print(p->fd,"  Your native spell flags include Vigor; read help vigor before healing.\n");
    if (S_ISSET(p,SBURNS)) print(p->fd,"  Your native spell flags include Burn; always name an enemy (cast burn <enemy>).\n");
    else print(p->fd,"  If you learn Burn, always name an enemy; omitting the target can harm you.\n");
    print(p->fd,"  Use effects for active wards; spells scrolls and help study for learning.\n");
    print(p->fd,"  Learned spells and clear timers do not guarantee a successful action.\n");
}

static void hd_steps_progress(const creature *p)
{
    print(p->fd,"  Use hclass progress for actual XP, fee and training readiness.\n");
    print(p->fd,"  hclass trainer lists known training halls; train only at a suitable trainer.\n");
    print(p->fd,"  journal available | bounty | bestiary: find quests and hunting goals.\n");
    print(p->fd,"  Use save before quit. If quit is refused, follow the displayed wait.\n");
}

static void hd_steps_party(const creature *p)
{
    print(p->fd,"  who lists visible players; say talks to the room; report shares your status there.\n");
    print(p->fd,"  hparty shows your roster. hparty finder | hparty events find other adventurers.\n");
    print(p->fd,"  Use tell to agree on a group, then follow; a listing or RSVP does not join a party.\n");
    print(p->fd,"  hparty readycheck: a leader can ask same-room members if they are ready.\n");
    print(p->fd,"  Check hparty for the current party reward rules; stay together.\n");
}

int hd_firststeps(creature *p,cmd *command)
{
    char token[5][32];
    int n;
    const char *topic;
    if (!p || !command || p->type != PLAYER || p->fd < 0 || p->fd >= PMAX ||
        p->level < 1 || F_ISSET(p,PALIAS)) return 0;
    n=words(command,token);
    if (n<1 || n>2) goto usage;
    topic=n==2 ? token[1] : "overview";
    if (strcmp(topic,"overview") && strcmp(topic,"gear") && strcmp(topic,"combat") &&
        strcmp(topic,"magic") && strcmp(topic,"progress") && strcmp(topic,"party")) goto usage;
    print(p->fd,"YOUR FIRST STEPS | Level %d\n",p->level);
    if (!strcmp(topic,"overview")) {
        hd_steps_health(p);
        hd_steps_gear(p);
        print(p->fd,"  Explore: look | huntguide | firststeps combat\n");
        print(p->fd,"  Magic: spells | skills | firststeps magic\n");
        print(p->fd,"  Advance: hclass progress | hclass trainer | firststeps progress\n");
        print(p->fd,"  Group: hparty | firststeps party\n");
        print(p->fd,"  Save: save before quit.\n");
    } else if (!strcmp(topic,"gear")) hd_steps_gear(p);
    else if (!strcmp(topic,"combat")) hd_steps_combat(p);
    else if (!strcmp(topic,"magic")) hd_steps_magic(p);
    else if (!strcmp(topic,"progress")) hd_steps_progress(p);
    else hd_steps_party(p);
    print(p->fd,"Guidance only; no actions taken or tutorial rewards.\n");
    print(p->fd,"firststeps | gear | combat | magic | progress | party\n");
    return 0;
usage:
    print(p->fd,"Use firststeps [gear|combat|magic|progress|party].\n");
    return 0;
}
