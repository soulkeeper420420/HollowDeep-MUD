/*
 * Voluntary new-life progression for the native HollowDeep character store.
 * The old live creature remains intact until ordinary disconnect cleanup.
 * Only the store publishes the staged reset and its incremented life count.
 */
#ifdef HD74_PRIVATE_NATIVE
/* The native store header includes the unguarded original mstruct.h. */
#include "hd_player_store.h"
#else
#include "mstruct.h"
#endif
#include "hollowdeep_remort.h"
#ifdef HD74_PRIVATE_NATIVE
#include "hd_remort_store.h"
#include "hd74_xp.h"
#endif
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

extern void print(int fd, const char *format, ...);
extern void output_buf(void);
extern void up_level(creature *player);
extern void compute_ac(creature *player);
extern void compute_thaco(creature *player);
extern int is_enm_crt(char *name, creature *other);

#define HD_REMORT_ITEMS 256U
#define HD_REMORT_DEPTH 32U

/* These are the existing character-creation racial adjustments, in
 * strength, dexterity, constitution, intelligence, piety order. */
static const signed char remort_race[13][HD_REMORT_STAT_COUNT] = {
    { 1, 0, 0, 0,-1}, {-1, 0,-1, 2, 0}, { 0, 0,-1, 1, 0},
    {-1, 1, 0, 0, 0}, { 0, 0, 1, 0, 0}, { 1,-1, 1,-1, 0},
    { 2, 0, 0,-1,-1}, {-1, 0, 0, 0, 1}, { 1, 0, 0,-1, 0},
    { 0, 0,-1, 0, 0}, { 1, 0, 0, 0,-1}, { 0, 0, 1, 1,-2},
    { 1, 0, 1,-2, 0}
};

static int remort_name(const char name[80])
{
    size_t i, length = strnlen(name, 80);
    if (length < 2 || length == 80) return 0;
    for (i = 0; i < length; ++i)
        if (!((name[i] >= 'A' && name[i] <= 'Z') ||
              (name[i] >= 'a' && name[i] <= 'z'))) return 0;
    return 1;
}

static unsigned remort_trainer(const room *location)
{
    unsigned result = 0, bit;
    if (!location) return 0;
    for (bit = 0; bit < 4; ++bit)
        result = result * 2U + (F_ISSET(location, RTRAIN + bit) ? 1U : 0U);
    return result;
}

/* Bound every traversed list before calling the original enemy lookup. */
static int remort_room_safe(const creature *player, const ctag *tag)
{
    unsigned members = 0;
    while (tag) {
        const etag *enemy;
        unsigned enemies = 0;
        if (++members > CMAX + PMAX || !tag->crt) return 0;
        for (enemy = tag->crt->first_enm; enemy; enemy = enemy->next_tag) {
            if (++enemies > CMAX + PMAX ||
                strnlen(enemy->enemy, sizeof(enemy->enemy)) == sizeof(enemy->enemy))
                return 0;
        }
        if (is_enm_crt((char *)player->name, tag->crt)) return 0;
        tag = tag->next_tag;
    }
    return 1;
}

/* 0 is sound inventory, 1 a reconnect-sensitive quest scroll, -1 damage.
 * Track objects across the entire tree, not just sibling-list cycles. */
static int remort_inventory(const creature *owner, const object *parent,
                            const otag *tag, unsigned depth,
                            const object **seen, unsigned *count)
{
    while (tag) {
        const object *item = tag->obj;
        unsigned i;
        int nested;
        if (!item || depth > HD_REMORT_DEPTH || *count >= HD_REMORT_ITEMS)
            return -1;
        for (i = 0; i < *count; ++i) if (seen[i] == item) return -1;
        if (item->parent_rom || item->parent_obj != parent ||
            item->parent_crt != (parent ? NULL : owner)) return -1;
        seen[(*count)++] = item;
        if (item->type == SCROLL && item->questnum) return 1;
        nested = remort_inventory(owner, item, item->first_obj, depth + 1,
                                   seen, count);
        if (nested) return nested;
        tag = tag->next_tag;
    }
    return 0;
}

