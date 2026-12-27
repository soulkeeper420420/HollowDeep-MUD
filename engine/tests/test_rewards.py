#!/usr/bin/env python3
"""Execute the prepared engine's actual monster reward blocks with test actors."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source', type=Path, required=True)
parser.add_argument('--cc', default=os.environ.get('CC', 'cc'))
parser.add_argument('--runner')
parser.add_argument('--clan-halls', action='store_true')
parser.add_argument('--clan-expeditions', action='store_true')
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
native = (args.source / 'creature.c').read_text(encoding='latin-1')
death = native[native.index('void die('):]
begin = death.index('        struct hd_party_rewards party;')
end = death.index('if(!F_ISSET(crt_ptr, MTRADE))', begin)
xp = death[begin:end]
begin = death.index('        if(crt_ptr->gold) {')
end = death.index('\n        }', begin) + len('\n        }')
gold = death[begin:end]
assert xp.count('hd_bonus_xp(') == 1 and gold.count('hd_bonus_gold(') == 1
fixture = r'''
#include "mstruct.h"
#include "hollowdeep_bonus.h"
#include "hollowdeep_social.h"
#include "hd_home_store.h"
#include <stdarg.h>
#include <time.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <sys/stat.h>
static creature hero, friend, lyra, rowan, mira, ash;
static unsigned long hero_deed, lyra_deed, mira_deed;
static int fail_purchase;
static char result[16384];
static char notices[PMAX][96];
static unsigned notice_count[PMAX];
static object coins;
static long clock_now = 1800000000L;
long hd_staff_test_now(void) { return clock_now; }
time_t hd_social_test_time(time_t *out) {
    if (out) *out = (time_t)clock_now;
    return (time_t)clock_now;
}
void print(int fd, const char *format, ...) {
    va_list args;
    size_t used = strlen(result);
    (void)fd;
    va_start(args, format);
    vsnprintf(result + used, sizeof(result) - used, format, args);
    va_end(args);
    if (fd >= 0 && fd < PMAX && !strncmp(format, "Party XP:", 9)) {
        va_start(args, format);
        vsnprintf(notices[fd], sizeof(notices[fd]), format, args);
        va_end(args);
        notice_count[fd]++;
    }
}
int Tablesize;
struct { creature *ply; iobuf *io; extra *extr; } Ply[PMAX];
void broadcast(const char *format, ...) { (void)format; }
void disconnect(int fd) { (void)fd; }
void output_buf(void) {}
creature *find_who(char *name) {
    creature *players[] = {&hero, &friend, &lyra, &rowan, &mira, &ash};
    unsigned i;
    for (i = 0; i < sizeof(players) / sizeof(*players); i++)
        if (!strcmp(players[i]->name, name)) return players[i];
    return NULL;
}
#ifdef HD_CLAN_HALLS
int hd_clan_hall_plot_ready(unsigned plot) { return plot > 0 && plot <= HD_CLAN_HALL_PLOTS; }
int hd_clan_hall_move(creature *player, int number) {
    assert(number == HD_CLAN_HALL_REGISTRY || hd_clan_hall_member(player, number));
    player->rom_num = number;
    print(player->fd, "Moved to %d", number);
    return 0;
}
int hd_clan_hall_recheck(creature *player) {
    if (hd_clan_hall_room(player->rom_num) && !hd_clan_hall_member(player, player->rom_num))
        player->rom_num = HD_CLAN_HALL_REGISTRY;
    return 0;
}
#endif
#ifdef HD_CLAN_EXPEDITIONS
static unsigned long vault_serial;
static long saved_gold;
static int transfer_result, receipt_available = 1;
int hd_clan_vault_receipt(const char *name, unsigned long *serial) {
    assert(!strcmp(name, "Hero"));
    if (!receipt_available) return 0;
    *serial = vault_serial;
    return 1;
}
int hd_clan_vault_gold(creature *player, unsigned long expected, long change) {
    assert(player == &hero && expected == vault_serial);
    if (transfer_result == HD_HOME_FAILURE) return transfer_result;
    saved_gold = player->gold + change;
    vault_serial++;
    if (transfer_result == HD_HOME_OK) player->gold = saved_gold;
    return transfer_result;
}
int hd_clan_vault_reload(creature *player) {
    print(player->fd, "Reconnect to reload");
    return DISCONNECT;
}
int hd_clan_sanctuary_restore(creature *player, unsigned long now, unsigned long *wait) {
    static unsigned long previous;
    assert(player == &hero);
    if (previous && now - previous < 3600) {
        *wait = 3600 - (now - previous);
        return HD_HOME_FAILURE;
    }
    previous = now;
    return HD_HOME_OK;
}
int hd_clan_sanctuary_reload(creature *player) { return hd_clan_vault_reload(player); }

static void seed_amenities(unsigned renown, unsigned long balance) {
    FILE *ledger = fopen("hollowdeep-data/clans.db", "w");
    unsigned day = (unsigned)(clock_now / 86400);
    assert(ledger);
    fprintf(ledger, "HOLLOWDEEP_CLANS 4 197001 %u 1 2 0 0\n"
            "beacon Hero - 0 0 1 -\n0 Hero\n0 Friend\n%u 0 %u %lu 0\n-\n",
            day, (day + 3) / 7 + 1, renown, balance);
    assert(!fclose(ledger));
}
#endif
static unsigned long *deed_slot(const char *name) {
    if (!strcmp(name, "Hero")) return &hero_deed;
    if (!strcmp(name, "Lyra")) return &lyra_deed;
    if (!strcmp(name, "Mira")) return &mira_deed;
    return NULL;
}
int hd_clan_deed_read(const char *name, unsigned long *serial) {
    unsigned long *slot = deed_slot(name);
    if (!slot) return 0;
    *serial = *slot;
    return 1;
}
int hd_clan_deed_purchase(creature *player, unsigned long expected, unsigned long next) {
    unsigned long *slot = deed_slot(player->name);
    if (!slot || *slot != expected || fail_purchase) return 0;
    player->gold -= HD_CLAN_DEED_PRICE;
    *slot = next;
    return 1;
}
static void clan(creature *player, const char *input, const char *expected) {
    cmd command;
    memset(&command, 0, sizeof(command));
    strcpy(command.fullstr, input);
    result[0] = 0;
    hclan(player, &command);
    if (!strstr(result, expected)) fprintf(stderr, "%s: wanted %s; got %s", input, expected, result);
    assert(strstr(result, expected));
}
static void ready(creature *player, const char *name, room *where) {
    char path[80];
    FILE *file;
    strcpy(player->name, name);
    player->fd = (int)strlen(name);
    player->level = 5;
    player->hpcur = 10;
    player->hpmax = 20;
    player->parent_rom = where;
    snprintf(path, sizeof(path), "player/%s", name);
    file = fopen(path, "w"); assert(file);
    fputs("test save", file); fclose(file);
}
int load_obj(int id, object **result) { (void)id; memset(&coins, 0, sizeof(coins)); *result = &coins; return 0; }
void add_obj_rom(object *item, room *where) { (void)where; assert(item == &coins); }
static void kill_rewards(creature *crt_ptr) {
    etag *ep;
    creature *ply_ptr;
    object *obj_ptr;
    int levels = 0, expdiv = 0, i = 0;
    char str[2048] = "";
/*ACTUAL_XP*/
/*ACTUAL_GOLD*/
}
int main(int argc, char **argv) {
    creature monster;
    room battlefield, elsewhere;
    etag first, second, third, fourth, fifth, sixth;
    struct hd_party_rewards share;
    FILE *file;
    (void)argc;
    assert(!chdir(argv[1])); assert(!mkdir("hollowdeep-data", 0700));
    file = fopen("hollowdeep-data/bonus.db", "w"); assert(file);
    fputs("HOLLOWDEEP_BONUS 1 2 3 1800000060 3\n", file); fclose(file);
    memset(&monster, 0, sizeof(monster)); memset(&first, 0, sizeof(first)); memset(&second, 0, sizeof(second));
    strcpy(hero.name, "Hero"); strcpy(friend.name, "Friend");
    hero.level = friend.level = 1; hero.experience = 1000;
    monster.experience = 100; monster.hpmax = 100; monster.gold = 10;
    strcpy(first.enemy, "Hero"); first.damage = 25; first.next_tag = &second;
    strcpy(second.enemy, "Friend"); second.damage = 75; monster.first_enm = &first;
    kill_rewards(&monster);
    assert(hero.experience == 1050 && friend.experience == 150);
    assert(coins.value == 30 && !strcmp(coins.name, "30 gold coins"));
    assert(monster.experience == 100 && monster.gold == 10);
    clock_now += 60;
    kill_rewards(&monster);
    assert(hero.experience == 1075 && friend.experience == 225 && coins.value == 10);
    file = fopen("hollowdeep-data/bonus.db", "w"); assert(file);
    fputs("HOLLOWDEEP_BONUS 1 20 20 1800000120 3\n", file); fclose(file);
    kill_rewards(&monster);
    assert(hero.experience == 1575 && friend.experience == 1725 && coins.value == 200);
    hero.experience = 2147483640L; monster.gold = 2147483640L;
    kill_rewards(&monster);
    assert(hero.experience == 2147483647L && coins.value == 2147483647L);
    assert(!strcmp(coins.name, "2147483647 gold coins"));
    assert(!mkdir("player", 0700));
    ready(&hero, "Hero", &battlefield); ready(&friend, "Friend", &battlefield);
    ready(&lyra, "Lyra", &battlefield); ready(&rowan, "Rowan", &battlefield);
    ready(&mira, "Mira", &battlefield); ready(&ash, "Ash", &battlefield);
    {
        cmd group = {0};
        ctag one = {0}, two = {0};
        strcpy(group.fullstr, "group");
        result[0] = 0; hd_group(&hero, &group);
        assert(strstr(result, "Party: Solo") && !hd_party_grouped(&hero));
        one.crt = &friend; one.next_tag = &two; two.crt = &lyra;
        hero.first_fol = &one; friend.following = lyra.following = &hero;
        assert(hd_party_grouped(&hero) && hd_party_grouped(&friend) && hd_party_grouped(&lyra));
        lyra.parent_rom = &elsewhere;
        result[0] = 0; hd_group(&friend, &group);
        assert(strstr(result, "Party: Member | Leader: Hero | 3 members") &&
               strstr(result, "Hero (Leader) - here") &&
               strstr(result, "Friend (You) - here") && strstr(result, "Lyra - elsewhere"));
        F_SET(&lyra, PDMINV);
        result[0] = 0; hd_group(&friend, &group);
        assert(!strstr(result, "Lyra") && strstr(result, "2 members"));
        F_CLR(&lyra, PDMINV);
        result[0] = 0; hd_group(&hero, &group);
        assert(strstr(result, "Hero (Leader) (You)") && strstr(result, "Party: Leader"));
        {
            int old_fd[4] = {hero.fd, friend.fd, lyra.fd, rowan.fd};
            long previous_xp[4] = {hero.experience, friend.experience, lyra.experience, rowan.experience};
            long old_gold = monster.gold, old_clock = clock_now;
            int old_damage[2] = {first.damage, second.damage};
            char expected[96];
            hero.fd = 1; friend.fd = 2; lyra.fd = 3; rowan.fd = 4;
            clock_now += 120; /* no event multiplier */
            hero.experience = friend.experience = lyra.experience = rowan.experience = 0;
            monster.parent_rom = &battlefield; monster.gold = 0;
            first.damage = monster.hpmax; first.next_tag = NULL;
            memset(notice_count, 0, sizeof(notice_count)); result[0] = 0;
            kill_rewards(&monster);
            assert(hero.experience == 100 && friend.experience == 100 && !lyra.experience && !rowan.experience);
            snprintf(expected, sizeof(expected), "Party XP: Hero earned %ld XP.\n", hero.experience);
            assert(notice_count[1] == 1 && notice_count[2] == 1 && !strcmp(notices[2], expected));
            assert(strstr(result, "party share") && strstr(notices[1], "Friend earned 100 XP"));
            assert(!notice_count[3] && !notice_count[4]); /* separate room, unrelated player */
            hero.experience = friend.experience = 0;
            first.damage = 25; second.damage = 75; first.next_tag = &second;
            memset(notice_count, 0, sizeof(notice_count)); result[0] = 0;
            kill_rewards(&monster);
            assert(hero.experience == 100 && friend.experience == 100);
            snprintf(expected, sizeof(expected), "Party XP: Friend earned %ld XP.\n", friend.experience);
            assert(notice_count[1] == 1 && !strcmp(notices[1], expected));
            snprintf(expected, sizeof(expected), "Party XP: Hero earned %ld XP.\n", hero.experience);
            assert(notice_count[2] == 1 && !strcmp(notices[2], expected));
            assert(!notice_count[3] && !notice_count[4]);
            /* Third passive member shares the same 200 total XP. Remainder
             * allocated once to the first roster slot (leader). */
            lyra.parent_rom = &battlefield;
            hero.experience = friend.experience = lyra.experience = 0;
            memset(notice_count, 0, sizeof(notice_count)); result[0] = 0;
            kill_rewards(&monster);
            assert(hero.experience == 68 && friend.experience == 66 && lyra.experience == 66);
            assert(notice_count[1] == 2 && notice_count[2] == 2 && notice_count[3] == 2 && !notice_count[4]);
            /* Dead and staff members are not new XP recipients. */
            lyra.hpcur = 0;
            hero.experience = friend.experience = lyra.experience = 0;
            kill_rewards(&monster);
            assert(hero.experience == 100 && friend.experience == 100 && !lyra.experience);
            lyra.hpcur = 10; lyra.class = CARETAKER;
            hero.experience = friend.experience = lyra.experience = 0;
            kill_rewards(&monster);
            assert(hero.experience == 100 && friend.experience == 100 && !lyra.experience);
            lyra.class = 0; lyra.parent_rom = &elsewhere;
            /* Existing 20x total cap and 32-bit player XP limit still apply. */
            clock_now = old_clock;
            hero.experience = 2147483640L; friend.experience = 0;
            kill_rewards(&monster);
            assert(hero.experience == 2147483647L && friend.experience == 1000);
            clock_now = old_clock;
            hero.fd = old_fd[0]; friend.fd = old_fd[1]; lyra.fd = old_fd[2]; rowan.fd = old_fd[3];
            hero.experience = previous_xp[0]; friend.experience = previous_xp[1];
            lyra.experience = previous_xp[2]; rowan.experience = previous_xp[3];
            monster.parent_rom = NULL; monster.gold = old_gold;
            first.damage = old_damage[0]; second.damage = old_damage[1];
        }
        hero.first_fol = NULL; friend.following = lyra.following = NULL;
        lyra.parent_rom = &battlefield;
        assert(!hd_party_grouped(&hero) && !hd_party_grouped(&friend));
    }
    clan(&hero, "hclan found beacon", "unused Clan Deed");
    hero.gold = 99999;
    clan(&hero, "hclan deed buy", "need 100,000 gold");
    hero.gold = 200000;
    fail_purchase = 1;
    clan(&hero, "hclan deed buy", "could not be confirmed");
    assert(hero.gold == 200000 && !hero_deed);
    fail_purchase = 0;
    clan(&hero, "hclan deed buy", "purchased for 100,000 gold");
    assert(hero.gold == 100000 && hero_deed == 1);
    clan(&hero, "hclan deed buy", "already hold");
    assert(hero.gold == 100000);
    clan(&hero, "hclan found beacon", "Clan founded");
    lyra.gold = mira.gold = 100000;
    clan(&lyra, "hclan deed buy", "purchased");
    clan(&lyra, "hclan found amber", "Clan founded");
    clan(&mira, "hclan deed buy", "purchased");
    clan(&mira, "hclan found cinder", "Clan founded");
    clan(&friend, "hclan accept beacon", "unexpired invitation");
    clan(&hero, "hclan invite Friend", "Invitation saved");
    clan(&friend, "hclan accept beacon", "joined");
    clan(&friend, "hclan invite Ash", "permissions");
    clan(&lyra, "hclan invite Rowan", "Invitation saved");
    clan(&rowan, "hclan accept amber", "joined");
    clan(&mira, "hclan invite Ash", "Invitation saved");
    clan(&ash, "hclan accept cinder", "joined");
    clan(&hero, "hclan rankings", "No clan has scored");
#ifdef HD_CLAN_HALLS
    hero.rom_num = friend.rom_num = lyra.rom_num = HD_CLAN_HALL_REGISTRY;
    clan(&friend, "hclan hall claim", "eligible clan leader");
    clan(&hero, "hclan hall claim", "hall claimed");
    clan(&hero, "hclan hall claim", "eligible clan leader");
    assert(hero.gold == 100000);
    clan(&lyra, "hclan hall claim", "hall claimed");
    assert(!hd_clan_hall_member(&lyra, HD_CLAN_HALL_FIRST));
    assert(hd_clan_hall_member(&hero, HD_CLAN_HALL_FIRST + 2));
    clan(&hero, "hclan hall enter", "Moved to 8601");
    clan(&hero, "hclan hall commons", "Moved to 8602");
    clan(&hero, "hclan hall post Meet at dusk.", "notice saved");
    clan(&friend, "hclan hall enter", "Moved to 8601");
    clan(&friend, "hclan hall notice", "Meet at dusk.");
    clan(&friend, "hclan hall post Changed", "only the leader");
    clan(&friend, "hclan hall meeting", "Moved to 8603");
#ifdef HD_CLAN_EXPEDITIONS
    {
        room commons = {0}, meeting = {0}, checkpoint = {0};
        commons.rom_num = 8602; meeting.rom_num = 8603;
        hero.parent_rom = &commons;
        clan(&hero, "hclan vault", "unlock the guild vault");
        hero.rom_num = meeting.rom_num;
        hero.parent_rom = friend.parent_rom = &meeting;
        clan(&friend, "hclan expedition start", "clan leader");
        clan(&hero, "hclan expedition start", "started");
        clan(&hero, "hclan expedition report", "current objective");
        checkpoint.rom_num = hero.rom_num = friend.rom_num = 758;
        hero.parent_rom = friend.parent_rom = &checkpoint;
        friend.following = NULL;
        clan(&hero, "hclan expedition survey", "follow group");
        friend.following = &hero;
        clan(&hero, "hclan expedition survey", "Checkpoint recorded");
        clan(&hero, "hclan expedition survey", "current checkpoint");
        checkpoint.rom_num = hero.rom_num = friend.rom_num = 760;
        clan(&friend, "hclan expedition survey", "Checkpoint recorded");
        checkpoint.rom_num = hero.rom_num = friend.rom_num = 759;
        clan(&hero, "hclan expedition survey", "Checkpoint recorded");
        friend.following = NULL;
        hero.rom_num = friend.rom_num = meeting.rom_num;
        hero.parent_rom = friend.parent_rom = &meeting;
        clan(&friend, "hclan expedition report", "Guild vault unlocked");
        clan(&hero, "hclan expedition report", "current objective");
        clan(&hero, "hclan expedition start", "once per week");
        clan(&hero, "hclan expedition", "Clan renown: 1");
        clan(&hero, "hclan vault deposit 20", "hall's commons");
        hero.rom_num = friend.rom_num = commons.rom_num;
        hero.parent_rom = friend.parent_rom = &commons;
        clan(&friend, "hclan vault withdraw 1", "current clan leader");
        clan(&hero, "hclan vault deposit 100000000000000000", "Use hclan");
        transfer_result = HD_HOME_FAILURE;
        clan(&hero, "hclan vault deposit 20", "unchanged");
        assert(hero.gold == 100000 && !vault_serial);
        clan(&hero, "hclan vault", "0 gold");
        transfer_result = HD_HOME_UNCERTAIN;
        clan(&hero, "hclan vault deposit 20", "Reconnect");
        assert(hero.gold == 100000 && saved_gold == 99980 && vault_serial == 1);
        receipt_available = 0;
        clan(&hero, "hclan vault", "awaiting recovery");
        receipt_available = 1;
        hero.gold = saved_gold;
        clan(&friend, "hclan vault history", "Hero +20 gold (20 balance)");
        clan(&friend, "hclan vault", "20 gold");
        transfer_result = HD_HOME_OK;
        clan(&hero, "hclan vault withdraw 20", "balance: 0 gold");
        assert(hero.gold == 100000 && vault_serial == 2);
        clan(&friend, "hclan vault history", "Hero -20 gold (0 balance)");
        hero.parent_rom = friend.parent_rom = &battlefield;
        hero.rom_num = 8602; friend.rom_num = 8603;
    }
    puts("PASS: Lantern Watch, weekly replay guard, gold permissions and uncertain transfer recovery");
#endif

#endif

    clan(&friend, "hclan say Lantern watch", "[Clan beacon] Friend: Lantern watch");
    clan(&hero, "hclan transfer Friend", "Leadership offered");
    clan(&friend, "hclan lead beacon", "accepted");
    clan(&hero, "hclan roster", "Friend (Leader)");
#ifdef HD_CLAN_HALLS
    clan(&friend, "hclan hall notice", "Meet at dusk.");
    clan(&hero, "hclan hall clear", "only the leader");
    clan(&friend, "hclan hall post Bring lanterns.", "notice saved");
    clan(&friend, "hclan hall notice", "Bring lanterns.");
#endif


    hero.experience = friend.experience = 0;
    monster.parent_rom = &battlefield;
    monster.gold = 0;
    friend.following = &hero;
    lyra.following = &rowan;
    ash.following = &mira;
    second.next_tag = &third; third.next_tag = &fourth; fourth.next_tag = &fifth; fifth.next_tag = &sixth; sixth.next_tag = NULL;
    strcpy(third.enemy, "Lyra"); strcpy(fourth.enemy, "Rowan");
    strcpy(fifth.enemy, "Mira"); strcpy(sixth.enemy, "Ash");
    first.damage = second.damage = third.damage = fourth.damage = fifth.damage = sixth.damage = 100;
    hd_party_begin(&monster, &share);
    assert(share.count == 6 && share.doubled[0] && share.doubled[4] && !share.rank[0]);
    assert(hd_party_xp(&share, &hero, 100, 200) == 400);
    assert(hd_party_xp(&share, &hero, 100, 2000) == 2000);
    clan(&hero, "hclan rankings", "1. amber - 1 points - Gold Banner");
    clan(&hero, "hclan rankings", "2. beacon - 1 points - Silver Banner");
    clan(&hero, "hclan rankings", "3. cinder - 1 points - Bronze Banner");
    hd_party_begin(&monster, &share);
    assert(share.rank[0] == 2 && share.rank[2] == 1 && share.rank[4] == 3);
    assert(hd_party_xp(&share, &hero, 100, 100) == 200);
    assert(hd_party_xp(&share, &lyra, 100, 100) == 215);
    assert(hd_party_xp(&share, &mira, 100, 100) == 200);
    assert(hd_party_gold(&share, 100, 100) == 110);
    assert(hd_party_gold(&share, 100, 2000) == 2000);
    assert(mira.hpcur == 13 && ash.hpcur == 13 && hero.hpcur == 10);
    friend.parent_rom = &elsewhere;
    rowan.hpcur = 0;
    sixth.damage = 0;
    hd_party_begin(&monster, &share);
    assert(share.count == 3 && !share.doubled[0] && !share.doubled[1] && !share.doubled[2] && !share.gold_bonus);
    clan(&hero, "hclan rankings", "beacon - 2 points");
    friend.parent_rom = &battlefield; rowan.hpcur = 10; sixth.damage = 100;
    lyra.following = &hero; rowan.following = &hero;
    hd_party_begin(&monster, &share);
    assert(share.doubled[0] && share.doubled[2] && share.rank[2] == 1);
    for (int n = 0; n < 25; n++) hd_party_begin(&monster, &share);
    clan(&hero, "hclan roster", "20/20 points today | 20 this month");
    clock_now += 86400;
    hd_party_begin(&monster, &share);
    clan(&hero, "hclan roster", "1/20 points today | 21 this month");
    clock_now += 32 * 86400L;
    clan(&hero, "hclan rankings", "No clan has scored");
#ifdef HD_CLAN_EXPEDITIONS
    {
        room meeting = {0}, checkpoint = {0};
        const int rims[] = {758, 760, 759};
        const char *const results[] = {"earned 1 renown", "Oceancrest Wardens milestone reached"};
        size_t week, rim;
        meeting.rom_num = HD_CLAN_HALL_FIRST + 2;
        clan(&hero, "hclan hall upgrades", "War Table (3 renown, Oceancrest Wardens): locked");
        for (week = 0; week < 2; week++) {
            clock_now += 7 * 86400L;
            hero.rom_num = friend.rom_num = meeting.rom_num;
            hero.parent_rom = friend.parent_rom = &meeting;
            clan(&friend, "hclan hall wartable", "War Table locked");
            clan(&friend, "hclan expedition start", "started");
            friend.following = &hero;
            for (rim = 0; rim < sizeof rims / sizeof rims[0]; rim++) {
                checkpoint.rom_num = hero.rom_num = friend.rom_num = rims[rim];
                hero.parent_rom = friend.parent_rom = &checkpoint;
                clan(&hero, "hclan expedition survey", "Checkpoint recorded");
            }
            friend.following = NULL;
            hero.rom_num = friend.rom_num = meeting.rom_num;
            hero.parent_rom = friend.parent_rom = &meeting;
            clan(&hero, "hclan expedition report", results[week]);
        }
        clan(&hero, "hclan hall upgrades", "War Table (3 renown, Oceancrest Wardens): unlocked");
        clan(&friend, "hclan hall wartable", "+10% base kill XP");
        assert(hero.gold == 100000);
        hero.parent_rom = friend.parent_rom = &battlefield;
        clan(&hero, "hclan hall wartable", "in your hall's meeting room");
        friend.following = &hero;
        hd_party_begin(&monster, &share);
        assert(share.wardens[0] && share.wardens[1] && !share.wardens[2]);
        assert(hd_party_xp(&share, &hero, 100, 100) == 210);
        share.rank[0] = 1;
        assert(hd_party_xp(&share, &hero, 100, 100) == 225);
        assert(hd_party_xp(&share, &hero, 100, 2000) == 2000);
        second.damage = 0;
        hd_party_begin(&monster, &share);
        assert(!share.wardens[0] && hd_party_xp(&share, &hero, 100, 100) ==
               200 + (share.rank[0] == 1 ? 15 : 0));
        second.damage = 100;
    }
    puts("PASS: Wardens renown threshold, meeting-room access and contribution-based XP");
#endif
    clan(&hero, "hclan leave", "left");
    clan(&friend, "hclan disband confirm", "disbanded");
#ifdef HD_CLAN_HALLS
    assert(hero.rom_num == HD_CLAN_HALL_REGISTRY && friend.rom_num == HD_CLAN_HALL_REGISTRY);
    assert(!hd_clan_hall_member(&friend, HD_CLAN_HALL_FIRST));
    assert(hd_clan_hall_member(&lyra, HD_CLAN_HALL_FIRST + HD_CLAN_HALL_WINGS));
    mira.rom_num = ash.rom_num = HD_CLAN_HALL_REGISTRY;
    clan(&mira, "hclan hall claim", "hall claimed");
    clan(&mira, "hclan hall enter", "Moved to 8601");
    clan(&mira, "hclan hall notice", "noticeboard is empty");
    clan(&ash, "hclan hall enter", "Moved to 8601");
    clan(&mira, "hclan kick Ash", "member removed");
    assert(ash.rom_num == HD_CLAN_HALL_REGISTRY && !hd_clan_hall_member(&ash, HD_CLAN_HALL_FIRST));
    clan(&mira, "hclan invite Ash", "Invitation saved");
    clan(&ash, "hclan accept cinder", "joined");
    puts("PASS: Oceancrest claims, notice permissions, leadership transfer, revocation and plot reuse");
#endif

    clan(&mira, "hclan roster", "Ash");
    /* A purchased deed stays spent after the original clan disbands. */
    clan(&hero, "hclan found beacon", "unused Clan Deed");
    clan(&hero, "hclan deed buy", "purchased");
    assert(hero_deed == 2 && hero.gold == 0);
    clan(&hero, "hclan found beacon", "Clan founded");
    file = fopen("hollowdeep-data/clans.db", "w"); assert(file);
    fputs("corrupted\n", file); fclose(file);
    clan(&hero, "hclan found beacon", "unavailable");
    hd_party_begin(&monster, &share);
    assert(share.doubled[0] && !share.rank[0]);
#ifdef HD_CLAN_EXPEDITIONS
    {
        room commons = {0}, meeting = {0};
        etag enemy = {0};
        commons.rom_num = HD_CLAN_HALL_FIRST + 1;
        meeting.rom_num = HD_CLAN_HALL_FIRST + 2;
        hero.rom_num = friend.rom_num = commons.rom_num;
        hero.parent_rom = friend.parent_rom = &commons;
        seed_amenities(4, 500000);
        clan(&hero, "hclan hall buy workshop confirm", "requires 5 clan renown");
        seed_amenities(8, 100000);
        clan(&hero, "hclan hall buy workshop confirm", "needs 50000 more gold");
        seed_amenities(8, 500000);
        clan(&friend, "hclan hall buy workshop confirm", "Only the clan leader");
        clan(&hero, "hclan hall buy sanctuary confirm", "Workshop first");
        assert(!hd_clan_workshop(&hero));
        clan(&hero, "hclan hall buy workshop", "150000 vault gold");
        clan(&hero, "hclan vault", "500000 gold");
        clan(&hero, "hclan hall buy workshop confirm", "350000 gold");
        clan(&hero, "hclan hall buy workshop confirm", "already built");
        assert(hd_clan_workshop(&friend) && !hd_clan_workshop(&lyra));
        assert(hd_clan_repair_price(1000) == 850 && hd_clan_repair_price(1) == 1);
        clan(&hero, "hclan hall buy sanctuary confirm", "50000 gold");
        clan(&hero, "hclan hall buy sanctuary confirm", "already built");
        clan(&hero, "hclan vault history", "bought Warden's Sanctuary for 300000 gold (50000 balance)");
        clan(&hero, "hclan hall restore", "meeting room");
        hero.rom_num = meeting.rom_num; hero.parent_rom = &meeting;
        hero.first_enm = &enemy;
        clan(&hero, "hclan hall restore", "out of combat");
        hero.first_enm = NULL;
        clan(&hero, "hclan hall restore", "restores your HP, MP and Breath");
        clan(&hero, "hclan hall restore", "3600 seconds");
        clock_now += 3600;
        clan(&hero, "hclan hall restore", "restores your HP, MP and Breath");
    }
    puts("PASS: clan amenity prices, vault history, room and member access, and Sanctuary cooldown");
#endif
    puts("PASS: clan permissions, invitations, persistence, ranking perks, contribution, caps and rollover");
    puts("PASS: actual native monster rewards, contribution splits, 20x limits, overflow clamps and exact event expiry");
    return 0;
}
'''.replace('/*ACTUAL_XP*/', xp).replace('/*ACTUAL_GOLD*/', gold)
with tempfile.TemporaryDirectory(prefix='hollowdeep-native-rewards-') as temporary:
    work = Path(temporary)
    source = work / 'native_rewards.c'
    source.write_text(fixture)
    executable = work / 'native-rewards'
    halls = ['-DHD_CLAN_HALLS'] if args.clan_halls or args.clan_expeditions else []
    if args.clan_expeditions: halls.append('-DHD_CLAN_EXPEDITIONS')
    subprocess.run([args.cc, *halls, '-std=gnu99', '-Wall', '-Wextra', '-Werror',
                    '-DHOLLOWDEEP_STAFF_TEST_TIME', '-DHD_CLAN_NATIVE_DEEDS', '-Dtime=hd_social_test_time',
                    '-I', str(root / 'extensions'), '-I', str(args.source.resolve()), str(source),
                    str(root / 'extensions/hollowdeep_staff.c'),
                    str(root / 'extensions/hollowdeep_bonus.c'),
                    str(root / 'extensions/hollowdeep_social.c'), '-o', str(executable)], check=True)
    subprocess.run(([args.runner] if args.runner else []) + [str(executable), temporary], check=True, timeout=20)
