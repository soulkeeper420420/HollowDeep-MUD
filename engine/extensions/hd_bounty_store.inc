/* Included after the reviewed native home store. Bounty state, carried gold
 * and XP share one character transaction, not an independent reward sidecar.
 */
#ifndef HD74_PRIVATE_NATIVE
#error "Bounties require the native atomic character store"
#endif
#include "hollowdeep_bounty.h"
#include <limits.h>
#include "hollowdeep_staff.h"
#include "hd_bounty_regional_wire.h"
#include <stdio.h>

extern struct { creature *ply; iobuf *io; extra *extr; } Ply[PMAX];
extern int hd_home_pending_reload(const creature *);

#define HD_BOUNTY_WIRE_WORDS 32U
#define HD_BOUNTY_MAGIC UINT32_C(0x48444231)
#define HD_BOUNTY_VERSION UINT32_C(1)

static const char *const bounty_receipt_ids[HD_BOUNTY_RECEIPTS] = {
    HD_BOUNTY_RECEIPT_0, HD_BOUNTY_RECEIPT_1,
    HD_BOUNTY_RECEIPT_2, HD_BOUNTY_RECEIPT_3
};

/* Stable catalogue-format invariants. Runtime selects targets and rewards;
 * these bounds prevent damaged saved counters becoming claimable work. */
static const unsigned bounty_required[HD_BOUNTY_CONTRACTS] = {6, 6, 6, 4, 4, 4, 1, 1, 1};

static uint32_t bounty_cycle_limit(unsigned id)
{
    return id <= 6U ? HD_BOUNTY_DAY_MAX : HD_BOUNTY_WEEK_MAX;
}

static void bounty_words(const struct hd_bounty_record *record,
                          uint32_t words[HD_BOUNTY_WIRE_WORDS])
{
    unsigned i, at = 0;
    memset(words, 0, sizeof(uint32_t) * HD_BOUNTY_WIRE_WORDS);
    words[at++] = HD_BOUNTY_MAGIC;
    words[at++] = HD_BOUNTY_VERSION;
    words[at++] = record->revision;
    words[at++] = record->active_id;
    words[at++] = record->active_cycle;
    words[at++] = record->progress;
    for (i = 0; i < HD_BOUNTY_CONTRACTS; ++i) words[at++] = record->last_claim[i];
    words[at++] = record->completed;
    words[at++] = record->reputation;
    for (i = 0; i < HD_BOUNTY_HISTORY; ++i) words[at++] = record->history_id[i];
    for (i = 0; i < HD_BOUNTY_HISTORY; ++i) words[at++] = record->history_day[i];
    words[at] = record->history_count;
}

static int bounty_same(const struct hd_bounty_record *left,
                        const struct hd_bounty_record *right)
{
    uint32_t a[HD_BOUNTY_WIRE_WORDS], b[HD_BOUNTY_WIRE_WORDS];
    bounty_words(left, a);
    bounty_words(right, b);
    return !memcmp(a, b, sizeof a) && left->redeemed == right->redeemed &&
        !memcmp(&left->local, &right->local, sizeof left->local);
}