/* Pure eligibility checks are repeated by the store's reset builder. */
static const char *remort_restriction(const creature *player)
{
    static const int temporary[] = {
        PBLESS, PHIDDN, PINVIS, PPROTE, PPOISN, PLIGHT, PHASTE, PDMAGI,
        PDINVI, PPRAYD, PPREPA, PLEVIT, PRFIRE, PFLYSP, PRMAGI, PKNOWA,
        PRCOLD, PBRWAT, PSSHLD, PDISEA, PBLIND, PFEARS, PSILNC, PCHARM, PALIAS,
        PSPYON, PDMINV
    };
    const object *seen[HD_REMORT_ITEMS];
    unsigned i, count = 0;
    int inventory;
    if (!player || player->type != PLAYER || !remort_name(player->name))
        return "Remort requires a valid player character.";
    if (player->class < ASSASSIN || player->class > MONK)
        return "Remort is available only to the ten adventuring classes.";
    if (player->level != HD_REMORT_LEVEL)
        return "Remort requires level 60 in your current life.";
    if (player->race < DWARF || player->race > GOBLIN)
        return "Remort cannot verify your race. Ask staff to inspect your character.";
    if (!F_ISSET(player, PSECOK))
        return "Remort approval is pending. Try again shortly.";
    if (player->gold < 0 || player->gold > 2147483647L ||
        player->experience < 0 || player->experience > 2147483647L || player->hpmax <= 0 ||
        player->hpcur <= 0 || player->hpcur > player->hpmax ||
        player->mpmax < 0 || player->mpcur < 0 || player->mpcur > player->mpmax)
        return "Remort requires a living character with valid health, mana, XP and gold.";
    if (!player->parent_rom || player->rom_num != player->parent_rom->rom_num ||
        remort_trainer(player->parent_rom) != (unsigned char)player->class)
        return "Remort must begin at your current class's training room. Use hclass trainer.";
    for (i = 0; i < MAXWEAR; ++i)
        if (player->ready[i]) return "Remort requires you to remove all worn and readied equipment first.";
    if (player->following || player->first_fol)
        return "Remort requires you to dismiss companions and stop following others first.";
    if (player->first_enm || !remort_room_safe(player, player->parent_rom->first_mon) ||
        !remort_room_safe(player, player->parent_rom->first_ply))
        return "Remort is unavailable during combat or while someone here is targeting you.";
    for (i = 0; i < sizeof(temporary) / sizeof(temporary[0]); ++i)
        if (F_ISSET(player, temporary[i]))
            return "Remort requires temporary spells, conditions and concealment to end first.";
    for (i = 0; i < 5; ++i)
        if (player->proficiency[i] < 0 || player->proficiency[i] >= 500000000L)
            return "Remort cannot safely read your weapon proficiency. Ask staff to inspect your character.";
    for (i = 0; i < 4; ++i)
        if (player->realm[i] < 0 || player->realm[i] >= 500000000L)
            return "Remort cannot safely read your magic realms. Ask staff to inspect your character.";
    inventory = remort_inventory(player, NULL, player->first_obj, 1, seen, &count);
    if (inventory == 1)
        return "Remort requires you to finish or remove temporary quest scrolls, including those inside containers.";
    if (inventory)
        return "Remort cannot verify your inventory. Ask staff to inspect it before trying again.";
    return NULL;
}

static int remort_choice_valid(const creature *live, const hd_remort_choice *choice)
{
    unsigned total = 0, i;
    long last_segment;
    if (!choice || choice->class_id < ASSASSIN || choice->class_id > MONK ||
        choice->class_id == (unsigned char)live->class) return 0;
    for (i = 0; i < HD_REMORT_STAT_COUNT; ++i) {
        if (choice->stats[i] < 3 || choice->stats[i] > 18) return 0;
        total += choice->stats[i];
    }
    if (total > HD_REMORT_STAT_TOTAL) return 0;
    /* Original profic() interpolates with a signed ELF32 long before the
     * division. Preserve the proficiency, but reject overflow in that math. */
    switch (choice->class_id) {
    case FIGHTER: last_segment = 934808L; break;
    case BARBARIAN: case PALADIN: case RANGER: case MONK:
        last_segment = 1549760L; break;
    case MAGE: last_segment = 2344760L; break;
    default: last_segment = 1949760L; break;
    }
    return live->proficiency[BLUNT] <= last_segment + 214748364L;
}

