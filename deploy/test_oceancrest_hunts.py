"""Exercise production wanderer promotion, monster turns and corpse rolls."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

import hunt_hooks
import rarity_hooks
from test_oceancrest_loot import HERE, PLAN

TEST = r'''
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include "mstruct.h"
static int roll, drops, announcements;
static object loot[2];
static void add_obj_crt(object *o, creature *m) {
    assert(drops<2);
    loot[drops++]=*o;
    free(o);
}
static void broadcast_rom(int fd,int number,const char *fmt,const char *message) {
    assert(fd==-1 && number>=8922 && number<=8928 && !strcmp(fmt,"%s") && *message);
    announcements++;
}
#undef mrand
#define mrand(a,b) (roll)
#define OC_HUNT_SPAWN
#include "candidate.inc"

static void run(const char *name,const char *key,int level,int permanent,int expected) {
    room r={0};
    creature base={0},m,p={0};
    etag hit={0};
    ctag tag={0};
    strcpy(base.name,name);
    strcpy(base.key[0],key);
    base.type=MONSTER;
    base.level=level;
    base.hpcur=base.hpmax=40;
    base.armor=80;
    if (permanent) F_SET(&base,MPERMT);
    r.rom_num=8919+level;
    p.parent_rom=base.parent_rom=&r;
    p.type=PLAYER;
    p.class=FIGHTER;
    p.hpcur=10;
    strcpy(p.name,"Trailhero");
    strcpy(hit.enemy,p.name);
    hit.damage=1;
    for (roll=1;roll<=100;roll++) {
        m=base;
        oc_promote(&m,&r);
        if (expected<0 || roll>5) assert(!memcmp(&m,&base,sizeof m));
        else assert(oc_hunter_id(&m,&r,1)==expected);
        m=base;
        m.first_enm=&hit;
        drops=0;
        coast_drop(&m,&p);
        assert(drops==(permanent || roll<=25));
    }
    if (expected<0) return;
    roll=1;
    m=base;
    oc_promote(&m,&r);
    tag.crt=&m;
    r.first_mon=&tag;
    creature second=base;
    oc_promote(&second,&r);
    assert(!memcmp(&second,&base,sizeof base));
    r.first_mon=NULL;
    r.rom_num++;
    oc_promote(&second,&r);
    assert(!memcmp(&second,&base,sizeof base));
    r.rom_num--;
    announcements=0;
    m.hpcur=20;
    oc_special(&m);
    m.first_enm=&hit;
    m.hpcur=21;
    oc_special(&m);
    assert(!announcements);
    m.hpcur=20;
    oc_special(&m);
    oc_special(&m);
    assert(announcements==1 && m.armor==80-3*(expected==0));
    assert(m.hpcur==20+5*(expected==1) && m.pdice==(expected==2));
    const char *keys[]={"greaves","loop","cloak"};
    for (roll=1;roll<=100;roll++) {
        drops=0;
        coast_drop(&m,&p);
        assert(drops==1+(roll<=25));
        assert(!strcmp(loot[0].key[0],keys[expected]) && oc_grade(&loot[0])==3);
        assert(loot[0].type==ARMOR && loot[0].wearflag==hunt_prizes[expected].slot);
        assert(loot[0].shotscur>80+10*level || loot[0].armor>hunt_prizes[expected].ac);
        if (drops==2) assert(oc_grade(&loot[1])==(roll<=5 ? 2 : 1));
    }
    drops=0;
    hit.damage=0;
    coast_drop(&m,&p);
    hit.damage=1;
    p.class=CARETAKER;
    coast_drop(&m,&p);
    p.class=FIGHTER;
    r.rom_num++;
    coast_drop(&m,&p);
    r.rom_num--;
    F_SET(&m,MCHARM);
    coast_drop(&m,&p);
    assert(!drops);
}
int main(void) {
'''


def check(headers, flags=()):
    loot = (HERE/"oceancrest_loot.inc").read_text()
    source = hunt_hooks.patch("creature.c", rarity_hooks.patch("creature.c", loot))
    monsters = json.loads(PLAN.read_text())["monsters"]
    assert len(monsters) == 15
    calls = []
    for m in monsters:
        index = {"crawler": 0, "serpent": 1, "wolf": 2}.get(m["keyword"], -1)
        calls.append('run(%s,%s,%d,%d,%d);' % (json.dumps(m["name"]), json.dumps(m["keyword"]),
                                              m["level"], m["permanent"], index))
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root/"candidate.inc").write_text(source)
        subprocess.run(["gcc", "-std=gnu99", *flags, "-I", str(headers), "-I", tmp,
                        "-x", "c", "-", "-o", str(root/"check")], check=True, text=True,
                       input=TEST+"\n".join(calls)+"\nreturn 0;}")
        subprocess.run([str(root/"check")], check=True, timeout=15)
    return "PASS: 1500 spawns, 1500 normal rolls, 300 rare kills and 3 moves"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("headers", type=Path)
    parser.add_argument("--native", action="store_true")
    args = parser.parse_args()
    print(check(args.headers, ["-m32"] if args.native else []))