int hd_bounty_record_valid(const struct hd_bounty_record *record)
{
    uint32_t words[HD_BOUNTY_WIRE_WORDS];
    unsigned i, claimed = 0;
    if (!record || record->active_id > HD_BOUNTY_CONTRACTS ||
        record->progress > HD_BOUNTY_PROGRESS_MAX ||
        record->history_count > HD_BOUNTY_HISTORY) return 0;
    if (!record->revision) {
        bounty_words(record, words);
        for (i = 2; i < HD_BOUNTY_WIRE_WORDS; ++i) if (words[i]) return 0;
        return 1;
    }
    if (!record->active_id) {
        if (record->active_cycle || record->progress) return 0;
    } else if (!record->active_cycle ||
               record->active_cycle > bounty_cycle_limit(record->active_id) ||
               record->progress > bounty_required[record->active_id - 1U] ||
               record->active_cycle <= record->last_claim[record->active_id - 1U]) return 0;
    if (record->history_count != (record->completed < HD_BOUNTY_HISTORY ?
                                   record->completed : HD_BOUNTY_HISTORY) ||
        record->reputation < record->completed ||
        (!record->completed && record->reputation)) return 0;
    for (i = 0; i < HD_BOUNTY_CONTRACTS; ++i) {
        if (record->last_claim[i] > bounty_cycle_limit(i + 1U)) return 0;
        if (record->last_claim[i]) ++claimed;
    }
    if (claimed > record->completed || (record->completed && !claimed)) return 0;
    for (i = 0; i < HD_BOUNTY_HISTORY; ++i) {
        if (i >= record->history_count) {
            if (record->history_id[i] || record->history_day[i]) return 0;
        } else if (!record->history_id[i] || record->history_id[i] > HD_BOUNTY_CONTRACTS ||
                   !record->history_day[i] || record->history_day[i] > HD_BOUNTY_DAY_MAX ||
                   !record->last_claim[record->history_id[i] - 1U] ||
                   (i && record->history_day[i] > record->history_day[i - 1U])) return 0;
    }
    return 1;
}

static int bounty_hex_word(const char *wire, uint32_t *out)
{
    uint32_t value = 0;
    unsigned i, digit;
    for (i = 0; i < 8U; ++i) {
        unsigned char c = (unsigned char)wire[i];
        if (c >= '0' && c <= '9') digit = (unsigned)(c - '0');
        else if (c >= 'a' && c <= 'f') digit = (unsigned)(c - 'a' + 10);
        else return 0;
        value = (value << 4) | digit;
    }
    *out = value;
    return 1;
}

static int bounty_from_receipts(const hd_receipt_set *set, struct hd_bounty_record *out)
{
    struct hd_bounty_record record;
    uint32_t words[HD_BOUNTY_WIRE_WORDS];
    unsigned i, j, found = 0, at = 2;
    int slot;
    const char *wire;
    memset(&record, 0, sizeof record);
    memset(words, 0, sizeof words);
    for (i = 0; i < HD_BOUNTY_RECEIPTS; ++i) {
        slot = hd79_mount_find(set, bounty_receipt_ids[i]);
        if (slot < 0) continue;
        ++found;
        wire = set->entries[slot].manifest_sha256;
        if (strnlen(wire, 65U) != 64U) return 0;
        for (j = 0; j < 8U; ++j)
            if (!bounty_hex_word(wire + j * 8U, &words[i * 8U + j])) return 0;
    }
    slot = hd79_mount_find(set, HD_REGIONAL_ID);
    if (!found && slot >= 0) return 0;
    if (!found) { *out = record; return 1; }
    if (found != HD_BOUNTY_RECEIPTS || words[0] != HD_BOUNTY_MAGIC ||
        words[1] != HD_BOUNTY_VERSION) return 0;
    record.revision = words[at++];
    record.active_id = words[at++];
    record.active_cycle = words[at++];
    record.progress = words[at++];
    for (i = 0; i < HD_BOUNTY_CONTRACTS; ++i) record.last_claim[i] = words[at++];
    record.completed = words[at++];
    record.reputation = words[at++];
    for (i = 0; i < HD_BOUNTY_HISTORY; ++i) record.history_id[i] = words[at++];
    for (i = 0; i < HD_BOUNTY_HISTORY; ++i) record.history_day[i] = words[at++];
    record.history_count = words[at++];
    while (at < HD_BOUNTY_WIRE_WORDS) if (words[at++]) return 0;
    if (!record.revision || !hd_bounty_record_valid(&record)) return 0;
    if (slot >= 0) {
        char copy[65];
        wire = set->entries[slot].manifest_sha256;
        if (strnlen(wire,65) != 64 || !bounty_hex_word(wire+40,&record.redeemed) ||
            record.redeemed > 63U) return 0;
        memcpy(copy,wire,65);
        memset(copy+40,'0',8);
        if (!hd_regional_decode(copy,64,record.reputation,&record.local)) return 0;
        for (i=0;i<6;i++)
            if ((record.redeemed & (1U<<i)) &&
                record.local.earned[i/2] < hd_service_catalog()[i].points) return 0;
    }
    *out = record;
    return 1;
}