int hd_remort_build_reset(const creature *live, const hd_remort_choice *choice,
                         creature *staged)
{
    static const unsigned char daily_limits[6] = {5, 3, 3, 3, 1, 5};
    creature result;
    const signed char *adjust;
    unsigned i;
    if (!live || !staged || live == staged || remort_restriction(live) ||
        !remort_choice_valid(live, choice)) return -1;
    result = *live;
    adjust = remort_race[(unsigned char)live->race - 1];
    result.class = (char)choice->class_id;
    result.level = 0;
    result.experience = 0;
    result.hpmax = result.hpcur = result.mpmax = result.mpcur = 0;
    result.strength = (char)((int)choice->stats[0] + adjust[0]);
    result.dexterity = (char)((int)choice->stats[1] + adjust[1]);
    result.constitution = (char)((int)choice->stats[2] + adjust[2]);
    result.intelligence = (char)((int)choice->stats[3] + adjust[3]);
    result.piety = (char)((int)choice->stats[4] + adjust[4]);
    memset(result.spells, 0, sizeof(result.spells));
    for (i = 0; i < sizeof(daily_limits) / sizeof(daily_limits[0]); ++i) {
        result.daily[i].max = (char)daily_limits[i];
        if (result.daily[i].cur < 0) result.daily[i].cur = 0;
        if (result.daily[i].cur > result.daily[i].max)
            result.daily[i].cur = result.daily[i].max;
    }
    result.rom_num = HD_REMORT_START_ROOM;
    up_level(&result);
    compute_ac(&result);
    compute_thaco(&result);
    *staged = result;
    return 0;
}

#ifdef HD74_PRIVATE_NATIVE
extern int Tablesize;
extern struct {
    creature *ply;
    iobuf *io;
    extra *extr;
} Ply[PMAX];

static const char *remort_classes[] = {
    "None", "Assassin", "Barbarian", "Cleric", "Fighter", "Mage",
    "Paladin", "Ranger", "Thief", "Bard", "Monk"
};

struct remort_pending {
    int active, reload, life;
    const creature *owner;
    const iobuf *io;
    const extra *extr;
    dev_t socket_device;
    ino_t socket_inode;
    time_t issued;
    char name[80];
    char token[33];
    creature shown;
    hd_remort_choice choice;
};

static struct remort_pending remort_pending[PMAX];

static int remort_socket(const creature *player, struct stat *identity)
{
    int kind;
    socklen_t length = sizeof(kind);
    int fd = player ? player->fd : -1;
    if (fd < 0 || fd >= PMAX || fd >= Tablesize || Ply[fd].ply != player ||
        !Ply[fd].io || !Ply[fd].extr || Ply[fd].extr->alias_crt ||
        Ply[fd].extr->first_charm || fstat(fd, identity) || !S_ISSOCK(identity->st_mode))
        return 0;
    return getsockopt(fd, SOL_SOCKET, SO_TYPE, &kind, &length) == 0 &&
           length == sizeof(kind) && kind == SOCK_STREAM;
}

static const char *remort_record_restriction(const hd_remort_record *record)
{
    if (record->blocked == HD_REMORT_BLOCK_UNVERIFIED || record->remorts < 0)
        return "Remort needs a verified life record. Ask staff to review this legacy character; no life was changed.";
    switch (record->blocked) {
    case HD_REMORT_BLOCK_NONE: break;
    case HD_REMORT_BLOCK_ARCHETYPE:
        return "Remort is not yet available for Necromancer or Warlock identities.";
    case HD_REMORT_BLOCK_MOUNT:
        return "Remort requires you to dismount and stable every living owned mount first.";
    case HD_REMORT_BLOCK_COMPANION:
        return "Remort requires you to dismiss all active pets and conjured companions first.";
    case HD_REMORT_BLOCK_TRANSITION:
        return "Remort is blocked by an unfinished mount transition. Reconnect and ask staff if it remains blocked.";
    default:
        return "Remort could not verify your saved state. Ask staff to inspect it.";
    }
    if (record->remorts == INT_MAX)
        return "Remort cannot advance this life count further. Ask staff to inspect your character.";
    return NULL;
}

