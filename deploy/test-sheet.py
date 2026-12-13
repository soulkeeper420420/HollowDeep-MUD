#!/usr/bin/env python3
"""Test the staged native effects command and character-sheet presentation.

Usage: python3 deploy/test-sheet.py /path/to/private/candidate

This compiles the candidate's actual injected code against its native headers,
using synthetic in-memory sessions, deterministic time, and captured output.
No server is started and no saved character or world data is opened.  The full
socket/parser/pagination checks remain in replay-clan-expeditions.py.
"""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile


PREAMBLE = r'''
#include "mstruct.h"
#include "hd74_xp.h"
#include <limits.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Match the native session table without connecting to a live session. */
struct { creature *ply; iobuf *io; extra *extr; } Ply[PMAX];
static creature player, other;
static extra state;
static cmd command;
static char output[32768];
static long clock_now;
static int update_calls, update_clear_flag;
static long update_advance;

#define CHECK(expression) do { if (!(expression)) { \
    fprintf(stderr, "sheet test line %d: %s\nCaptured output:\n%s\n", \
            __LINE__, #expression, output); exit(1); \
} } while (0)

void print(int fd, const char *format, ...)
{
    int written;
    size_t used = strlen(output);
    va_list args;
    CHECK(fd == 1);
    va_start(args, format);
    written = vsnprintf(output + used, sizeof output - used, format, args);
    va_end(args);
    CHECK(written >= 0 && (size_t)written < sizeof output - used);
}

/* Refresh policy belongs to native update_ply(), not to this display test.
 * Let each case control its result so we can test the refresh/call boundary,
 * including engine-retained persistent flags and a clock tick during refresh.
 */
static void update_ply(creature *p)
{
    CHECK(p == &player && Ply[p->fd].ply == p);
    ++update_calls;
    if (update_clear_flag >= 0) F_CLR(p, update_clear_flag);
    clock_now += update_advance;
}

#define time(pointer) clock_now

static int weight_ply(creature *p) { CHECK(p == &player); return 17; }
static int profic(creature *p, int kind) { CHECK(p == &player); return 10 + kind; }
static int mprofic(creature *p, int kind) { CHECK(p == &player); return 30 + kind; }
'''