static int bounty_to_receipts(hd_receipt_set *set, const struct hd_bounty_record *record)
{
    uint32_t words[HD_BOUNTY_WIRE_WORDS];
    char wire[65];
    unsigned i, j;
    int slot;
    if (!record->revision || !hd_bounty_record_valid(record)) return 0;
    bounty_words(record, words);
    for (i = 0; i < HD_BOUNTY_RECEIPTS; ++i) {
        for (j = 0; j < 8U; ++j)
            if (snprintf(wire + j * 8U, sizeof wire - j * 8U, "%08x",
                         (unsigned)words[i * 8U + j]) != 8) return 0;
        slot = hd79_mount_find(set, bounty_receipt_ids[i]);
        if (slot >= 0) memcpy(set->entries[slot].manifest_sha256, wire, sizeof wire);
        else if (hd_receipt_add(set, bounty_receipt_ids[i], wire)) return 0;
    }
    if (record->local.earned[0] || record->local.earned[1] || record->local.earned[2]) {
        char bits[9];
        if (!hd_regional_encode(&record->local,record->reputation,wire,sizeof wire) ||
            snprintf(bits,sizeof bits,"%08x",record->redeemed)!=8) return 0;
        memcpy(wire+40,bits,8);
        slot=hd79_mount_find(set,HD_REGIONAL_ID);
        if (slot>=0) memcpy(set->entries[slot].manifest_sha256,wire,sizeof wire);
        else if (hd_receipt_add(set,HD_REGIONAL_ID,wire)) return 0;
    }
    return 1;
}

/* The store does not choose contract rewards or targets. It does enforce that
 * a positive award accompanies exactly one claimed active contract, and that
 * accept/progress/abandon cannot rewrite completed contracts or reputation.
 */
static int bounty_transition(const struct hd_bounty_record *before,
                              const struct hd_bounty_record *after, long gold, long xp)
{
    unsigned i, history;
    if (gold < 0 || xp < 0 || before->revision == UINT32_MAX ||
        after->revision != before->revision + 1U) return 0;
    if (after->completed != before->completed) {
        if (!before->active_id ||
            before->progress != bounty_required[before->active_id - 1U] ||
            before->completed == UINT32_MAX ||
            after->completed != before->completed + 1U || after->active_id ||
            after->reputation <= before->reputation || gold <= 0 || xp <= 0) return 0;
        for (i = 0; i < HD_BOUNTY_CONTRACTS; ++i)
            if (after->last_claim[i] != (i == before->active_id - 1U ?
                                         before->active_cycle : before->last_claim[i])) return 0;
        history = before->history_count < HD_BOUNTY_HISTORY ?
                    before->history_count + 1U : HD_BOUNTY_HISTORY;
        if (after->history_count != history || after->history_id[0] != before->active_id ||
            !after->history_day[0]) return 0;
        for (i = 1; i < history; ++i)
            if (after->history_id[i] != before->history_id[i - 1U] ||
                after->history_day[i] != before->history_day[i - 1U]) return 0;
        return 1;
    }
    if (gold || xp || after->reputation != before->reputation ||
        after->history_count != before->history_count ||
        memcmp(after->last_claim, before->last_claim, sizeof before->last_claim) ||
        memcmp(after->history_id, before->history_id, sizeof before->history_id) ||
        memcmp(after->history_day, before->history_day, sizeof before->history_day)) return 0;
    if (!before->active_id) return after->active_id && !after->progress;
    if (!after->active_id) return 1;
    return after->active_id == before->active_id &&
           after->active_cycle == before->active_cycle && before->progress != UINT32_MAX &&
           after->progress == before->progress + 1U;
}

