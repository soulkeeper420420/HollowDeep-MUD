#!/usr/bin/env python3
"""Test bounty source transformation and real Chronicle persistence in a scratch world."""
import argparse
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "deploy"
spec = importlib.util.spec_from_file_location("bounties", DEPLOY / "stage-bounties.py")
stage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage)

PREAMBLE = r'''
#include "mstruct.h"
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#include <time.h>
static time_t test_clock = 1800000000;
static time_t bounty_test_time(time_t *out) { if (out) *out = test_clock; return test_clock; }
#define time bounty_test_time
#define HOLLOWDEEP_DATA_DIR "hollowdeep-data"
#define HD_MAX_ROOMS 128
#define HD_PATH_BYTES 512
static char output[8192];
static int test_staff;
int hd_staff_role(creature *p) { (void)p; return test_staff; }
void print(int fd, const char *fmt, ...) {
    va_list ap;
    size_t used = strlen(output);
    (void)fd;
    va_start(ap, fmt);
    vsnprintf(output + used, sizeof output - used, fmt, ap);
    va_end(ap);
}
'''

TEST = r'''
static creature hero, friend;
static room location;
static int checks, last_dispatch, award_calls, award_result, reload_calls;
int hd_bounty_award(creature *p, int kind) {
    assert(hd_bounty_reward_allowed(p, kind));
    ++award_calls; return award_result;
}
int hd_bounty_award_reload(creature *p) { assert(p); ++reload_calls; return -77; }
static void action(creature *p, int number, const char *words, int selector,
                   const char *expected) {
    cmd c;
    creature original;
    char copy[256], *part;
    memset(&c, 0, sizeof c);
    location.rom_num = number;
    p->parent_rom = &location;
    original = *p;
    snprintf(copy, sizeof copy, "%s", words);
    part = strtok(copy, " ");
    while (part && c.num < COMMANDMAX) {
        snprintf(c.str[c.num], sizeof c.str[0], "%s", part);
        c.val[c.num++] = 1;
        part = strtok(NULL, " ");
    }
    if (selector && c.num) c.val[c.num-1] = selector;
    output[0] = 0;
    last_dispatch = hd_bounty(p, &c);
    if (!strstr(output, expected)) {
        fprintf(stderr, "%s: expected '%s', got '%s'\n", words, expected, output);
        exit(1);
    }
    assert(!memcmp(p, &original, sizeof original));
    assert(location.rom_num == number);
    ++checks;
}
static void corrupt(const char *path, const char *data) {
    FILE *f = fopen(path, "w");
    assert(f && fputs(data, f) >= 0 && fclose(f) == 0);
}
static void defeat(creature *boss, creature *killer, const char *expected) {
    output[0] = 0;
    hd_bounty_boss_defeated(boss, killer);
    if (expected ? !strstr(output, expected) : output[0] != 0) {
        fprintf(stderr, "Unexpected kill credit: %s\n", output); exit(1);
    }
    ++checks;
}
static void elite_tests(void) {
    creature boss;
    etag contribution;
    room elsewhere;
    unsigned int i;
    memset(&boss, 0, sizeof boss);
    memset(&contribution, 0, sizeof contribution);
    memset(&elsewhere, 0, sizeof elsewhere);
    hero.class = friend.class = FIGHTER;
    hero.hpcur = friend.hpcur = 10;
    boss.type = MONSTER; boss.experience = 100;
    boss.parent_rom = &location;
    boss.first_enm = &contribution;
    strcpy(contribution.enemy, hero.name);
    contribution.damage = 10;
    F_SET(&boss, MPERMT);
    for (i = 0; i < HD_BOUNTY_COUNT; ++i) {
        const struct hd_bounty_definition *b = &hd_bounties[i];
        char command[100];
        if (!b->boss) continue;
        strcpy(boss.name, b->boss);
        location.rom_num = b->rooms[0];
        hero.parent_rom = &location;
        defeat(&boss, &hero, NULL); /* no accepted contract */
        snprintf(command, sizeof command, "bounty accept %s", b->id);
        test_staff = 1;
        action(&hero, b->board, command, 0, "non-staff adventurer");
        test_staff = 0;
        action(&hero, b->board, command, 0, "Accepted:");
        snprintf(command, sizeof command, "bounty survey %s", b->id);
        action(&hero, b->rooms[0], command, 0, "native boss defeat");
        location.rom_num = 1;
        defeat(&boss, &hero, NULL); /* wrong room */
        location.rom_num = b->rooms[0];
        hero.parent_rom = &elsewhere;
        defeat(&boss, &hero, NULL);
        hero.parent_rom = &location;
        F_CLR(&boss, MPERMT); defeat(&boss, &hero, NULL); F_SET(&boss, MPERMT);
        F_SET(&boss, MDMFOL); defeat(&boss, &hero, NULL); F_CLR(&boss, MDMFOL);
        F_SET(&boss, MTRADE); defeat(&boss, &hero, NULL); F_CLR(&boss, MTRADE);
        contribution.damage = 0; defeat(&boss, &hero, NULL); contribution.damage = 10;
        strcpy(contribution.enemy, friend.name); defeat(&boss, &hero, NULL);
        strcpy(contribution.enemy, hero.name);
        hero.hpcur = 0; defeat(&boss, &hero, NULL); hero.hpcur = 10;
        test_staff = 1; defeat(&boss, &hero, NULL); test_staff = -1;
        defeat(&boss, &hero, NULL); test_staff = 0;
        friend.parent_rom = &location;
        defeat(&boss, &friend, NULL);
        defeat(&boss, &hero, "Bounty target defeated");
        defeat(&boss, &hero, NULL); /* duplicate death notification */
        snprintf(command, sizeof command, "bounty claim %s", b->id);
        action(&hero, b->rooms[0], command, 0, "Visit the board");
        action(&hero, b->board, command, 0, "Earned 2");
        action(&hero, b->board, command, 0, "already claimed");
        location.rom_num = b->rooms[0];
        defeat(&boss, &hero, NULL); /* claimed contract cannot be reopened */
    }
    action(&hero, 1, "bounty rank", 0, "Kista: 5 reputation - Warden");
    action(&hero, 1, "bounty rank", 0, "Oceancrest: 5 reputation - Warden");
    action(&hero, 1, "bounty rank", 0, "Total regional reputation: 10");
    action(&friend, 1, "bounty rank", 0, "Total regional reputation: 0");
}
static void repeat_tests(void) {
    creature monster;
    etag contribution;
    struct hd_repeat_state s;
    const struct hd_bounty_definition *target;
    unsigned long first_week;
    unsigned int i;
    time_t initial = test_clock;
    memset(&monster, 0, sizeof monster);
    memset(&contribution, 0, sizeof contribution);
    hero.class = FIGHTER; hero.hpcur = 10;
    action(&hero, 1, "bounty daily", 0, "daily-hunt");
    action(&hero, 1, "bounty weekly", 0, "weekly-kista");
    action(&hero, 1, "bounty accept daily-scout", 0, "Visit the board");
    action(&hero, 2002, "bounty accept daily-scout", 0, "Accepted");
    action(&hero, 8946, "bounty survey daily-scout", 0, "Next: Kista trailhead");
    action(&hero, 8940, "bounty survey daily-scout", 0, "1/2");
    action(&hero, 8940, "bounty survey daily-scout", 0, "Next: Old Survey Lookout");
    action(&hero, 8946, "bounty survey daily-scout", 0, "2/2");
    action(&hero, 2002, "bounty claim daily-scout", 0, "Earned 1");
    action(&hero, 2002, "bounty claim daily-scout", 0, "already claimed this period");
    action(&hero, 8600, "bounty accept daily-hunt", 0, "Accepted");
    action(&hero, 8600, "bounty survey daily-hunt", 0, "native monster defeats");
    action(&hero, 8600, "bounty claim daily-hunt", 0, "incomplete: 0/5");
    monster.type = MONSTER; monster.experience = 50; monster.parent_rom = &location;
    monster.first_enm = &contribution;
    strcpy(monster.name, "test monster"); strcpy(contribution.enemy, hero.name);
    contribution.damage = 10;
    location.rom_num = 123;
    hero.parent_rom = &location;
    F_SET(&monster, MDMFOL);
    hd_bounty_ordinary_defeated(&monster, &hero);
    F_CLR(&monster, MDMFOL); F_SET(&monster, MTRADE);
    hd_bounty_ordinary_defeated(&monster, &hero);
    F_CLR(&monster, MTRADE); F_SET(&monster, MPERMT);
    hd_bounty_ordinary_defeated(&monster, &hero);
    F_CLR(&monster, MPERMT);
    test_staff = 1; hd_bounty_ordinary_defeated(&monster, &hero); test_staff = 0;
    contribution.damage = 0; hd_bounty_ordinary_defeated(&monster, &hero);
    contribution.damage = 10;
    monster.experience = 0; hd_bounty_ordinary_defeated(&monster, &hero); monster.experience = 50;
    assert(hd_repeat_load(&hero, 1, hd_repeat_period(1), &s) && s.progress == 0);
    for (i = 0; i < 7; ++i) hd_bounty_ordinary_defeated(&monster, &hero);
    assert(hd_repeat_load(&hero, 1, hd_repeat_period(1), &s) && s.progress == 5);
    action(&hero, 8600, "bounty claim daily-hunt", 0, "Earned 1");
    action(&hero, 8600, "bounty claim daily-hunt", 0, "already claimed this period");
    action(&friend, 1, "bounty rank", 0, "Total regional reputation: 0");

    first_week = hd_repeat_period(2);
    action(&hero, 2002, "bounty accept weekly-kista", 0, "Accepted");
    F_SET(&monster, MPERMT);
    target = hd_repeat_target(2, first_week);
    i = hd_repeats[2].first + (first_week + 1) % 2;
    strcpy(monster.name, hd_bounties[i].boss);
    location.rom_num = hd_bounties[i].rooms[0];
    defeat(&monster, &hero, NULL); /* wrong weekly boss */
    strcpy(monster.name, target->boss); location.rom_num = target->rooms[0];
    defeat(&monster, &hero, "Bounty progress:");
    defeat(&monster, &hero, NULL);
    action(&hero, 2002, "bounty claim weekly-kista", 0, "Earned 3");
    action(&hero, 1, "bounty rank", 0, "Kista: 9 reputation - Warden");
    action(&hero, 1, "bounty rank", 0, "Total regional reputation: 15");

    /* UTC midnight opens daily contracts; earned points remain. */
    test_clock = (time_t)((hd_repeat_period(0) + 1) * 86400UL);
    action(&hero, 2002, "bounty accept daily-scout", 0, "Accepted");
    action(&hero, 2002, "bounty claim daily-scout", 0, "incomplete: 0/2");
    assert(hd_repeat_load(&hero, 0, hd_repeat_period(0), &s) && s.earned == 1);
    test_clock = initial; /* backward clock cannot reopen a persisted older day */
    action(&hero, 2002, "bounty accept daily-scout", 0, "ledger unavailable");
    test_clock = (time_t)((first_week * 7 + 4) * 86400UL);
    assert(hd_repeat_period(2) == first_week + 1);
    assert(hd_repeat_target(2, first_week + 1) != target);
    action(&hero, 2002, "bounty accept weekly-kista", 0, "Accepted");
    action(&hero, 2002, "bounty claim weekly-kista", 0, "incomplete: 0/1");
    assert(hd_repeat_load(&hero, 2, hd_repeat_period(2), &s) && s.earned == 3);
    target = hd_repeat_target(2, hd_repeat_period(2));
    strcpy(monster.name, target->boss); location.rom_num = target->rooms[0];
    defeat(&monster, &hero, "Bounty progress:");
    action(&hero, 2002, "bounty claim weekly-kista", 0, "Earned 3");
    action(&hero, 1, "bounty rank", 0, "Kista: 12 reputation - Veteran");
    action(&hero, 1, "bounty rank", 0, "Total regional reputation: 18");
    corrupt("hollowdeep-data/friend.repeat-hunt", "HDREPEAT 1 99999999999999999999999 0 0 0 0\n");
    action(&friend, 8600, "bounty accept daily-hunt", 0, "ledger unavailable");
    assert(unlink("hollowdeep-data/friend.repeat-hunt") == 0);
    assert(symlink("hero.repeat-hunt", "hollowdeep-data/friend.repeat-hunt") == 0);
    action(&friend, 8600, "bounty accept daily-hunt", 0, "ledger unavailable");
    assert(unlink("hollowdeep-data/friend.repeat-hunt") == 0);
    action(&hero, 1, "bounty rank", 0, "Total regional reputation: 18");
}
static void merchant_tests(void) {
    object item;
    unsigned int i;
    action(&hero, 1, "bounty merchant", 0, "REGIONAL REPUTATION MERCHANTS");
    action(&hero, 1, "bounty redeem missing", 0, "Unknown merchant reward");
    action(&hero, 1, "bounty redeem trailguard", 0, "Visit the merchant");
    action(&friend, 2002, "bounty redeem trailguard", 0, "Requires 10");
    action(&hero, 2002, "bounty redeem ridge-seal", 0, "Requires 20");
    action(&hero, 8600, "bounty redeem saltwatch", 0, "Requires 10");
    test_staff = 1;
    action(&hero, 2002, "bounty redeem trailguard", 0, "non-staff adventurer");
    test_staff = 0;
    assert(award_calls == 0);
    award_result = -1;
    action(&hero, 2002, "bounty redeem trailguard", 0, "could not be saved");
    award_result = 0;
    action(&hero, 2002, "bounty redeem trailguard", 0, "You received Kista Trailguard Cloak");
    award_result = 1;
    action(&hero, 2002, "bounty redeem trailguard", 0, "already redeemed");
    award_result = -2;
    output[0] = 0;
    action(&hero, 2002, "bounty redeem trailguard", 0, "");
    assert(last_dispatch == -77 && reload_calls == 1 && award_calls == 4);
    award_result = -4;
    action(&hero, 2002, "bounty redeem trailguard", 0, "");
    assert(last_dispatch == -77 && reload_calls == 2);
    for (i = 0; i < HD_MERCHANT_COUNT; ++i) {
        hd_bounty_reward_item((int)i, &item);
        assert(!strcmp(item.name, hd_merchant_rewards[i].name));
        assert(item.type == ARMOR && item.wearflag == hd_merchant_rewards[i].wear);
        assert(item.weight == 1 && (unsigned int)item.armor == hd_merchant_rewards[i].armor);
    }
    action(&hero, 1, "bounty rank", 0, "Total regional reputation: 18");
}
int main(void) {
    hero.type = friend.type = PLAYER;
    hero.fd = 1; friend.fd = 2;
    strcpy(hero.name, "Hero"); strcpy(friend.name, "Friend");
    hero.gold = 100; hero.experience = 500;
    action(&hero, 1, "bounty", 0, "kista-scout");
    action(&hero, 1, "bounty active", 0, "No matching contracts");
    action(&hero, 2002, "bounty accept missing", 0, "Unknown contract");
    action(&hero, 1, "bounty accept kista-scout", 0, "Visit the board");
    action(&hero, 2002, "bounty accept kista-scout", 2, "Usage:");
    action(&hero, 8940, "bounty survey kista-scout", 0, "Accept this contract first");
    action(&hero, 2002, "bounty accept kista-scout", 0, "Accepted:");
    action(&hero, 2002, "bounty accept kista-scout", 0, "already accepted");
    action(&hero, 2002, "bounty claim kista-scout", 0, "incomplete: 0/2");
    action(&hero, 8946, "bounty survey kista-scout", 0, "Current checkpoint: Kista trailhead");
    action(&hero, 8940, "bounty survey kista-scout", 0, "1/2");
    action(&hero, 8940, "bounty survey kista-scout", 0, "Current checkpoint: Old Survey Lookout");
    action(&friend, 8946, "bounty survey kista-scout", 0, "Accept this contract first");
    action(&hero, 8946, "bounty survey kista-scout", 0, "2/2");
    action(&hero, 8946, "bounty claim kista-scout", 0, "Visit the board");
    action(&hero, 2002, "bounty active", 0, "ready to claim");
    action(&hero, 2002, "bounty claim kista-scout", 0, "Earned 1 Kista reputation");
    action(&hero, 2002, "bounty claim kista-scout", 0, "already claimed");
    action(&friend, 2002, "bounty rank", 0, "Total regional reputation: 0");
    action(&hero, 8600, "bounty accept oceancrest-watch", 0, "Accepted:");
    action(&hero, 758, "bounty survey oceancrest-watch", 0, "1/3");
    action(&hero, 759, "bounty survey oceancrest-watch", 0, "Current checkpoint: south rim");
    action(&hero, 760, "bounty survey oceancrest-watch", 0, "2/3");
    action(&hero, 759, "bounty survey oceancrest-watch", 0, "3/3");
    action(&hero, 8600, "bounty claim oceancrest-watch", 0, "Earned 1 Oceancrest reputation");
    action(&hero, 1, "bounty rank", 0, "Total regional reputation: 2");
    action(&hero, 1, "bounties history", 0, "oceancrest-watch");
    assert(hero.gold == 100 && hero.experience == 500);
    /* A character reconstructed from a fresh session has the same ledger. */
    memset(&hero, 0, sizeof hero); hero.type = PLAYER; hero.fd = 1;
    strcpy(hero.name, "Hero");
    action(&hero, 1, "bounty rank", 0, "Total regional reputation: 2");
    action(&hero, 2002, "bounty claim kista-scout", 0, "already claimed");
    elite_tests();
    corrupt("hollowdeep-data/friend.bounty-kista-scout", "HOLLOWDEEP 1 1 1 1\n8940\n");
    action(&friend, 2002, "bounty rank", 0, "could not be read or saved");
    action(&friend, 2002, "bounty claim kista-scout", 0, "could not be read or saved");
    assert(unlink("hollowdeep-data/friend.bounty-kista-scout") == 0);
    assert(symlink("hero.bounty-kista-scout", "hollowdeep-data/friend.bounty-kista-scout") == 0);
    action(&friend, 2002, "bounty accept kista-scout", 0, "could not be read or saved");
    action(&hero, 1, "bounty rank", 0, "Total regional reputation: 10");
    assert(unlink("hollowdeep-data/friend.bounty-kista-scout") == 0);
    repeat_tests();
    merchant_tests();
    printf("PASS: %d regional bounty checks using real journal functions\n", checks);
    return 0;
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--cc", default=os.environ.get("CC", "cc"))
    parser.add_argument("--runner")
    args = parser.parse_args()
    source = args.source.resolve()
    native = (source / "hollowdeep.c").read_text(encoding="latin-1")
    # Use the existing native helpers, rather than mocking journal persistence.
    state = native[native.index("struct hd_state {"):native.index("static const char *CLASSES[]")]
    helpers = native[native.index("static int state_path("):native.index("static int load_state(")]
    error = native[native.index("static void storage_error("):native.index("static int kista_status(")]
    body = "\n".join((DEPLOY / name).read_text() for name in
                     ("bounty-command.inc", "bounty-repeat.inc", "bounty-merchant.inc"))
    # Test command registration, collision and accidental reapplication guards.
    base = {"global.c": b'extern int hd_effect();\n{ "effects", 248, hd_effect },\n',
            "hollowdeep.c": native.encode("latin-1").split(b"/* Included in hollowdeep.c")[0],
            "creature.c": b'void die(crt_ptr, att_ptr)\n'
                b'        hd_party_begin(crt_ptr, &party);\n'
                b'            int kind = hd_elemental_loot_kind(crt_ptr, att_ptr);\n'
                b'            if (kind >= 0 && hd_elemental_scroll(&scroll, kind, mrand(1, 100))) {\n'}
    stage.transform(base, body)
    assert b'{ "bounty", 249, hd_bounty },' in base["global.c"]
    assert b'{ "bounties", 249, hd_bounty },' in base["global.c"]
    assert base["hollowdeep.c"].endswith(body.encode())
    assert base["creature.c"].count(b"hd_bounty_boss_defeated(crt_ptr, att_ptr);") == 1
    assert base["creature.c"].count(b"hd_bounty_ordinary_defeated(crt_ptr, att_ptr);") == 1
    try:
        stage.transform(base, body)
    except RuntimeError:
        pass
    else:
        raise AssertionError("reapplication was not rejected")
    reward_base = {
        "hd_artifact_store.inc": (ROOT / "engine/extensions/hd_artifact_store.inc").read_bytes(),
        "hd_player_store.c": b'        || !strcmp(claim, "ffffffffffffffffffffffffffffff8a")\n#include "hd_artifact_store.inc"\n',
        "hollowdeep_home.c": b"static void home_fence(creature *player) {}\n",
    }
    stage.transform_rewards(reward_base)
    assert all(len(receipt) == 32 for receipt in stage.REWARD_IDS)
    assert b"hd_bounty_reward_allowed(player, kind)" in reward_base["hd_player_store.c"]
    assert b"hd_bounty_award(creature *player" in reward_base["hd_player_store.c"]
    assert b"hd_atomic_player_snapshot" in reward_base["hd_player_store.c"]
    assert b'again.\\n");' in reward_base["hollowdeep_home.c"]
    assert all(reward_base["hd_player_store.c"].count(receipt.encode()) == 2
               for receipt in stage.REWARD_IDS)
    try:
        stage.transform_rewards(reward_base)
    except RuntimeError:
        pass
    else:
        raise AssertionError("reward adapter accepted already-used receipt IDs")
    with tempfile.TemporaryDirectory(prefix="hollowdeep-bounties-") as tmp:
        work = Path(tmp)
        test = work / "bounty-test.c"
        test.write_text(PREAMBLE + state + helpers + error + body + TEST, encoding="latin-1")
        executable = work / "bounty-test"
        subprocess.run([args.cc, "-std=gnu99", "-Wall", "-Wextra", "-Werror",
                        "-I", str(source), str(test), "-o", str(executable)], check=True, timeout=60)
        invocation = ([args.runner] if args.runner else []) + [str(executable)]
        subprocess.run(invocation, cwd=work, check=True, timeout=20)


if __name__ == "__main__":
    main()
