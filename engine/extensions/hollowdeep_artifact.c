/* Artifact Night has one persistent realm claim per artifact. */
#include "mstruct.h"
#include "hollowdeep_artifact.h"
#include "hollowdeep_staff.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

extern void print(int fd, const char *format, ...);
extern void broadcast(const char *format, ...);
extern creature *find_who(char *name);

#define NAME_BYTES 20
#define TIME_MAX 2147483647UL
#define ARM_SECONDS 30
enum { MANTLE, SIGNET, LEDGER };
enum { AVAILABLE, RESERVED, CLAIMED };

static const struct artifact_info {
    const char *key, *name, *mark, *boss, *location, *ability;
    int room, monster, slot;
    unsigned cooldown;
} artifacts[HD_ARTIFACT_COUNT] = {
    {"mantle", "Cinderwake Mantle", "hdartifact-mantle", "the crypt keeper", "The Crypt",
     "Arm a ward for the next monster melee hit during your casting recovery.", 1392, 154, BODY, 3600},
    {"signet", "Oathglass Signet", "hdartifact-signet", "pirate captain", "The Widow Maker Aft Deck",
     "Take up to half of a nearby party member's next monster melee hit.", 967, 319, FINGER, 3600},
    {"ledger", "Ledger of Lost Roads", "hdartifact-ledger", "paranoid wizard", "Wizard's Lair",
     "Reveal one searchable secret exit in your current room.", 3088, 331, HELD, 86400}
};

struct claim { int status; char holder[NAME_BYTES]; unsigned long next_use; };
struct event { unsigned long until; struct claim claims[HD_ARTIFACT_COUNT]; };
struct ward { unsigned long start, until; int fd; char target[NAME_BYTES]; };
static struct ward wards[2];

static unsigned long artifact_time(void)
{
#ifdef HD_ARTIFACT_TEST_TIME
    extern long hd_artifact_test_now(void);
    long now = hd_artifact_test_now();
#else
    time_t now = time(NULL);
#endif
    return now > 0 && (unsigned long)now <= TIME_MAX ? (unsigned long)now : 0;
}

static int name_valid(const char *name)
{
    size_t i, n = strnlen(name, NAME_BYTES);
    if (n < 3 || n >= NAME_BYTES || name[0] < 'A' || name[0] > 'Z') return 0;
    for (i = 1; i < n; i++) if (name[i] < 'a' || name[i] > 'z') return 0;
    return 1;
}

static int adventurer(const creature *player)
{
    return player && player->type == PLAYER && player->class < CARETAKER &&
           player->fd >= 0 && player->hpcur > 0 && name_valid(player->name);
}

static int load_event(struct event *event)
{
    int fd, i, ok = 0;
    FILE *file;
    char prefix[24], extra;
    memset(event, 0, sizeof(*event));
    for (i = 0; i < HD_ARTIFACT_COUNT; i++) strcpy(event->claims[i].holder, "-");
    fd = hd_staff_open_data(HD_ARTIFACT_FILE);
    if (fd < 0) return fd == -1;
    file = fdopen(fd, "r");
    if (!file) { close(fd); return 0; }
    if (fscanf(file, "%23s %lu", prefix, &event->until) != 2 ||
        strcmp(prefix, "HOLLOWDEEP_ARTIFACTS1") || event->until > TIME_MAX) goto done;
    for (i = 0; i < HD_ARTIFACT_COUNT; i++) {
        struct claim *claim = &event->claims[i];
        if (fscanf(file, "%d %19s %lu", &claim->status, claim->holder, &claim->next_use) != 3 ||
            claim->status < AVAILABLE || claim->status > CLAIMED || claim->next_use > TIME_MAX ||
            (claim->status != CLAIMED && claim->next_use) ||
            (claim->status == AVAILABLE ? strcmp(claim->holder, "-") : !name_valid(claim->holder))) goto done;
    }
    ok = fscanf(file, " %c", &extra) == EOF && !ferror(file);
done:
    return fclose(file) == 0 && ok;
}