#include "hd_bounty_regional_prepare.inc"

int hd_bounty_read(const char *name, struct hd_bounty_record *out)
{
    unsigned char *raw;
    size_t used = 0, native = 0;
    hd_receipt_set set;
    struct hd_bounty_record record;
    int lock = -1, valid = 0;
    if (!out || !valid_name(name)) return 0;
    raw = malloc(HD_RAW_CAPACITY);
    if (!raw) return 0;
    lock = open(PLAYERPATH, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (lock >= 0 && !flock(lock, LOCK_SH) && !fsync(lock) &&
        !read_record(name, raw, &used, &native, &set) && native >= sizeof(creature) &&
        ((creature *)raw)->type == PLAYER && native_name(((creature *)raw)->name, name) &&
        bounty_from_receipts(&set, &record)) {
        *out = record;
        valid = 1;
    }
    if (lock >= 0) { flock(lock, LOCK_UN); close(lock); }
    free(raw);
    return valid;
}

int hd_bounty_update(creature *player, const struct hd_bounty_record *expected,
                     const struct hd_bounty_record *next, long gold, long xp)
{
    unsigned char *raw = NULL, *packed = NULL;
    creature snapshot, *disk;
    object *gift = NULL;
    otag *tag = NULL, **link;
    unsigned kind=0, mask;
    struct hd_regional_snapshot seen, locked, updated;
    hd_receipt_set set;
    struct hd_bounty_record current, proposed;
    otag tags[HD_HOME_NATIVE_INVENTORY_MAX];
    struct home_memory_walk walk;
    size_t used = 0, native = 0, total = 0, size;
    long long balance, experience;
    int lock = -1, length, written, outcome = HD_HOME_FAILURE;
    if (!player || !valid_name(player->name) || player->type != PLAYER ||
        (unsigned char)player->class >= CARETAKER || player->hpcur <= 0 ||
        player->fd < 0 || player->fd >= PMAX || Ply[player->fd].ply != player ||
        !Ply[player->fd].io || !Ply[player->fd].extr || hd_home_pending_reload(player) ||
        !expected || !next || !hd_bounty_record_valid(expected) ||
        expected->revision == UINT32_MAX || next->revision != expected->revision ||
        player->gold < 0 || player->experience < 0 ||
        player->gold > HD_BOUNTY_REWARD_LIMIT || player->experience > HD_BOUNTY_REWARD_LIMIT ||
        gold < 0 || xp < 0 ||
        gold > HD_BOUNTY_REWARD_LIMIT || xp > HD_BOUNTY_REWARD_LIMIT) return outcome;
    proposed = *next;
    proposed.revision = expected->revision + 1U;
    mask = expected->redeemed ^ next->redeemed;
    if (!hd_bounty_record_valid(&proposed) ||
        memcmp(&next->local,&expected->local,sizeof next->local)) return outcome;
    if (mask) {
        struct hd_bounty_record original = *next;
        original.redeemed = expected->redeemed;
        if (mask>32 || (mask & (mask-1)) || (expected->redeemed & mask) ||
            gold || xp || !bounty_same(&original,expected) ||
            player->class < ASSASSIN || hd_staff_role(player)!=HD_ROLE_PLAYER) return outcome;
        while ((1U<<kind)!=mask) ++kind;
        if (!player->parent_rom || player->parent_rom->rom_num != (int)hd_service_catalog()[kind].room ||
            expected->local.earned[kind/2]<hd_service_catalog()[kind].points) return outcome;
    } else if (!bounty_transition(expected,&proposed,gold,xp)) return outcome;
    balance = (long long)player->gold + gold;
    experience = (long long)player->experience + xp;
    if (balance > HD_BOUNTY_REWARD_LIMIT || experience > HD_BOUNTY_REWARD_LIMIT ||
        !home_live_walk(player, &walk)) return outcome;
    if (mask) {
        const struct hd_service_reward *item = &hd_service_catalog()[kind];
        long cap = 20L + 10L * player->strength;
        if (player->class == BARBARIAN) cap += 10L * player->level;
        if (walk.weight >= cap || walk.nodes >= HD_TREE_LIMIT) return outcome;
        gift=malloc(sizeof *gift);
        tag=malloc(sizeof *tag);
        if (!gift || !tag) goto done;
        memset(gift,0,sizeof *gift);
        snprintf(gift->name,sizeof gift->name,"%s",item->name);
        snprintf(gift->key[0],sizeof gift->key[0],"%s",item->key);
        snprintf(gift->key[1],sizeof gift->key[1],"%s",kind%2?"ring":"cloak");
        gift->type=ARMOR;
        gift->wearflag=kind%2?FINGER:BODY;
        gift->armor=kind%2?1:2;
        gift->shotscur=gift->shotsmax=100;
        gift->weight=1;
    }
    if (!home_snapshot(player,NULL,gift,&snapshot,tags) || native_size(&snapshot,&size)) goto done;
    snapshot.gold = (long)balance;
    snapshot.experience = (long)experience;
    raw = malloc(HD_RAW_CAPACITY);
    packed = malloc(HD_PLAYER_COMPRESSED_LIMIT);
    if (!raw || !packed) goto done;
    lock = open(PLAYERPATH, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (lock < 0 || flock(lock, LOCK_EX) < 0 ||
        read_record(player->name, raw, &used, &native, &set) || native < sizeof(creature)) goto done;
    disk = (creature *)raw;
    if (disk->type != PLAYER || !native_name(disk->name, player->name) ||
        disk->class != player->class || disk->level != player->level) {
        outcome = HD_HOME_CONFLICT;
        goto done;
    }
    if (!bounty_from_receipts(&set, &current)) goto done;
    if (!bounty_same(&current, expected)) {
        outcome = HD_HOME_CONFLICT;
        goto done;
    }
    if (!mask) {
        int present=hd79_mount_find(&set,HD_REGIONAL_ID)>=0;
        seen=(struct hd_regional_snapshot){*expected,expected->local,present};
        locked=(struct hd_regional_snapshot){current,current.local,present};
        if (!hd_regional_prepare(&seen,&locked,&proposed,gold,xp,&updated)) goto done;
        proposed.local=updated.regional;
    }
    if (!hd79_ad_spawn_idle_in(&set) || !bounty_to_receipts(&set, &proposed)) goto done;
    length = write_crt_to_mem((char *)raw, &snapshot, 0);
    if (length < 0 || (size_t)length != size ||
        hd_receipt_encode(raw, HD_RAW_CAPACITY, size, &set, &total)) goto done;
    length = hd_compress_bounded((char *)raw, (char *)packed, (int)total, HD_PLAYER_COMPRESSED_LIMIT);
    if (length < 1 || length > (int)HD_PLAYER_COMPRESSED_LIMIT) goto done;
    written = hd_atomic_player_snapshot(PLAYERPATH, player->name, packed, (size_t)length);
    if (written == HD_SNAPSHOT_OK) {
        if (gift) {
            gift->parent_crt=player;
            link=&player->first_obj;
            while (*link && !home_before(gift,(*link)->obj)) link=&(*link)->next_tag;
            tag->obj=gift;
            tag->next_tag=*link;
            *link=tag;
            tag=NULL;
            gift=NULL;
        }
        player->gold = snapshot.gold;
        player->experience = snapshot.experience;
        outcome = HD_HOME_OK;
    } else if (written == HD_SNAPSHOT_UNCERTAIN) outcome = HD_HOME_UNCERTAIN;
done:
    if (lock >= 0) { flock(lock, LOCK_UN); close(lock); }
    free(tag); free(gift);
    free(packed);
    free(raw);
    return outcome;
}