static const char *remort_ready(const creature *player, hd_remort_record *record,
                               struct stat *identity)
{
    const char *reason = remort_restriction(player);
    if (reason) return reason;
    if (!remort_socket(player, identity))
        return "Remort could not verify this player connection. Reconnect before trying again.";
    if (hd_store_remort_read(player->name, record) != HD_STORE_OK)
        return "Remort could not read your saved life record. Nothing was changed; ask staff to inspect it.";
    return remort_record_restriction(record);
}

static int remort_nonce(char token[33])
{
    static const char hex[] = "0123456789abcdef";
    unsigned char bytes[16];
    struct stat status;
    size_t used = 0, i;
    int fd = open("/dev/urandom", O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) return 0;
    if (fstat(fd, &status) || !S_ISCHR(status.st_mode)) {
        close(fd);
        return 0;
    }
    while (used < sizeof(bytes)) {
        ssize_t count = read(fd, bytes + used, sizeof(bytes) - used);
        if (count < 0 && errno == EINTR) continue;
        if (count <= 0) { close(fd); return 0; }
        used += (size_t)count;
    }
    if (close(fd)) return 0;
    for (i = 0; i < sizeof(bytes); ++i) {
        token[2*i] = hex[bytes[i] >> 4];
        token[2*i+1] = hex[bytes[i] & 15];
    }
    token[32] = '\0';
    return 1;
}

static int remort_word(const char *word, const char *expected)
{
    while (*word && *expected) {
        unsigned char c = (unsigned char)*word++;
        if (c >= 'A' && c <= 'Z') c = (unsigned char)(c + 'a' - 'A');
        if (c != (unsigned char)*expected++) return 0;
    }
    return !*word && !*expected;
}

static int remort_words(const cmd *command, char buffer[256], char *words[8])
{
    size_t length, i;
    char *cursor;
    int count = 0;
    if (!command) return -1;
    length = strnlen(command->fullstr, sizeof(command->fullstr));
    /* A full native buffer may already have been truncated upstream. */
    if (length >= sizeof(command->fullstr) - 1) return -1;
    for (i = 0; i < length; ++i) {
        unsigned char c = (unsigned char)command->fullstr[i];
        if ((c < 32 && c != '\t') || c == 127) return -1;
    }
    memcpy(buffer, command->fullstr, length + 1);
    cursor = buffer;
    while (*cursor) {
        char *start;
        while (*cursor == ' ' || *cursor == '\t') ++cursor;
        if (!*cursor) break;
        if (count == 8) return -1;
        start = words[count++] = cursor;
        while (*cursor && *cursor != ' ' && *cursor != '\t') ++cursor;
        if ((size_t)(cursor - start) > 32) return -1;
        if (*cursor) *cursor++ = '\0';
    }
    return count;
}

static int remort_number(const char *text, unsigned *out)
{
    unsigned result = 0;
    if (!*text) return 0;
    while (*text) {
        unsigned digit;
        if (*text < '0' || *text > '9') return 0;
        digit = (unsigned)(*text++ - '0');
        if (result > (18U - digit) / 10U) return 0;
        result = result * 10U + digit;
    }
    if (result < 3 || result > 18) return 0;
    *out = result;
    return 1;
}

static int remort_parse_choice(char *words[8], int count, hd_remort_choice *choice)
{
    unsigned class_id, i, total = 0;
    if (count != 3 && count != 8) return 0;
    for (class_id = ASSASSIN; class_id <= MONK; ++class_id) {
        const char *label = remort_classes[class_id];
        char lower[16];
        size_t position;
        for (position = 0; label[position]; ++position)
            lower[position] = label[position] >= 'A' && label[position] <= 'Z' ?
                              (char)(label[position] + 'a' - 'A') : label[position];
        lower[position] = '\0';
        if (remort_word(words[2], lower)) break;
    }
    if (class_id > MONK) return 0;
    choice->class_id = class_id;
    for (i = 0; i < HD_REMORT_STAT_COUNT; ++i) {
        if (count == 3) choice->stats[i] = 13;
        else if (!remort_number(words[i+3], &choice->stats[i])) return 0;
        total += choice->stats[i];
    }
    return total <= HD_REMORT_STAT_TOTAL;
}

