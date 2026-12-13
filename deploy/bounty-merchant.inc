/* Reputation reward catalog and authorization. One-time earned gear is
 * delivered only by the native atomic character store. Reputation is not spent.
 * IDs and kind order are permanent receipt keys. */
static const struct hd_merchant_reward {
    const char *id, *name, *region, *board, *slot;
    unsigned int room, required, armor;
    int wear;
} hd_merchant_rewards[] = {
    {"trailguard", "Kista Trailguard Cloak", "Kista", "Kista Stables", "body",
     2002, 10, 2, BODY},
    {"ridge-seal", "Kista Ridgekeeper Seal", "Kista", "Kista Stables", "finger",
     2002, 20, 1, FINGER},
    {"saltwatch", "Oceancrest Saltwatch Mantle", "Oceancrest", "Oceancrest Guild Registry", "body",
     8600, 10, 2, BODY},
    {"tide-seal", "Oceancrest Tidekeeper Seal", "Oceancrest", "Oceancrest Guild Registry", "finger",
     8600, 20, 1, FINGER}
};
#define HD_MERCHANT_COUNT (sizeof hd_merchant_rewards / sizeof hd_merchant_rewards[0])
extern int hd_bounty_award(creature *, int);
extern int hd_bounty_award_reload(creature *);

static int hd_merchant_points(creature *p, unsigned int *kista, unsigned int *ocean)
{
    struct hd_state s;
    unsigned int i;
    if (!hd_repeat_totals(p, kista, ocean)) return 0;
    for (i = 0; i < HD_BOUNTY_COUNT; ++i) {
        if (!hd_bounty_load(p, i, &s)) return 0;
        if (s.claimed) {
            if (!strcmp(hd_bounties[i].region, "Kista")) *kista += hd_bounties[i].reward;
            else *ocean += hd_bounties[i].reward;
        }
    }
    return 1;
}

/* Returns 1 if eligible, otherwise zero. Rechecked by the private store. */
int hd_bounty_reward_allowed(creature *p, int kind)
{
    const struct hd_merchant_reward *r;
    unsigned int kista, ocean;
    if (kind < 0 || (unsigned int)kind >= HD_MERCHANT_COUNT ||
        !hd_bounty_hunter(p) || !p->parent_rom) return 0;
    r = &hd_merchant_rewards[kind];
    return p->parent_rom->rom_num == (int)r->room &&
        hd_merchant_points(p, &kista, &ocean) &&
        (!strcmp(r->region, "Kista") ? kista : ocean) >= r->required;
}

void hd_bounty_reward_item(int kind, object *item)
{
    const struct hd_merchant_reward *r;
    if (!item) return;
    memset(item, 0, sizeof *item);
    if (kind < 0 || (unsigned int)kind >= HD_MERCHANT_COUNT) return;
    r = &hd_merchant_rewards[kind];
    snprintf(item->name, sizeof item->name, "%s", r->name);
    snprintf(item->description, sizeof item->description, "%s",
             "A regional service reward from the HollowDeep bounty board.");
    snprintf(item->key[0], sizeof item->key[0], "%s", r->id);
    item->type = ARMOR;
    item->wearflag = r->wear;
    item->armor = r->armor;
    item->weight = 1;
    item->shotscur = item->shotsmax = 100;
    F_SET(item, ONOPRE);
}

/* Return native dispatch result, preserving DISCONNECT on uncertain saves. */
static int hd_merchant_command(creature *p, cmd *c, const char *action)
{
    const struct hd_merchant_reward *r;
    unsigned int i, kista, ocean, points;
    int result;
    if (!strcmp(action, "merchant") && c->num == 2) {
        if (!hd_merchant_points(p, &kista, &ocean)) {
            print(p->fd, "Merchant unavailable while reputation is checked.\n"); return 0;
        }
        print(p->fd, "REGIONAL REPUTATION MERCHANTS\n");
        for (i = 0; i < HD_MERCHANT_COUNT; ++i) {
            r = &hd_merchant_rewards[i];
            points = !strcmp(r->region, "Kista") ? kista : ocean;
            print(p->fd, "%s - %s | %s\n", r->id, r->name, r->board);
            print(p->fd, "  %u/%u reputation | %s | armor %u | %s\n",
                  points, r->required, r->slot, r->armor,
                  points >= r->required ? "rank eligible (receipt checked on redeem)" : "locked");
        }
        print(p->fd, "One reward per character/item. Reputation is retained.\n");
        print(p->fd, "Visit the issuing board: bounty redeem <id>.\n");
        return 0;
    }
    if (strcmp(action, "redeem") || c->num != 3) {
        hd_bounty_usage(p->fd); return 0;
    }
    for (i = 0; i < HD_MERCHANT_COUNT; ++i)
        if (!strcmp(c->str[2], hd_merchant_rewards[i].id)) break;
    if (i == HD_MERCHANT_COUNT) {
        print(p->fd, "Unknown merchant reward. Use bounty merchant.\n"); return 0;
    }
    r = &hd_merchant_rewards[i];
    if (!hd_bounty_hunter(p)) {
        print(p->fd, "Merchant rewards require a living non-staff adventurer.\n"); return 0;
    }
    if (!p->parent_rom || p->parent_rom->rom_num != (int)r->room) {
        print(p->fd, "Visit the merchant at %s.\n", r->board); return 0;
    }
    if (!hd_merchant_points(p, &kista, &ocean)) {
        print(p->fd, "Merchant unavailable while reputation is checked.\n"); return 0;
    }
    points = !strcmp(r->region, "Kista") ? kista : ocean;
    if (points < r->required) {
        print(p->fd, "Requires %u %s reputation; you have %u.\n", r->required, r->region, points); return 0;
    }
    result = hd_bounty_award(p, (int)i);
    if (result == -2 || result == -4) return hd_bounty_award_reload(p);
    if (result < 0) {
        print(p->fd, "Reward could not be saved. Check inventory and try again.\n"); return 0;
    }
    if (result > 0) print(p->fd, "You already redeemed this reward.\n");
    else print(p->fd, "You received %s. Your reputation is unchanged.\n", r->name);
    return 0;
}