TESTS = r'''
static void reset(void)
{
    memset(&player, 0, sizeof player);
    memset(&other, 0, sizeof other);
    memset(&state, 0, sizeof state);
    memset(&command, 0, sizeof command);
    memset(Ply, 0, sizeof Ply);
    output[0] = 0;
    clock_now = 100000;
    update_calls = 0;
    update_clear_flag = -1;
    update_advance = 0;
    player.type = other.type = PLAYER;
    player.fd = 1;
    other.fd = 2;
    strcpy(player.name, "Sheettest");
    strcpy(other.name, "Otherplayer");
    Ply[1].ply = &player;
    Ply[1].extr = &state;
    Ply[2].ply = &other;
    command.num = 1;
}

static void contains(const char *text) { CHECK(strstr(output, text)); }
static void absent(const char *text) { CHECK(!strstr(output, text)); }

static void line_contains(const char *name, const char *detail)
{
    const char *line = strstr(output, name), *end, *found;
    CHECK(line);
    end = strchr(line, '\n');
    found = strstr(line, detail);
    CHECK(found && (!end || found < end));
}

static void effects(void)
{
    int before = update_calls;
    output[0] = 0;
    CHECK(hd_effect(&player, &command) == 0);
    CHECK(update_calls == before + 1);
    contains("ACTIVE EFFECTS\n");
}

static void no_effects(void)
{
    effects();
    contains("No active spell effects.\n");
    absent("seconds remaining");
    absent("hits remaining");
    absent("spell remaining");
}

static void test_wards(void)
{
    static const struct { int index; const char *name; } wards[] = {
        {0, "resist-earth"}, {1, "resist-shock"}, {2, "fireshield"},
        {6, "resist-void"}, {7, "mana-shield"}, {8, "shadowcloak"}
    };
    unsigned int i;
    reset();
    no_effects();
    state.ward_until[5] = clock_now + 100; /* Reserved slot is not an effect. */
    no_effects();

    reset();
    state.ward_until[3] = clock_now + 30;
    state.images = 5;
    effects();
    line_contains("mirror-images", "30 seconds remaining");
    line_contains("mirror-images", "5/5 hits remaining");
    state.images = 3;
    effects();
    line_contains("mirror-images", "3/5 hits remaining");
    CHECK(state.images == 3 && state.ward_until[3] == clock_now + 30);
    state.images = 0;
    no_effects();
    absent("mirror-images");
    state.images = -1;
    no_effects();
    state.images = 5;
    state.ward_until[3] = clock_now;
    no_effects();
    state.ward_until[3] = clock_now - 1;
    no_effects();

    reset();
    state.ward_until[4] = clock_now + 1;
    effects();
    line_contains("reflect-magic", "1 seconds remaining");
    line_contains("reflect-magic", "1 spell remaining");
    state.ward_until[4] = 0; /* Native reflection consumes its timer/charge. */
    no_effects();
    state.ward_until[4] = clock_now;
    no_effects();
    state.ward_until[4] = clock_now - 1;
    no_effects();

    for (i = 0; i < sizeof wards / sizeof wards[0]; ++i) {
        reset();
        state.ward_until[wards[i].index] = clock_now + 61;
        effects();
        line_contains(wards[i].name, "61 seconds remaining");
        state.ward_until[wards[i].index] = clock_now;
        no_effects();
    }

    reset();
    state.ward_until[3] = state.ward_until[4] = clock_now + 30;
    state.images = 2;
    update_advance = 7;
    effects();
    line_contains("mirror-images", "23 seconds remaining");
    line_contains("mirror-images", "2/5 hits remaining");
    line_contains("reflect-magic", "23 seconds remaining");
    line_contains("reflect-magic", "1 spell remaining");
}

static void test_legacy_spells(void)
{
    static const struct { int flag, timer; const char *name; } legacy[] = {
        {PBLESS, LT_BLESS, "bless"}, {PLIGHT, LT_LIGHT, "light"},
        {PPROTE, LT_PROTE, "protection"}, {PINVIS, LT_INVIS, "invisibility"},
        {PDINVI, LT_DINVI, "detect-invisible"}, {PDMAGI, LT_DMAGI, "detect-magic"},
        {PLEVIT, LT_LEVIT, "levitation"}, {PRFIRE, LT_RFIRE, "resist-fire"},
        {PFLYSP, LT_FLYSP, "fly"}, {PRMAGI, LT_RMAGI, "resist-magic"},
        {PKNOWA, LT_KNOWA, "know-aura"}, {PRCOLD, LT_RCOLD, "resist-cold"},
        {PBRWAT, LT_BRWAT, "breathe-water"}, {PSSHLD, LT_SSHLD, "earth-shield"},
        {PSILNC, LT_SILNC, "silence"}
    };
    unsigned int i;
    char expected[64];
    for (i = 0; i < sizeof legacy / sizeof legacy[0]; ++i) {
        reset();
        player.lasttime[legacy[i].timer].ltime = clock_now - 37;
        player.lasttime[legacy[i].timer].interval = 100 + i;
        no_effects(); /* A timer without its active flag is insufficient. */
        F_SET(&player, legacy[i].flag);
        effects();
        snprintf(expected, sizeof expected, "%u seconds remaining", 63 + i);
        line_contains(legacy[i].name, expected);
        absent("No active spell effects.");
    }

    reset();
    F_SET(&player, PBLESS);
    player.lasttime[LT_BLESS].ltime = clock_now - 50;
    player.lasttime[LT_BLESS].interval = 50;
    update_clear_flag = PBLESS;
    no_effects(); /* The display respects expiration performed by update_ply. */

    reset();
    F_SET(&player, PLIGHT);
    player.lasttime[LT_LIGHT].ltime = clock_now - 50;
    player.lasttime[LT_LIGHT].interval = 50;
    effects(); /* The engine can retain a persistent staff light flag. */
    line_contains("light", "active\n");
    absent("seconds remaining");
}

static void refused(creature *p, int usage)
{
    int before = update_calls;
    output[0] = 0;
    CHECK(hd_effect(p, &command) == 0);
    CHECK(update_calls == before);
    if (usage) CHECK(!strcmp(output, "Usage: effect\n"));
    else CHECK(!*output);
}

static void test_session_scope(void)
{
    reset();
    state.ward_until[3] = clock_now + 30;
    state.images = 5;
    command.num = 2;
    strcpy(command.fullstr, "effect Otherplayer");
    refused(&player, 1);
    command.num = 0;
    refused(&player, 1);
    command.num = 1;
    refused(NULL, 0);
    player.type = MONSTER;
    refused(&player, 0);
    player.type = PLAYER;
    player.fd = -1;
    refused(&player, 0);
    player.fd = PMAX;
    refused(&player, 0);
    player.fd = 1;
    Ply[1].ply = &other;
    refused(&player, 0);
    Ply[1].ply = &player;
    Ply[1].extr = NULL;
    refused(&player, 0);
    Ply[1].extr = &state;
    effects();
    line_contains("mirror-images", "5/5 hits remaining");
}

static void test_numbers_and_meters(void)
{
    static const struct { unsigned long number; const char *text; } numbers[] = {
        {0UL, "0"}, {9UL, "9"}, {999UL, "999"}, {1000UL, "1,000"},
        {12345UL, "12,345"}, {999999UL, "999,999"}, {1000000UL, "1,000,000"},
        {345678UL, "345,678"}, {ULONG_MAX, "4,294,967,295"}
    };
    static const struct { int current, maximum; const char *bar; } meters[] = {
        {0, 100, "................"}, {50, 100, "########........"},
        {100, 100, "################"}, {120, 100, "################"},
        {-20, 100, "................"}, {1, 0, "................"},
        {1, -1, "................"}, {1, 3, "#####..........."},
        {32767, 32767, "################"}
    };
    unsigned int i;
    char grouped[48], expected[96];
    reset();
    CHECK(sizeof(unsigned long) == 4); /* Match the deployed ELF32 ABI. */
    for (i = 0; i < sizeof numbers / sizeof numbers[0]; ++i) {
        memset(grouped, 'X', sizeof grouped);
        hd_sheet_number(grouped, numbers[i].number);
        CHECK(!strcmp(grouped, numbers[i].text));
        CHECK(grouped[strlen(numbers[i].text) + 1] == 'X');
    }
    for (i = 0; i < sizeof meters / sizeof meters[0]; ++i) {
        output[0] = 0;
        hd_sheet_meter(1, "Hit Points", meters[i].current, meters[i].maximum, GREEN);
        snprintf(expected, sizeof expected, "[%s] %d/%d\n", meters[i].bar,
                 meters[i].current, meters[i].maximum);
        contains(expected);
        absent("\033");
    }
}

static void without_sgr(char *plain)
{
    const unsigned char *input = (const unsigned char *)output;
    while (*input) {
        if (*input == 27) {
            CHECK(*++input == '[');
            ++input;
            while ((*input >= '0' && *input <= '9') || *input == ';') ++input;
            CHECK(*input == 'm');
            ++input;
        } else *plain++ = *input++;
    }
    *plain = 0;
}

static void test_character_sheet_and_color(void)
{
    char plain[32768], stripped[32768];
    const char *start, *end;
    reset();
    player.hpcur = 50;
    player.hpmax = 100;
    player.mpcur = 15;
    player.mpmax = 20;
    player.experience = 1234567;
    player.gold = 345678;
    player.level = HD74_LEVEL_CAP - 1;
    character_sheet(&player, 2345678, 3);
    contains("Vitality & progress");
    line_contains("Hit Points", "[########........] 50/100");
    line_contains("Magic Points", "[############....] 15/20");
    contains("Experience: 1,234,567  (1,111,111 more needed)");
    contains("Gold: 345,678");
    contains("Inventory Weight: 17 lbs (3 items)");
    contains("Proficiencies");
    contains("Magical Realms");
    contains("Earth:"); contains("Wind:"); contains("Fire:");
    contains("Water:"); contains("Void:");
    contains("effect: active magic");
    absent("Spells under:"); absent("seconds remaining"); absent("\033");
    strcpy(plain, output);
    for (start = plain; *start; start = *end ? end + 1 : end) {
        end = strchr(start, '\n');
        if (!end) end = start + strlen(start);
        CHECK(end - start <= 79);
    }
    F_SET(&player, PANSIC);
    output[0] = 0;
    character_sheet(&player, 2345678, 3);
    contains("\033[");
    without_sgr(stripped);
    CHECK(!strcmp(plain, stripped));

    F_CLR(&player, PANSIC);
    output[0] = 0;
    character_sheet(&player, 1234566, 3);
    contains("(0 more needed)");
    absent("4,294");
    player.level = HD74_LEVEL_CAP;
    output[0] = 0;
    character_sheet(&player, 0, 3);
    contains("(level cap reached)");
    absent("more needed");

    reset();
    state.ward_until[3] = state.ward_until[4] = clock_now + 30;
    state.images = 3;
    F_SET(&player, PBLESS);
    player.lasttime[LT_BLESS].ltime = clock_now;
    player.lasttime[LT_BLESS].interval = 40;
    effects();
    absent("\033");
    strcpy(plain, output);
    F_SET(&player, PANSIC);
    effects();
    contains("\033[");
    without_sgr(stripped);
    CHECK(!strcmp(plain, stripped));
}

int main(void)
{
    test_wards();
    test_legacy_spells();
    test_session_scope();
    test_numbers_and_meters();
    test_character_sheet_and_color();
    puts("PASS: effects charges, timers, refresh, scope, sheet numbers/meters, ANSI on/off");
    return 0;
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--cc", default=os.environ.get("CC", "gcc"))
    args = parser.parse_args()
    candidate = args.candidate.resolve()
    src = candidate / "src_3.00"
    deploy = Path(__file__).resolve().parent
    command_source = (src / "command4.c").read_text("latin-1")

    def staged_include(name):
        included = (deploy / (name + ".inc")).read_text().strip()
        if command_source.count(included) != 1:
            raise RuntimeError(f"Candidate does not contain the current {name}.inc exactly once")
        start = command_source.index(included)
        return command_source[start:start + len(included)]

    helpers = staged_include("sheet-helpers")
    body = staged_include("sheet-body")
    effects = staged_include("effect-command")
    registrations = re.findall(r'\{\s*"(effects?)"\s*,\s*(\d+)\s*,\s*hd_effect\s*\}',
                               (src / "global.c").read_text("latin-1"))
    if sorted(registrations) != [("effect", "248"), ("effects", "248")]:
        raise RuntimeError(f"Wrong effect/effects command registration: {registrations}")
    help_text = (candidate / "help/help.248").read_text()
    if (r"\n" in help_text or len(help_text.splitlines()) < 3 or
            not all(word in help_text for word in ("EFFECT", "effects", "Mirror Images", "info"))):
        raise RuntimeError("Effect help must have real newlines and explain its alias, images and info")
    for number in (74, 75, 76):
        help_text = (candidate / f"help/spell.{number}").read_text()
        if "Check effect." not in help_text or "Check info." in help_text:
            raise RuntimeError(f"Ward help {number} does not direct players to effect")

    code = (PREAMBLE + helpers + "\n" + effects +
            "\nstatic void character_sheet(creature *ply_ptr, unsigned long expneeded, int cnt)\n"
            "{\n    int fd = ply_ptr->fd;\n" + body + "\n}\n" + TESTS)
    with tempfile.TemporaryDirectory(prefix="hollowdeep-sheet-test-") as temporary:
        binary = Path(temporary) / "sheet-test"
        subprocess.run([args.cc, "-m32", "-std=gnu99", "-DHD74_PRIVATE_NATIVE",
                        "-I", str(src), "-x", "c", "-", "-o", str(binary)],
                       input=code, text=True, check=True, timeout=60)
        subprocess.run([str(binary)], check=True, timeout=10)
    print("PASS: staged source matches includes, aliases and help newlines/guidance")


if __name__ == "__main__":
    main()