static void remort_usage(int fd)
{
    print(fd, "Remort: remort status | remort preview <class> [STR DEX CON INT PIE]\n");
    print(fd, "Choose a different full class name: assassin, barbarian, cleric, fighter, mage, paladin, ranger, thief, bard, monk.\n");
    print(fd, "Base stats are 3..18 each, at most 65 total; omitted stats are 13 each. Your racial adjustments still apply.\n");
    print(fd, "Use remort cancel to discard a preview. Rebirth is an alias for remort.\n");
}

static int remort_status(creature *player)
{
    hd_remort_record record;
    struct stat identity;
    const char *reason;
    long xp, gold;
    int read_ok;
    if (!player || player->type != PLAYER || player->fd < 0 || player->fd >= PMAX) return 0;
    print(player->fd, "REMORT PROGRESSION\n");
    if (player->class >= ASSASSIN && player->class <= MONK)
        print(player->fd, "Current class: %s, level %d.\n", remort_classes[(unsigned char)player->class], player->level);
    read_ok = remort_name(player->name) && hd_store_remort_read(player->name, &record) == HD_STORE_OK;
    if (read_ok && record.remorts >= 0) {
        print(player->fd, "Completed remorts: %d. Current life: %s.\n", record.remorts,
              record.remorts ? "standard progression" : "first-life training discount");
        if (hd74_training_cost_for_remorts(player->level, record.remorts, &xp, &gold) == 0)
            print(player->fd, "Next level requires %ld total XP and %ld gold. Use hclass progress for training readiness.\n", xp, gold);
    } else print(player->fd, "Your saved life record could not be verified; remort is unavailable.\n");
    reason = remort_restriction(player);
    if (!reason && !remort_socket(player, &identity))
        reason = "Remort could not verify this connection. Reconnect before trying again.";
    if (!reason && !read_ok)
        reason = "Remort needs a readable verified life record. Ask staff to inspect it.";
    if (!reason) reason = remort_record_restriction(&record);
    if (reason) print(player->fd, "%s\n", reason);
    else print(player->fd, "Ready: remort preview <class>\n");
    print(player->fd, "A new life starts at level 1 with 0 XP, chosen class/stats, starting HP/MP and an empty spellbook.\n");
    print(player->fd, "Keep your gold, possessions, race, memberships, quest progress, weapon proficiencies and magic realms. No remort gold fee.\n");
    remort_usage(player->fd);
    return 0;
}

/* Natural HP/MP recovery and timer ticks do not invalidate a preview.
 * Compare every displayed advancement field and the original trainer. */
static int remort_unchanged(const creature *player, const creature *shown)
{
    return player->class == shown->class && player->level == shown->level &&
           player->race == shown->race && player->experience == shown->experience &&
           player->gold == shown->gold && player->strength == shown->strength &&
           player->dexterity == shown->dexterity && player->constitution == shown->constitution &&
           player->intelligence == shown->intelligence && player->piety == shown->piety &&
           player->hpmax == shown->hpmax && player->mpmax == shown->mpmax &&
           player->alignment == shown->alignment &&
           player->rom_num == shown->rom_num && player->parent_rom == shown->parent_rom &&
           !memcmp(player->flags, shown->flags, sizeof(player->flags)) &&
           !memcmp(player->quests, shown->quests, sizeof(player->quests)) &&
           !memcmp(player->spells, shown->spells, sizeof(player->spells)) &&
           !memcmp(player->proficiency, shown->proficiency, sizeof(player->proficiency)) &&
           !memcmp(player->realm, shown->realm, sizeof(player->realm));
}

