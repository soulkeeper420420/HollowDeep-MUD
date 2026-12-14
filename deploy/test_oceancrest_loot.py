"""Compile the actual Oceancrest table against supplied native headers."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
PLAN = HERE.parent / "content/oceancrest-beginner-hunts.json"
TEST = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#include "mstruct.h"
static int rolls, drops, next_roll;
static object received;
static void add_obj_crt(object *item, creature *mob) {
    assert(mob->type == MONSTER);
    received = *item;
    free(item);
    drops++;
}
#undef mrand
#define mrand(a,b) (++rolls, next_roll)
#include "oceancrest_loot.inc"

static void denied(creature *mob, creature *player) {
    rolls = drops = 0;
    coast_drop(mob, player);
    assert(!rolls && !drops);
}
static void run(const char *name, const char *key, int level, int permanent) {
    room where = {0};
    creature m = {0}, p = {0};
    etag hit = {0};
    strcpy(m.name, name);
    strcpy(m.key[0], key);
    strcpy(p.name, "Trailhero");
    strcpy(hit.enemy, p.name);
    m.first_enm = &hit;
    hit.damage = 1;
    m.level = level;
    where.rom_num = 8919 + level;
    p.parent_rom = m.parent_rom = &where;
    p.type = PLAYER;
    p.hpcur = 1;
    p.class = FIGHTER;
    m.type = MONSTER;
    if (permanent) F_SET(&m, MPERMT);
    for (next_roll=1; next_roll<=100; next_roll++) {
        rolls = drops = 0;
        coast_drop(&m, &p);
        assert(rolls == 1 && drops == (permanent || next_roll <= 25));
        if (!drops) continue;
        assert(!strcmp(received.key[1],permanent ? "signature" : next_roll<=5 ? "rare" : "trail"));
        assert(!received.value && !received.first_obj && !received.parent_crt);
        assert(received.shotscur == 80 + level * 10 && received.shotscur == received.shotsmax);
        assert(strstr(received.description, name) && *received.key[0]);
        if (received.type == ARMOR)
            assert(received.wearflag >= BODY && received.wearflag <= FINGER && received.armor > 0);
        else
            assert(received.wearflag == WIELD && received.ndice == 1 && received.sdice >= 7);
        if (next_roll == 1 || (!permanent && next_roll == 6)) puts(received.name);
    }
    hit.damage = 0; denied(&m,&p); hit.damage = 1;
    hit.enemy[0] = 'X'; denied(&m,&p); hit.enemy[0] = 'T';
    m.first_enm = NULL; denied(&m,&p); m.first_enm = &hit;
    p.hpcur = 0; denied(&m,&p); p.hpcur = 1;
    p.class = CARETAKER; denied(&m,&p); p.class = FIGHTER;
    p.type = MONSTER; denied(&m,&p); p.type = PLAYER;
    p.parent_rom = NULL; denied(&m,&p); p.parent_rom = &where;
    where.rom_num++; denied(&m,&p); where.rom_num--;
    F_SET(&m,MTRADE); denied(&m,&p); F_CLR(&m,MTRADE);
    F_SET(&m,MDMFOL); denied(&m,&p); F_CLR(&m,MDMFOL);
    F_SET(&m,MCHARM); denied(&m,&p); F_CLR(&m,MCHARM);
    m.key[0][0] = '?'; denied(&m,&p); strcpy(m.key[0], key);
    m.name[0] = '?'; denied(&m,&p); strcpy(m.name, name);
    if (permanent) F_CLR(&m,MPERMT); else F_SET(&m,MPERMT);
    denied(&m,&p);
}
int main(void) {
'''


def check(headers, flags=()):
    monsters = json.loads(PLAN.read_text())["monsters"]
    if len(monsters) != 15:
        raise ValueError("Unexpected encounter count")
    calls = [f'run({json.dumps(m["name"])}, {json.dumps(m["keyword"])}, {int(m["level"])}, {int(m["permanent"])});'
             for m in monsters]
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "check"
        subprocess.run(["gcc", "-std=gnu99", *flags, "-I", str(headers), "-I", str(HERE),
                        "-x", "c", "-", "-o", str(exe)], check=True,
                       input=TEST + "\n".join(calls) + "\nreturn 0;}", text=True)
        rewards = subprocess.check_output([str(exe)], text=True).splitlines()
    if len(rewards) != 25 or len(set(rewards)) != 20:
        raise ValueError("Unexpected reward distribution")
    return dict(rolls=1500, exclusions=210, items=20)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("headers", type=Path)
    parser.add_argument("--native", action="store_true")
    args = parser.parse_args()
    print(check(args.headers, ["-m32"] if args.native else []))