static int save_event(const struct event *event)
{
    char data[256];
    const struct claim *c = event->claims;
    int size = snprintf(data, sizeof(data), "HOLLOWDEEP_ARTIFACTS1 %lu\n%d %s %lu\n%d %s %lu\n%d %s %lu\n",
                        event->until, c[0].status, c[0].holder, c[0].next_use,
                        c[1].status, c[1].holder, c[1].next_use,
                        c[2].status, c[2].holder, c[2].next_use);
    return size > 0 && size < (int)sizeof(data) &&
           hd_staff_write_data(HD_ARTIFACT_FILE, data, (unsigned long)size) && hd_staff_sync_data();
}

int hd_artifact_kind(const object *item)
{
    int i;
    if (!item || item->type != ARMOR) return -1;
    for (i = 0; i < HD_ARTIFACT_COUNT; i++)
        if (!strncmp(item->key[2], artifacts[i].mark, sizeof item->key[2]) &&
            !strncmp(item->name, artifacts[i].name, sizeof item->name)) return i;
    return -1;
}

void hd_artifact_item(int kind, object *item)
{
    const struct artifact_info *info = &artifacts[kind];
    memset(item, 0, sizeof(*item));
    strcpy(item->name, info->name);
    strcpy(item->description, "A rare artifact from HollowDeep's Artifact Night.");
    strcpy(item->key[0], info->key);
    strcpy(item->key[2], info->mark);
    item->weight = 1;
    item->type = ARMOR;
    item->wearflag = info->slot;
    item->shotscur = item->shotsmax = 100;
    item->armor = kind == MANTLE ? 2 : 0;
    F_SET(item, ONOPRE);
}

void hd_artifact_identify(creature *player, const object *item)
{
    int kind = hd_artifact_kind(item);
    if (kind < 0) return;
    print(player->fd, "Artifact: %s\nCooldown: %u hour(s). Use artifact invoke %s%s.\n",
          artifacts[kind].ability, artifacts[kind].cooldown / 3600, artifacts[kind].key,
          kind == SIGNET ? " <party member>" : "");
}

static int boss_kind(const creature *boss)
{
    int i, slot;
    if (!boss || boss->type != MONSTER || !boss->parent_rom || !F_ISSET(boss, MPERMT) ||
        F_ISSET(boss, MTRADE) || F_ISSET(boss, MDMFOL)) return -1;
    for (i = 0; i < HD_ARTIFACT_COUNT; i++) {
        if (boss->parent_rom->rom_num != artifacts[i].room ||
            strncmp(boss->name, artifacts[i].boss, sizeof boss->name)) continue;
        for (slot = 0; slot < 10; slot++)
            if (boss->parent_rom->perm_mon[slot].misc == artifacts[i].monster) return i;
    }
    return -1;
}

void hd_artifact_boss_defeated(creature *boss, creature *killer)
{
    struct event event;
    etag *enemy;
    int kind = boss_kind(boss);
    unsigned long now = artifact_time();
    if (kind < 0 || !now || !adventurer(killer) || killer->parent_rom != boss->parent_rom ||
        !load_event(&event) || event.until <= now || event.claims[kind].status != AVAILABLE) return;
    for (enemy = boss->first_enm; enemy; enemy = enemy->next_tag)
        if (!strcmp(enemy->enemy, killer->name) && enemy->damage > 0) break;
    if (!enemy) return;
    event.claims[kind].status = RESERVED;
    strcpy(event.claims[kind].holder, killer->name);
    if (save_event(&event))
        print(killer->fd, "%s is yours to claim. Use artifact claim %s.\n", artifacts[kind].name, artifacts[kind].key);
}

static int worn(const creature *player, int kind)
{
    int i;
    for (i = 0; i < MAXWEAR; i++) if (hd_artifact_kind(player->ready[i]) == kind) return 1;
    return 0;
}

static const creature *party_leader(const creature *player)
{
    int i;
    for (i = 0; player && player->following && i < PMAX; i++) player = player->following;
    return i == PMAX ? NULL : player;
}

static int together(const creature *player, const creature *target)
{
    const creature *leader;
    return adventurer(target) && target != player && player->parent_rom &&
        player->parent_rom == target->parent_rom &&
        (leader = party_leader(player)) && leader == party_leader(target);
}