static int remort_preview(creature *player, const hd_remort_choice *choice)
{
    hd_remort_record record;
    struct stat identity;
    struct remort_pending prepared;
    creature staged;
    const char *reason;
    unsigned i, known = 0;
    reason = remort_ready(player, &record, &identity);
    if (reason) { print(player->fd, "%s\n", reason); return 0; }
    if (hd_remort_build_reset(player, choice, &staged)) {
        print(player->fd, "Remort preview requires a different playable class and valid starting stats; unsupported proficiency must be inspected by staff.\n");
        return 0;
    }
    memset(&prepared, 0, sizeof(prepared));
    prepared.issued = time(NULL);
    if (prepared.issued == (time_t)-1 || !remort_nonce(prepared.token)) {
        print(player->fd, "Remort could not create a secure confirmation. Nothing was changed; try again later.\n");
        return 0;
    }
    prepared.active = 1;
    prepared.owner = player;
    prepared.io = Ply[player->fd].io;
    prepared.extr = Ply[player->fd].extr;
    prepared.socket_device = identity.st_dev;
    prepared.socket_inode = identity.st_ino;
    prepared.life = record.remorts;
    prepared.choice = *choice;
    prepared.shown = *player;
    memcpy(prepared.name, player->name, sizeof(prepared.name));
    remort_pending[player->fd] = prepared;
    for (i = 0; i < sizeof(player->spells) * 8U; ++i)
        if (S_ISSET(player, i)) ++known;
    print(player->fd, "REMORT PREVIEW - %s to %s; completed remorts %d to %d.\n",
          remort_classes[(unsigned char)player->class], remort_classes[choice->class_id],
          record.remorts, record.remorts + 1);
    print(player->fd, "Reset: level %d to 1; XP %ld to 0; %u known spells to an empty spellbook.\n",
          player->level, player->experience, known);
    print(player->fd, "Base stats STR DEX CON INT PIE: %u %u %u %u %u.\n",
          choice->stats[0], choice->stats[1], choice->stats[2], choice->stats[3], choice->stats[4]);
    /* Native print accepts at most six substitutions per call. */
    print(player->fd, "After racial adjustments: %d %d %d %d %d.\n",
          staged.strength, staged.dexterity, staged.constitution, staged.intelligence, staged.piety);
    print(player->fd, "Starting HP %d, MP %d; AC %d, THAC0 %d.\n",
          staged.hpmax, staged.mpmax, staged.armor, staged.thaco);
    print(player->fd, "Keep all %ld gold, possessions, race, memberships, quest progress, weapon proficiencies and magic realms.\n", player->gold);
    print(player->fd, "Preferences and cooldowns stay. Daily limits return to starting limits; remaining uses are capped, never replenished.\n");
    print(player->fd, "No gold fee. Start again in the starting room with standard life training costs.\n");
    print(player->fd, "Confirmation saves the new life and disconnects you to reload it. This preview expires in 120 seconds and is single-use.\n");
    print(player->fd, "To confirm: remort confirm %s\n", prepared.token);
    print(player->fd, "To cancel: remort cancel\n");
    return 0;
}

static int remort_reload(struct remort_pending *pending, int fd, int result)
{
    /* The copied name stays valid through free_crt. This fence is installed
     * after the transaction, or after detecting a changed saved life. */
    pending->reload = 1;
    if (result == HD_STORE_OK)
        print(fd, "Remort saved. Reconnect to begin your new life.\n");
    else if (result == HD_REMORT_STORE_CONFLICT)
        print(fd, "Your saved character changed. Reconnect before trying again.\n");
    else
        print(fd, "Remort could not be confirmed. Reconnect before trying again.\n");
    output_buf();
    return DISCONNECT;
}

