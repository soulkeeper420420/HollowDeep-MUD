#!/usr/bin/env python3
"""Exercise the actual ward source transform with independent player sessions.

The historical ward template is brought to the reviewed Void/five-image
version for offline CI. --candidate checks the real private staged source
instead. These are isolated handler tests, not a live native replay receipt.
"""
import argparse
import importlib.util
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("mirror_target", HERE / "mirror-target.py")
patch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patch)

PREAMBLE = r'''
#include <assert.h>
#include <ctype.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>
#define PLAYER 1
#define MONSTER 2
#define PMAX 8
#define CAST 1
#define PSILNC 1
#define MDMFOL 2
#define MUNKIL 3
#define LT_SILNC 0
#define EARTH 2
#define WIND 3
#define VOID_REALM 4
#define MIN(a,b) ((a)<(b)?(a):(b))
typedef struct creature creature;
typedef struct room room;
typedef struct ctag { struct ctag *next_tag; creature *crt; } ctag;
typedef struct extra { long ward_until[9]; int images; } extra;
typedef struct cmd { int num; char str[5][32]; int val[5]; } cmd;
struct room { ctag *first_ply; };
struct creature {
    int type, fd, hpcur, mpcur;
    unsigned flags;
    char name[20];
    room *parent_rom;
    long lasttime[4];
};
static struct { creature *ply; extra *extr; } Ply[PMAX];
static long clock_now = 100;
static int known = 1, fails, lookup_override;
static creature caster, target, remote, beast;
static extra a, b, c;
static char messages[PMAX][1024];
#define F_ISSET(p,n) ((p)->flags & (1U<<(n)))
#define F_SET(p,n) ((p)->flags |= (1U<<(n)))
#define F_CLR(p,n) ((p)->flags &= ~(1U<<(n)))
#define HD_CAN_CAST(p,id) (known)
#define up(c) toupper((unsigned char)(c))
#define time(x) clock_now
#define mprofic(p,r) 0
#define mrand(a,b) 100
#define hd_artifact_monster_hit(p,d) (d)
static int spell_fail(creature *p, int how) { (void)p; (void)how; return fails; }
static void print(int fd, const char *fmt, ...) {
    va_list args;
    size_t used;
    if (fd < 0 || fd >= PMAX) return;
    used = strlen(messages[fd]);
    va_start(args, fmt);
    vsnprintf(messages[fd]+used, sizeof messages[fd]-used, fmt, args);
    va_end(args);
}
static creature *find_crt(creature *p, ctag *row, char *name, int n) {
    (void)p; (void)n;
    if (lookup_override == 1) return &remote;
    if (lookup_override == 2) return &beast;
    for (; row; row = row->next_tag)
        if (!strcasecmp(row->crt->name, name)) return row->crt;
    return NULL;
}
static const struct { const char *name; int cost, duration; } ward_table[] = {
    {"resist-earth",15,120}, {"resist-shock",15,120}, {"fireshield",25,60},
    {"mirror-images",30,60}, {"reflect-magic",35,60}, {"remove-silence",12,0},
    {"resist-void",16,120}, {"mana-shield",22,60}, {"shadowcloak",20,60}
};
'''