int hd_artifact_monster_hit(creature *victim, int damage)
{
    struct event event;
    unsigned long now = artifact_time();
    creature *holder;
    int absorbed;
    if (!adventurer(victim) || damage <= 0 || !now ||
        (wards[MANTLE].until <= now && wards[SIGNET].until <= now) || !load_event(&event)) return damage;
    if (wards[MANTLE].until > now && wards[MANTLE].fd == victim->fd &&
        !strcmp(event.claims[MANTLE].holder, victim->name) && worn(victim, MANTLE) &&
        (unsigned long)victim->lasttime[LT_SPELL].ltime >= wards[MANTLE].start &&
        victim->lasttime[LT_SPELL].interval > 0 &&
        now - (unsigned long)victim->lasttime[LT_SPELL].ltime <
            (unsigned long)victim->lasttime[LT_SPELL].interval) {
        wards[MANTLE].until = 0;
        print(victim->fd, "Cinderwake Mantle absorbs the blow.\n");
        return 0;
    }
    if (wards[SIGNET].until <= now || strcmp(wards[SIGNET].target, victim->name)) return damage;
    holder = find_who(event.claims[SIGNET].holder);
    if (!adventurer(holder) || holder->fd != wards[SIGNET].fd ||
        !worn(holder, SIGNET) || !together(holder, victim)) return damage;
    absorbed = MIN(damage / 2, holder->hpcur - 1);
    if (absorbed <= 0) return damage;
    wards[SIGNET].until = 0;
    holder->hpcur -= absorbed;
    print(holder->fd, "Oathglass Signet redirects %d damage to you.\n", absorbed);
    print(victim->fd, "Oathglass Signet shields you from %d damage.\n", absorbed);
    return damage - absorbed;
}

static const exit_ *discover_exit(const creature *player)
{
    xtag *tag;
    if (!player->parent_rom || F_ISSET(player, PBLIND)) return NULL;
    for (tag = player->parent_rom->first_ext; tag; tag = tag->next_tag)
        if (F_ISSET(tag->ext, XSECRT) && !F_ISSET(tag->ext, XNOSEE) &&
            (!F_ISSET(tag->ext, XINVIS) || F_ISSET(player, PDINVI))) return tag->ext;
    return NULL;
}

static int invoke(creature *player, struct event *event, int kind, char *name, unsigned long now)
{
    struct claim *claim = &event->claims[kind];
    const exit_ *exit = NULL;
    creature *target = NULL;
    char canonical[NAME_BYTES];
    if (claim->status != CLAIMED || strcmp(player->name, claim->holder) || !worn(player, kind)) {
        print(player->fd, "You must wear the artifact you claimed.\n");
        return 0;
    }
    if (claim->next_use > now) {
        print(player->fd, "The artifact will be ready in %lu seconds.\n", claim->next_use - now);
        return 0;
    }
    if (kind == SIGNET) {
        if (!hd_staff_saved_name(name, canonical) || !together(player, (target = find_who(canonical)))) {
            print(player->fd, "Choose a living party member in your room.\n"); return 0;
        }
    } else if (kind == LEDGER && !(exit = discover_exit(player))) {
        print(player->fd, "The ledger reveals no overlooked exit here.\n"); return 0;
    }
    if (now > TIME_MAX - artifacts[kind].cooldown) return 0;
    claim->next_use = now + artifacts[kind].cooldown;
    if (!save_event(event)) return 0;
    if (exit) print(player->fd, "The ledger reveals an exit: %.*s.\n", (int)sizeof(exit->name), exit->name);
    else {
        wards[kind].start = now;
        wards[kind].until = now + ARM_SECONDS;
        wards[kind].fd = player->fd;
        if (target) strcpy(wards[kind].target, target->name);
        print(player->fd, "%s is armed for %u seconds.\n", artifacts[kind].name, ARM_SECONDS);
    }
    return 0;
}

