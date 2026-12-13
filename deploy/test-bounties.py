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
#define HOLLOWDEEP_DATA_DIR "hollowdeep-data"
#define HD_MAX_ROOMS 128
#define HD_PATH_BYTES 512
static char output[8192];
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
static int checks;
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
    hd_bounty(p, &c);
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
    corrupt("hollowdeep-data/friend.bounty-kista-scout", "HOLLOWDEEP 1 1 1 1\n8940\n");
    action(&friend, 2002, "bounty rank", 0, "could not be read or saved");
    action(&friend, 2002, "bounty claim kista-scout", 0, "could not be read or saved");
    assert(unlink("hollowdeep-data/friend.bounty-kista-scout") == 0);
    assert(symlink("hero.bounty-kista-scout", "hollowdeep-data/friend.bounty-kista-scout") == 0);
    action(&friend, 2002, "bounty accept kista-scout", 0, "could not be read or saved");
    action(&hero, 1, "bounty rank", 0, "Total regional reputation: 2");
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
    body = (DEPLOY / "bounty-command.inc").read_text()
    # Test command registration, collision and accidental reapplication guards.
    base = {"global.c": b'extern int hd_effect();\n{ "effects", 248, hd_effect },\n',
            "hollowdeep.c": native.encode("latin-1").split(b"/* Included in hollowdeep.c")[0]}
    stage.transform(base, body)
    assert b'{ "bounty", 249, hd_bounty },' in base["global.c"]
    assert b'{ "bounties", 249, hd_bounty },' in base["global.c"]
    assert base["hollowdeep.c"].endswith(body.encode())
    try:
        stage.transform(base, body)
    except RuntimeError:
        pass
    else:
        raise AssertionError("reapplication was not rejected")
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
