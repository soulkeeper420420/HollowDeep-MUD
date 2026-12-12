/* Keep the native creature layout. For players only, the last three
 * monster loot slots encode a version tag and a bounded realm XP total.
 * Player carry[0] is reserved for the flee threshold. */
#define VOID_REALM_V1 0x4151
#define VOID_REALM_LIMIT 10000000L

long hd_voidrealm_xp(creature *p)
{
    long points;
    if (!p || p->type != PLAYER || p->carry[7] != VOID_REALM_V1 ||
        p->carry[8] < 0 || p->carry[9] < 0) return 0;
    points = (long)p->carry[8] * 32768L + p->carry[9];
    return MIN(points, VOID_REALM_LIMIT);
}

void hd_train_voidrealm(creature *p, creature *monster, int amount, int maximum)
{
    long points, earned;
    int before, after;
    if (!p || p->type != PLAYER || !monster || monster->type != MONSTER ||
        monster->experience <= 0 || amount <= 0 || maximum <= 0) return;
    if (p->carry[7] != VOID_REALM_V1 && (p->carry[7] || p->carry[8] || p->carry[9])) return;
    before = mprofic(p, VOID_REALM);
    points = hd_voidrealm_xp(p);
    earned = (long)(((long long)MIN(amount, maximum) * monster->experience) / maximum);
    points += MIN(VOID_REALM_LIMIT - points, MAX(1L, earned));
    p->carry[7] = VOID_REALM_V1;
    p->carry[8] = points / 32768L;
    p->carry[9] = points % 32768L;
    after = mprofic(p, VOID_REALM);
    if (after > before) print(p->fd, "Void proficiency rises to %d%%.\n", after);
}
