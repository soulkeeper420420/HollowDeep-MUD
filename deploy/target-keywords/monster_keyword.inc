/* Conservative first-display-word fallback. Included only in creature.c.
 * Leave EQUAL, native ordinal matching, names/keys and every other list alone.
 * The legacy player lookup includes first-character capitalization in many
 * command handlers; never let a new monster fallback intercept that match. */
static unsigned char hd_target_lower(unsigned char c)
{
    return c >= 'A' && c <= 'Z' ? (unsigned char)(c + ('a' - 'A')) : c;
}

static int hd_target_character(unsigned char c)
{
    c = hd_target_lower(c);
    return (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
           c == '-' || c == '\'';
}

/* Native display_rom hides dark rooms unless someone has light or the
 * player's race can see there. Re-use the existing light test; don't expose
 * monsters that the normal room listing hides. */
static int hd_target_room_visible(const creature *p, const room *r, int light)
{
    long hour;
    if (F_ISSET(p, PBLIND) || Time < 0) return 0;
    hour = Time % 24L;
    if (!F_ISSET(r, RDARKR) && !(F_ISSET(r, RDARKN) && (hour < 6 || hour > 20)))
        return 1;
    return light || p->race == ELF || p->race == DWARF;
}

static int hd_target_firstword(const creature *monster, const char *word, size_t n)
{
    size_t first = 0, second, i;
    const unsigned char *name = (const unsigned char *)monster->name;
    const size_t length = strnlen(monster->name, sizeof monster->name);
    if (length == sizeof monster->name) return 0;
    while (first < length && hd_target_character(name[first])) ++first;
    /* At least two display words; never turn an arbitrary substring, second
     * word or malformed control sequence into a new keyword. */
    if (first < n || first == length || name[first] != ' ') return 0;
    second = first;
    while (second < length && name[second] == ' ') ++second;
    if (second == length || !hd_target_character(name[second])) return 0;
    for (i = 0; i < n; ++i)
        if (hd_target_lower(name[i]) != hd_target_lower((unsigned char)word[i]))
            return 0;
    return 1;
}

static creature *hd_monster_firstword_fallback(creature *p, ctag *first,
                                               const char *word, int ordinal)
{
    room *r;
    ctag *node;
    creature *selected = NULL;
    char player_word[21];
    size_t n, i;
    unsigned count;
    int light, present = 0;

    if (!p || !first || !word || ordinal != 1 || p->type != PLAYER ||
        p->class < ASSASSIN || p->class >= CARETAKER || p->level < 1 ||
        p->fd < 0 || p->fd >= PMAX || Ply[p->fd].ply != p || p->hpcur <= 0 ||
        F_ISSET(p, PALIAS) || F_ISSET(p, PDMINV) || F_ISSET(p, PBLIND))
        return NULL;
    r = p->parent_rom;
    if (!r || r->rom_num <= 0 || p->rom_num != r->rom_num || r->first_mon != first)
        return NULL;

    n = strnlen(word, sizeof player_word);
    if (n < 2 || n >= sizeof player_word) return NULL;
    for (i = 0; i < n; ++i)
        if (!hd_target_character((unsigned char)word[i])) return NULL;
    memcpy(player_word, word, n + 1);
    if (player_word[0] >= 'a' && player_word[0] <= 'z')
        player_word[0] = (char)(player_word[0] - ('a' - 'A'));

    /* Require the ordinary requester in this exact room's player list.
     * Preserve any original player lookup that a command would attempt
     * after the monster list. Match the legacy visibility predicate exactly,
     * including hidden players who remain targetable by a legacy verb. */
    light = has_light(p) != 0;
    count = 0;
    for (node = r->first_ply; node; node = node->next_tag) {
        creature *other = node->crt;
        if (++count > PMAX) return NULL;
        if (!other || other->type != PLAYER || other->parent_rom != r ||
            other->rom_num != r->rom_num) return NULL;
        if (other == p) present = 1;
        if (has_light(other)) light = 1;
        if (!(other->class >= CARETAKER && F_ISSET(other, PDMINV)) &&
            (F_ISSET(p, PDINVI) || !F_ISSET(other, PINVIS)) &&
            (EQUAL(other, word) || EQUAL(other, player_word)))
            return NULL;
    }
    if (!present || !hd_target_room_visible(p, r, light)) return NULL;

    count = 0;
    for (node = first; node; node = node->next_tag) {
        creature *monster = node->crt;
        if (++count > 4096U) return NULL;
        /* A malformed or non-current room member should never produce a
         * novel lookup. Normal legacy matches were returned before here. */
        if (!monster) continue;
        if (monster->type != MONSTER || monster->parent_rom != r ||
            monster->rom_num != r->rom_num) return NULL;
        if (monster->hpcur <= 0 || F_ISSET(monster, MHIDDN) ||
            (monster->class >= CARETAKER && F_ISSET(monster, PDMINV)) ||
            (F_ISSET(monster, MINVIS) && !F_ISSET(p, PDINVI)))
            continue;
        if (!hd_target_firstword(monster, word, n)) continue;
        if (selected) return NULL; /* no ambiguous new match, even ordinal 1 */
        selected = monster;
    }
    return selected;
}