int hd_artifact(creature *player, cmd *command)
{
    struct event event;
    unsigned long now = artifact_time(), minutes;
    char verb[24], action[24], argument[24], next[24], extra, *end;
    int words, kind;
    if (!player || !command || strnlen(command->fullstr, sizeof command->fullstr) == sizeof command->fullstr)
        return 0;
    words = sscanf(command->fullstr, "%23s %23s %23s %23s %c", verb, action, argument, next, &extra);
    if (!now || !load_event(&event)) {
        print(player->fd, "Artifact Night is unavailable while its ledger is checked.\n"); return 0;
    }
    if (words == 1 || (words == 2 && !strcmp(action, "status"))) {
        if (event.until > now) print(player->fd, "ARTIFACT NIGHT | %lu minutes remaining\n", (event.until - now + 59) / 60);
        else print(player->fd, "ARTIFACT NIGHT | Hunt closed\n");
        for (kind = 0; kind < HD_ARTIFACT_COUNT; kind++)
            print(player->fd, "%s | %s | %s\n", artifacts[kind].name, artifacts[kind].location,
                  event.claims[kind].status == CLAIMED ? "found" :
                  event.claims[kind].status == RESERVED ? "awaiting claim" : "available during hunt");
        return 0;
    }
    if ((words == 3 && !strcmp(action, "start")) || (words == 2 && !strcmp(action, "stop"))) {
        if (hd_staff_rank(hd_staff_role(player)) < hd_staff_rank(HD_ROLE_ADMIN)) {
            print(player->fd, "Admin permission required to run Artifact Night.\n"); return 0;
        }
        if (words == 3) {
            minutes = strtoul(argument, &end, 10);
            if (*end || minutes < 1 || minutes > 180 || now > TIME_MAX - minutes * 60) goto usage;
            if (event.until > now) { print(player->fd, "Artifact Night is already open.\n"); return 0; }
            for (kind = 0; kind < HD_ARTIFACT_COUNT && event.claims[kind].status != AVAILABLE; kind++) {}
            if (kind == HD_ARTIFACT_COUNT) { print(player->fd, "All pilot artifacts are already accounted for.\n"); return 0; }
            event.until = now + minutes * 60;
        } else event.until = 0;
        if (!hd_staff_authorize_action(player, HD_ROLE_ADMIN, "eventtry", player->name,
                                       words == 3 ? "artifact:start" : "artifact:stop")) return 0;
        if (!save_event(&event)) {
            print(player->fd, "The hunt change could not be confirmed. Check artifact status.\n");
            return 0;
        }
        broadcast("HollowDeep: Artifact Night is %s. Use artifact status.", event.until ? "open" : "closed");
        print(player->fd, "Artifact Night is %s.\n", event.until ? "open" : "closed");
        return 0;
    }
    if (words >= 3 && words <= 4 && adventurer(player)) {
        struct claim *claim;
        int result;
        for (kind = 0; kind < HD_ARTIFACT_COUNT && strcmp(argument, artifacts[kind].key); kind++) {}
        if (kind == HD_ARTIFACT_COUNT) goto usage;
        if (!strcmp(action, "invoke") && words == (kind == SIGNET ? 4 : 3))
            return invoke(player, &event, kind, words == 4 ? next : NULL, now);
        if (words != 3 || strcmp(action, "claim")) goto usage;
        claim = &event.claims[kind];
        if (claim->status != RESERVED || strcmp(claim->holder, player->name)) {
            print(player->fd, "You have no pending claim for that artifact.\n"); return 0;
        }
        if (!hd_staff_sync_data()) {
            print(player->fd, "Your reservation could not be confirmed. Try the claim again later.\n");
            return 0;
        }
        result = hd_artifact_award(player, kind);
        if (result == -2) return hd_artifact_reload(player);
        if (result < 0) {
            print(player->fd, "The award could not be saved. Your claim remains reserved.\n"); return 0;
        }
        claim->status = CLAIMED;
        if (save_event(&event)) {
            broadcast("HollowDeep: %s found %s!", player->name, artifacts[kind].name);
            print(player->fd, "You found %s.\n", artifacts[kind].name);
        } else print(player->fd, "Your item is saved. Repeat the claim to confirm the realm announcement.\n");
        return 0;
    }
usage:
    print(player->fd, "artifact status | claim <mantle|signet|ledger> | invoke <artifact> [party member]\n");
    if (hd_staff_rank(hd_staff_role(player)) >= hd_staff_rank(HD_ROLE_ADMIN))
        print(player->fd, "artifact start <1-180 minutes> | stop\n");
    return 0;
}
