/* Read-only public-discovery eligibility; never use hd_staff_can_chat here,
 * which emits a message to the character being queried. Do not let the
 * existing lazy directory creation become a Finder side effect. */
int hd_staff_party_finder_eligible(creature *player)
{
    struct staff_state state;
    unsigned long now = now_seconds();
    int index;
    if (!now || !load_staff_mode(&state, 0) || actor_role(&state, player) != HD_ROLE_PLAYER)
        return 0;
    index = entry_index(&state, player->name);
    return index < 0 || state.entries[index].muted_until <= now;
}

/* Spy is limited to verified Admin/Owner observing ordinary non-staff players. */
int hd_staff_spy_pair(creature *actor, creature *target)
{
    struct staff_state state;
    if (!actor || !target || actor == target || target->class >= CARETAKER ||
            !load_staff_mode(&state, 0)) return 0;
    return hd_staff_rank(actor_role(&state, actor)) >= hd_staff_rank(HD_ROLE_ADMIN) &&
           actor_role(&state, target) == HD_ROLE_PLAYER;
}
