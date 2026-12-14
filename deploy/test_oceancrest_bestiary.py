"""Exercise native death rewards and the personal Bestiary in a temporary world."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

import bestiary_hooks
import hunt_hooks
import rarity_hooks
from test_oceancrest_loot import HERE, PLAN

TEST = r'''
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <stdarg.h>
#include "mstruct.h"
static char output[16384];
static int roll,drops;
static object loot[2];
static void print(int fd,const char *fmt,...) {
    size_t n=strlen(output);
    va_list ap;
    va_start(ap,fmt);
    int used=vsnprintf(output+n,sizeof output-n,fmt,ap);
    va_end(ap);
    assert(used>=0 && (size_t)used<sizeof output-n);
}
static void add_obj_crt(object *o,creature *m) {
    assert(drops<2);
    loot[drops++]=*o;
    free(o);
}
#undef mrand
#define mrand(a,b) roll
#include "candidate.inc"

static void show(creature *p,const char *filter) {
    cmd c={0};
    strcpy(c.str[0],"bestiary");
    strcpy(c.str[1],filter);
    c.num=*filter ? 2 : 1;
    output[0]=0;
    oc_bestiary(p,&c);
    assert(strlen(output)<4096);
}
static creature hero;
static void run(const char *name,const char *keyword,int level,int permanent,int index) {
    creature m={0};
    room r={0};
    etag hit={0};
    struct oc_book b;
    char path[80];
    const struct oc_entry *e=&oc_entries[index];
    assert(!strcmp(e->name,name) && e->level==level);
    strcpy(m.name,name);
    strcpy(m.key[0],keyword);
    if(index>=15) strcpy(m.key[1],oc_hunters[index-15].alias);
    if(permanent) F_SET(&m,MPERMT);
    r.rom_num=8919+level;
    m.type=MONSTER;
    m.level=level;
    hero.parent_rom=m.parent_rom=&r;
    strcpy(hit.enemy,hero.name);
    m.first_enm=&hit;
    drops=0;
    roll=100;
    coast_drop(&m,&hero);
    assert(!drops && oc_read(&hero,&b,path) && !b.kills[index]);
    hit.damage=1;
    output[0]=0;
    coast_drop(&m,&hero);
    assert(drops==(index>=10) && strstr(output,"discovered"));
    assert(!!strstr(output,"title unlocked")==!!(index==4||index==9||index==14||index==17));
    show(&hero,e->key);
    assert(strstr(output,"Kills: 1") && strstr(output,name));
    if(index<10) assert(strstr(output,"No equipment"));
    else assert(strstr(output,e->signature));
    for(roll=1;roll<=10;roll+=9) {
        output[0]=0;
        drops=0;
        coast_drop(&m,&hero);
        assert(!strstr(output,"discovered") && !strstr(output,"title unlocked"));
        assert(drops==1+(index>=15));
        show(&hero,e->key);
        for(int j=0;j<drops;j++) assert(strstr(output,loot[j].key[0]));
    }
    assert(oc_read(&hero,&b,path) && b.kills[index]==3);
    assert(b.drops[index]==(index<10?3:index<15?4:7));
}
int main(void) {
    char path[80];
    struct oc_book b;
    hero.type=PLAYER;
    hero.class=FIGHTER;
    hero.hpcur=5;
    strcpy(hero.name,"Trailhero");
    show(&hero,"");
    assert(strstr(output,"0/18") && !strstr(output,"Rustclaw"));
'''
END = r'''
    show(&hero,"rare");
    assert(strstr(output,"Rare 3/3") && strstr(output,"Galehowl") && !strstr(output,"Wharf rat"));
    show(&hero,"drops");
    assert(strstr(output,"18/18") && strstr(output,"Rustclaw shellguard"));
    show(&hero,"rewards");
    assert(strstr(output,"Field notes complete"));
    strcpy(hero.name,"Otherhero");
    show(&hero,"");
    assert(strstr(output,"0/18"));
    strcpy(hero.name,"../bad");
    assert(!oc_read(&hero,&b,path));
    strcpy(hero.name,"Trailhero");
    assert(oc_read(&hero,&b,path) && oc_total(&b)==18);
    FILE *f=fopen(path,"wb");
    assert(f && fwrite("bad",1,3,f)==3 && !fclose(f));
    show(&hero,"");
    assert(strstr(output,"unavailable"));
    creature rat={0};
    rat.level=1;
    oc_record(&hero,&rat,-1,0);
    struct stat st;
    assert(!stat(path,&st) && st.st_size==3);
    return 0;
}
'''


def check(headers, flags=()):
    source = (HERE/"oceancrest_loot.inc").read_text()
    for hooks in (rarity_hooks, hunt_hooks, bestiary_hooks):
        source = hooks.patch("creature.c", source)
    # Compile both sides of the same conditional in this single test unit.
    source = source.replace("#ifdef OC_BOOK_KILL", "#if 1").replace("#else\nstatic const struct oc_entry", "static const struct oc_entry")
    monsters = sorted(json.loads(PLAN.read_text())["monsters"], key=lambda m: (m["permanent"],m["level"]))
    cases = [(m["name"],m["keyword"],m["level"],m["permanent"]) for m in monsters]
    cases.extend([("Shalehide","crawler",3,0),("Foamcoil","serpent",6,0),("Galehowl","wolf",9,0)])
    assert len(cases)==18
    calls = ['run(%s,%s,%d,%d,%d);' % (json.dumps(n), json.dumps(k), level, perm, i)
             for i,(n,k,level,perm) in enumerate(cases)]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root/"hollowdeep-data").mkdir()
        (root/"candidate.inc").write_text(source)
        subprocess.run(["gcc", "-std=gnu99", *flags, "-I", str(headers), "-I", tmp,
                        "-x", "c", "-", "-o", str(root/"check")], check=True, text=True,
                       input=TEST+"\n".join(calls)+END)
        subprocess.run([str(root/"check")], cwd=root, check=True, timeout=15)
    return "PASS: 18 entries, 54 kills, known drops, titles, isolation and corrupt data"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("headers", type=Path)
    parser.add_argument("--native", action="store_true")
    args = parser.parse_args()
    print(check(args.headers, ["-m32"] if args.native else []))
