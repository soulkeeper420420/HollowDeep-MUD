/* Included in hollowdeep.c after the existing Chronicle journal helpers.
 * Contract IDs, room order and journal suffixes are permanent save keys.
 * No gold, XP, items or combat credit are granted by this first phase. */
static const struct hd_bounty_definition {
    const char *id, *title, *region, *board_name, *suffix;
    unsigned int board, count, rooms[3];
    const char *places[3];
} hd_bounties[] = {
    {"kista-scout", "Ridge reconnaissance", "Kista", "Kista Stables",
     "bounty-kista-scout", 2002, 2, {8940, 8946, 0},
     {"Kista trailhead", "Old Survey Lookout", NULL}},
    {"oceancrest-watch", "Circle patrol", "Oceancrest", "Oceancrest Guild Registry",
     "bounty-oceancrest-watch", 8600, 3, {758, 760, 759},
     {"southeast rim", "south rim", "southwest rim"}}
};
#define HD_BOUNTY_COUNT (sizeof hd_bounties / sizeof hd_bounties[0])

static int hd_bounty_load(creature *p, unsigned int i, struct hd_state *s)
{
    const struct hd_bounty_definition *b = &hd_bounties[i];
    unsigned int j;
    if (!load_journal(p, s, b->suffix, 1U) ||
        s->room_count > b->count || (!s->accepted && s->room_count) ||
        (s->claimed && s->room_count != b->count)) return 0;
    for (j = 0; j < s->room_count; ++j)
        if (s->rooms[j] != b->rooms[j]) return 0;
    return 1;
}

static void hd_bounty_usage(int fd)
{
    print(fd, "Usage: bounty [active|history|rank|accept <id>|survey <id>|claim <id>]\n");
}

int hd_bounty(creature *p, cmd *c)
{
    struct hd_state states[HD_BOUNTY_COUNT];
    struct hd_state *s;
    const struct hd_bounty_definition *b;
    const char *action;
    unsigned int i, shown = 0, total = 0;
    int here, fd;
    if (!p || p->type != PLAYER || (fd = p->fd) < 0 || fd >= PMAX || !c) return 0;
    action = c->num > 1 ? c->str[1] : "list";
    if (c->num < 1 || c->num > 3) { hd_bounty_usage(fd); return 0; }
    for (i = 0; i < (unsigned int)c->num; ++i) {
        if (c->val[i] != 1) { hd_bounty_usage(fd); return 0; }
    }
    if ((c->num == 1 || c->num == 2) &&
        (!strcmp(action, "list") || !strcmp(action, "active") ||
         !strcmp(action, "history") || !strcmp(action, "rank"))) {
        /* Validate every record before presenting derived reputation. */
        for (i = 0; i < HD_BOUNTY_COUNT; ++i) {
            if (!hd_bounty_load(p, i, &states[i])) { storage_error(p); return 0; }
        }
        print(fd, "REGIONAL BOUNTY BOARDS\n");
        for (i = 0; i < HD_BOUNTY_COUNT; ++i) {
            s = &states[i]; b = &hd_bounties[i];
            total += s->claimed != 0;
            if (!strcmp(action, "rank")) {
                print(fd, "  %s: %u reputation - %s\n", b->region, s->claimed,
                      s->claimed ? "Recognized" : "Unranked");
                continue;
            }
            if (!strcmp(action, "active") && (!s->accepted || s->claimed)) continue;
            if (!strcmp(action, "history") && !s->claimed) continue;
            ++shown;
            print(fd, "%s - %s (%s) [%s]\n", b->id, b->title, b->region,
                  s->claimed ? "claimed" : !s->accepted ? "available" :
                  s->room_count == b->count ? "ready to claim" : "active");
            print(fd, "  %u/%u checkpoints | Board: %s | Reward: 1 reputation\n",
                  s->room_count, b->count, b->board_name);
            if (s->accepted && !s->claimed && s->room_count < b->count)
                print(fd, "  Next: %s\n", b->places[s->room_count]);
        }
        if (!strcmp(action, "rank")) print(fd, "Total regional reputation: %u\n", total);
        else if (!shown) print(fd, "No matching contracts.\n");
        return 0;
    }
    if (c->num != 3 || (strcmp(action, "accept") && strcmp(action, "survey") &&
        strcmp(action, "claim"))) { hd_bounty_usage(fd); return 0; }
    for (i = 0; i < HD_BOUNTY_COUNT; ++i)
        if (!strcmp(c->str[2], hd_bounties[i].id)) break;
    if (i == HD_BOUNTY_COUNT) { print(fd, "Unknown contract ID. Use bounty.\n"); return 0; }
    b = &hd_bounties[i]; s = &states[i];
    if (!hd_bounty_load(p, i, s)) { storage_error(p); return 0; }
    if (s->claimed) { print(fd, "Contract already claimed.\n"); return 0; }
    here = p->parent_rom ? p->parent_rom->rom_num : 0;
    if (!strcmp(action, "accept")) {
        if (s->accepted) { print(fd, "Contract already accepted.\n"); return 0; }
        if (here != (int)b->board) { print(fd, "Visit the board at %s.\n", b->board_name); return 0; }
        s->accepted = 1;
        if (!save_journal(p, s, b->suffix)) { storage_error(p); return 0; }
        print(fd, "Accepted: %s. Next: %s.\n", b->title, b->places[0]);
    } else if (!s->accepted) {
        print(fd, "Accept this contract first.\n");
    } else if (!strcmp(action, "survey")) {
        if (s->room_count == b->count) { print(fd, "All checkpoints complete. Return to %s.\n", b->board_name); return 0; }
        if (here != (int)b->rooms[s->room_count]) {
            print(fd, "Current checkpoint: %s.\n", b->places[s->room_count]); return 0;
        }
        s->rooms[s->room_count++] = (unsigned int)here;
        if (!save_journal(p, s, b->suffix)) { storage_error(p); return 0; }
        print(fd, "Checkpoint recorded: %u/%u.\n", s->room_count, b->count);
        if (s->room_count == b->count) print(fd, "Return to %s to claim.\n", b->board_name);
        else print(fd, "Next: %s.\n", b->places[s->room_count]);
    } else {
        if (here != (int)b->board) { print(fd, "Visit the board at %s.\n", b->board_name); return 0; }
        if (s->room_count != b->count) { print(fd, "Contract incomplete: %u/%u.\n", s->room_count, b->count); return 0; }
        s->claimed = 1;
        if (!save_journal(p, s, b->suffix)) { storage_error(p); return 0; }
        print(fd, "Contract complete: %s. Earned 1 %s reputation.\n", b->title, b->region);
    }
    return 0;
}