static int remort_confirm(creature *player, const char *token)
{
    struct remort_pending *pending = &remort_pending[player->fd];
    struct stat identity;
    hd_remort_record record;
    creature staged;
    const char *reason;
    time_t now;
    size_t i;
    int result;
    if (!pending->active) {
        print(player->fd, "Remort has no active preview on this connection. Start a new remort preview.\n");
        return 0;
    }
    /* Consume before any validation or store call: even definite failure
     * requires a new preview, and uncertain outcomes can never be retried. */
    pending->active = 0;
    now = time(NULL);
    if (strlen(token) != 32) goto invalid;
    for (i = 0; i < 32; ++i)
        if (!((token[i] >= '0' && token[i] <= '9') || (token[i] >= 'a' && token[i] <= 'f'))) goto invalid;
    if (memcmp(token, pending->token, 32) || now == (time_t)-1 ||
        now < pending->issued || difftime(now, pending->issued) >= HD_REMORT_CONFIRM_SECONDS ||
        pending->owner != player || strcmp(pending->name, player->name) ||
        !remort_socket(player, &identity) || pending->io != Ply[player->fd].io ||
        pending->extr != Ply[player->fd].extr || pending->socket_device != identity.st_dev ||
        pending->socket_inode != identity.st_ino || !remort_unchanged(player, &pending->shown))
        goto invalid;
    /* Check readable life drift before eligibility blockers: saving the old
     * live character on normal quit could otherwise overwrite a newer life. */
    if (hd_store_remort_read(player->name, &record) != HD_STORE_OK) {
        print(player->fd, "Remort could not read your saved life record. Nothing was changed; ask staff to inspect it.\n");
        return 0;
    }
    if (record.remorts >= 0 && record.remorts != pending->life)
        return remort_reload(pending, player->fd, HD_REMORT_STORE_CONFLICT);
    reason = remort_restriction(player);
    if (!reason) reason = remort_record_restriction(&record);
    if (reason) { print(player->fd, "%s Start a fresh remort preview when ready.\n", reason); return 0; }
    result = hd_store_remort(player->name, player, &pending->choice, pending->life, &staged);
    if (result == HD_STORE_FAILURE) {
        print(player->fd, "Remort was not saved. Your character is unchanged.\n");
        return 0;
    }
    return remort_reload(pending, player->fd, result);
invalid:
    print(player->fd, "Remort confirmation is invalid, expired or no longer matches this character. Start a fresh remort preview.\n");
    return 0;
}
#endif

int hd_remort_pending_reload(const creature *player)
{
#ifdef HD74_PRIVATE_NATIVE
    int fd = player ? player->fd : -1;
    return fd >= 0 && fd < PMAX && remort_pending[fd].reload &&
           remort_pending[fd].owner == player;
#else
    (void)player;
    return 0;
#endif
}

int hd_remort_blocks_save(const char *name)
{
#ifdef HD74_PRIVATE_NATIVE
    int fd;
    if (!name) return 0;
    for (fd = 0; fd < PMAX; ++fd)
        if (remort_pending[fd].reload && !strcmp(remort_pending[fd].name, name)) return 1;
#else
    (void)name;
#endif
    return 0;
}

void hd_remort_forget(int fd)
{
#ifdef HD74_PRIVATE_NATIVE
    if (fd >= 0 && fd < PMAX) memset(&remort_pending[fd], 0, sizeof(remort_pending[fd]));
#else
    (void)fd;
#endif
}

int hd_remort(creature *player, cmd *command)
{
#ifdef HD74_PRIVATE_NATIVE
    char buffer[256], *words[8];
    hd_remort_choice choice;
    int count;
    if (!player || player->type != PLAYER) return 0;
    if (hd_remort_pending_reload(player)) return DISCONNECT;
    if (player->fd < 0 || player->fd >= PMAX || !remort_name(player->name)) return 0;
    count = remort_words(command, buffer, words);
    if (count < 1 || (!remort_word(words[0], "remort") && !remort_word(words[0], "rebirth"))) {
        remort_pending[player->fd].active = 0;
        remort_usage(player->fd);
        return 0;
    }
    if (count == 1 || (count == 2 && remort_word(words[1], "status")))
        return remort_status(player);
    if (count == 2 && remort_word(words[1], "cancel")) {
        hd_remort_forget(player->fd);
        print(player->fd, "Remort preview canceled. Your character is unchanged.\n");
        return 0;
    }
    if (count >= 2 && remort_word(words[1], "preview")) {
        hd_remort_forget(player->fd);
        if (remort_parse_choice(words, count, &choice)) return remort_preview(player, &choice);
        remort_usage(player->fd);
        return 0;
    }
    if (count >= 2 && remort_word(words[1], "confirm")) {
        if (count == 3) return remort_confirm(player, words[2]);
        remort_pending[player->fd].active = 0;
    }
    remort_usage(player->fd);
    return 0;
#else
    (void)command;
    if (player && player->type == PLAYER)
        print(player->fd, "Remort is unavailable in this build; it requires the native atomic life store. No character was changed.\n");
    return 0;
#endif
}

int hd_remort_progress(creature *player, cmd *command)
{
#ifdef HD74_PRIVATE_NATIVE
    (void)command;
    if (hd_remort_pending_reload(player)) return DISCONNECT;
    return remort_status(player);
#else
    return hd_remort(player, command);
#endif
}