TESTS = r'''
static room here, elsewhere;
static ctag first, second;
static unsigned checks;
#define CHECK(x) do { assert(x); ++checks; } while (0)

static void reset(void) {
    memset(Ply, 0, sizeof Ply);
    memset(&caster, 0, sizeof caster); memset(&target, 0, sizeof target);
    memset(&remote, 0, sizeof remote); memset(&beast, 0, sizeof beast);
    memset(&a, 0, sizeof a); memset(&b, 0, sizeof b); memset(&c, 0, sizeof c);
    memset(messages, 0, sizeof messages);
    clock_now = 100; known = 1; fails = lookup_override = 0;
    caster.type = target.type = remote.type = PLAYER;
    caster.fd = 1; target.fd = 2; remote.fd = 3;
    caster.hpcur = target.hpcur = remote.hpcur = 100;
    caster.mpcur = 200; target.mpcur = 70; remote.mpcur = 70;
    strcpy(caster.name, "Caster"); strcpy(target.name, "Target"); strcpy(remote.name, "Remote");
    caster.parent_rom = target.parent_rom = &here;
    remote.parent_rom = &elsewhere;
    first.crt = &caster; first.next_tag = &second;
    second.crt = &target; second.next_tag = NULL;
    here.first_ply = &first; elsewhere.first_ply = NULL;
    Ply[1].ply = &caster; Ply[1].extr = &a;
    Ply[2].ply = &target; Ply[2].extr = &b;
    Ply[3].ply = &remote; Ply[3].extr = &c;
    beast.type = MONSTER; beast.fd = -1; beast.hpcur = 100;
}
static int cast_ward(int index, int words, const char *name) {
    cmd command = {0};
    command.num = words;
    if (name) snprintf(command.str[2], sizeof command.str[2], "%s", name);
    command.val[2] = 1;
    return ward_cast(&caster, &command, CAST, index);
}
static void expect_invalid(int index, int words, const char *name) {
    int mp = caster.mpcur;
    extra before_a = a, before_b = b, before_c = c;
    CHECK(!cast_ward(index, words, name));
    CHECK(caster.mpcur == mp);
    CHECK(!memcmp(&before_a, &a, sizeof a));
    CHECK(!memcmp(&before_b, &b, sizeof b));
    CHECK(!memcmp(&before_c, &c, sizeof c));
}
int main(void) {
    int hit;
    reset();
    CHECK(cast_ward(3, 2, NULL));
    CHECK(a.images == 5 && a.ward_until[3] == 160);
    CHECK(caster.mpcur == 170 && !b.images);
    CHECK(strstr(messages[1], "You invoke mirror-images for 60 seconds."));
    /* A caster's own active ward does not block a different recipient. */
    CHECK(cast_ward(3, 3, "target"));
    CHECK(b.images == 5 && b.ward_until[3] == 160 && target.mpcur == 70);
    CHECK(a.images == 5 && caster.mpcur == 140);
    CHECK(strstr(messages[1], "You invoke mirror-images on Target for 60 seconds."));
    CHECK(strstr(messages[2], "Caster surrounds you with five mirror images"));
    expect_invalid(3, 3, "target");
    expect_invalid(3, 2, NULL);
    for (hit = 1; hit <= 5; ++hit) {
        CHECK(hd_ward_melee(&beast, &target, 17) == 0);
        CHECK(b.images == 5-hit && a.images == 5);
    }
    CHECK(!b.ward_until[3] && hd_ward_melee(&beast, &target, 17) == 17);
    CHECK(cast_ward(3, 3, "target") && b.images == 5);
    hd_clear_wards(&target);
    CHECK(!b.images && !b.ward_until[3] && a.images == 5);
    reset();
    CHECK(cast_ward(3, 3, "target") && !a.images);
    expect_invalid(3, 3, "target"); /* Recipient duplicate even without caster ward. */
    clock_now = 160;
    CHECK(hd_ward_melee(&beast, &target, 17) == 17);
    CHECK(cast_ward(3, 3, "target") && b.images == 5 && b.ward_until[3] == 220);
    reset();
    expect_invalid(3, 3, "nobody");
    expect_invalid(3, 3, "remote");
    expect_invalid(3, 3, "");
    expect_invalid(3, 4, "target");
    lookup_override = 1; expect_invalid(3, 3, "remote");
    lookup_override = 2; expect_invalid(3, 3, "beast");
    lookup_override = 0;
    target.hpcur = 0; expect_invalid(3, 3, "target");
    target.hpcur = 100; Ply[2].extr = NULL; expect_invalid(3, 3, "target");
    Ply[2].extr = &b; Ply[2].ply = &remote; expect_invalid(3, 3, "target");
    Ply[2].ply = &target;
    caster.mpcur = 29; expect_invalid(3, 3, "target");
    caster.mpcur = 200; known = 0; expect_invalid(3, 3, "target");
    known = 1; fails = 1;
    CHECK(!cast_ward(3, 3, "target") && caster.mpcur == 170 && !b.images && !a.images);
    fails = 0;
    expect_invalid(2, 3, "target"); /* Other wards remain self-only. */
    CHECK(cast_ward(2, 2, NULL) && a.ward_until[2] == 160);
    F_SET(&target, PSILNC);
    CHECK(cast_ward(5, 3, "target") && !F_ISSET(&target, PSILNC));
    reset();
    CHECK(cast_ward(3, 3, "caster") && a.images == 5 && !b.images);
    printf("PASS: %u Mirror Images targeting, cost, five-hit, expiry and independent ward checks\n", checks);
    return 0;
}
'''


def fixture():
    text = (HERE / "wards.inc").read_text()
    for old, new in (
        ("!S_ISSET(p, 60 + index)", "!HD_CAN_CAST(p, (index >= 6 ? 68 : 60) + index)"),
        ("state->ward_until[index] = now + ward_table[index].duration;",
         "int duration = ward_table[index].duration;\n"
         "        if (index >= 6 && how == CAST) duration += MIN(100, mprofic(p, VOID_REALM)) / 5;\n"
         "        state->ward_until[index] = now + duration;"),
        ("ward_table[index].duration);", "duration);"),
        ("if (index == 3) state->images = 2;", "if (index == 3) state->images = 5;"),
    ):
        text = patch.replace_once(text, old, new)
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default="gcc")
    parser.add_argument("--candidate", type=Path,
                        help="Private candidate containing reviewed five-image native magic1.c")
    args = parser.parse_args()
    original = ((args.candidate / "src_3.00/magic1.c").read_text(encoding="latin-1")
                if args.candidate else fixture())
    transformed = patch.transform_magic(original)
    start = transformed.index("static extra *ward_state(")
    end = transformed.index("int hd_resist_earth(", start) if args.candidate else len(transformed)
    code = transformed[start:end]
    # Preserve the entire actual handler and mitigation helpers. In private
    # builds the final newline before the spell wrapper is sufficient.
    for invalid in (transformed, original.replace("state->images = 5;", "state->images = 2;")):
        try:
            patch.transform_magic(invalid)
        except RuntimeError:
            pass
        else:
            raise AssertionError("Unsafe or repeated source transform accepted")
    help_page = ("Five images each absorb one monster melee hit.\nMP cost: 30\n"
                 "Syntax: cast mirror-images\nDuration: 60 seconds. Ends on death or disconnect.\n")
    updated = patch.transform_help(help_page)
    assert "cast mirror-images [player]" in updated and "recipient dies" in updated
    assert "MP cost: 30" in updated and "60 seconds" in updated
    with tempfile.TemporaryDirectory(prefix="hollowdeep-mirror-target-") as tmp:
        executable = Path(tmp) / "ward-test"
        subprocess.run([args.cc, "-std=gnu99", "-Wall", "-Wextra", "-Wno-unused-function",
                        "-Werror", "-x", "c", "-", "-o", str(executable)],
                       input=PREAMBLE + code + TESTS, text=True, check=True, timeout=30)
        subprocess.run([str(executable)], check=True, timeout=10)


if __name__ == "__main__":
    main()
