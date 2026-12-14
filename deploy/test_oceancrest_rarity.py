"""Check each actual Oceancrest gear template with all 100 affix rolls."""
import argparse
from pathlib import Path
import subprocess
import tempfile

from rarity_hooks import HERE, patch

TEST = r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdarg.h>
#include <string.h>
#include "mstruct.h"
#include "hd_item_flags.h"
static char output[1024];
static void print(int fd, const char *format, ...) {
    va_list args;
    assert(fd == 1);
    va_start(args, format);
    vsnprintf(output, sizeof output, format, args);
    va_end(args);
}
static void add_obj_crt(object *o, creature *m) { abort(); }
#include "coast_with_rarity.inc"

static void check(int level, int grade) {
    object base, o, copy;
    creature mob = {0};
    int roll, enchanted = 0;
    mob.level = level;
    strcpy(mob.name, "Test creature");
    if (grade == 3) F_SET(&mob, MPERMT);
    assert(coast_reward(&mob, grade == 1 ? 10 : 1, &base));
    assert(oc_grade(&base) == grade);
    oc_detail(1, &base, 0);
    assert(strstr(output, "Affix: None"));
    for (roll = 1; roll <= 100; ++roll) {
        o = base;
        assert(hi_write(&o, HI_SET | HI_SALVAGE, 1, ""));
        oc_enchant(&o, roll);
        assert(hi_mask(&o) == (HI_SET | HI_SALVAGE));
        assert(!memcmp(o.key,base.key,sizeof o.key));
        assert(!strchr(o.name, 27) && !strchr(o.description,27));
        assert(oc_grade(&o) == grade && !*oc_tint(&o,0));
        assert(!strcmp(oc_tint(&o,1),grade==1 ? "\033[32m" : grade==2 ? "\033[36m" : "\033[1;33m"));
        assert(o.shotscur == o.shotsmax);
        assert(o.type == base.type && o.wearflag == base.wearflag);
        assert(o.value == base.value && o.weight == base.weight);
        assert((base.armor > 5) == (o.armor > 5));
        oc_detail(1, &o, 0);
        assert(!strchr(output,27));
        assert(strstr(output, grade == 1 ? "Trail" : grade == 2 ? "Rare" : "Signature"));
        if (grade == 1 && roll > 25) {
            assert(!strcmp(o.name,base.name) && strstr(output,"None"));
            assert(o.shotsmax == base.shotsmax && o.armor == base.armor && o.pdice == base.pdice);
        } else {
            int ac=o.armor-base.armor, dmg=o.pdice-base.pdice, dur=o.shotsmax-base.shotsmax;
            assert((ac!=0)+(dmg!=0)+(dur!=0)==1);
            assert(strstr(o.name,base.name) && strcmp(o.name,base.name));
            assert(!strstr(output,"None"));
            if (ac) assert(o.type == ARMOR && strstr(output,ac==1 ? "+1 AC" : "+2 AC"));
            if (dmg) assert(o.wearflag == WIELD && strstr(output,dmg==1 ? "+1 damage" : "+2 damage"));
            if (dur) assert(strstr(output,dur==40 ? "+40 durability" : "+60 durability"));
            enchanted++;
        }
        copy=o;
        oc_detail(1,&o,1);
        assert(strstr(output,oc_tint(&o,1)) && strstr(output,"\033[0m"));
        assert(!memcmp(&copy,&o,sizeof o));
    }
    assert(enchanted == (grade==1 ? 25 : 100));
}
int main(void) {
    int i;
    object plain = {0}, original;
    strcpy(plain.name, "Keen knife");
    plain.wearflag = WIELD;
    original = plain;
    oc_enchant(&plain, 1);
    assert(!oc_grade(&plain) && !memcmp(&plain,&original,sizeof plain));
    for (i=1; i<=10; ++i) {
        check(i,1);
        if (!(i%2)) {check(i,2);check(i,3);}
    }
    return 0;
}
'''


def check(headers, flags=()):
    loot = (HERE / "oceancrest_loot.inc").read_text()
    hooked = patch("creature.c", loot)
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / "rarity"
        (Path(tmp) / "coast_with_rarity.inc").write_text("#define OC_IDENTIFY\n" + hooked)
        subprocess.run(["gcc", "-std=gnu99", *flags, "-I", str(headers), "-I", tmp,
                        "-I", str(HERE.parent/"engine/extensions"),
                        "-x", "c", "-", "-o", str(binary)], input=TEST, text=True, check=True)
        subprocess.run([str(binary)], timeout=15, check=True)
    return "PASS: 20 items x 100 rolls, plain/ANSI, marks, armor access and legacy items"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("headers", type=Path)
    parser.add_argument("--native", action="store_true")
    args = parser.parse_args()
    print(check(args.headers, ["-m32"] if args.native else []))
