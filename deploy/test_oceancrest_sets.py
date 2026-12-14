"""Compile the real armor calculation with drops from the Oceancrest generator."""
import argparse
from pathlib import Path
import subprocess
import tempfile

import test_oceancrest_rarity as rarity
from sets_hooks import HERE, patch

CASES = r'''
#define OC_SET_ID
#include "oceancrest_sets.inc"
static int bonus[256];
#include "compute.inc"

static object drop(int level,int grade) {
    creature m={0};
    object o={0};
    m.level=level;
    strcpy(m.name,"Test creature");
    if(grade==3) F_SET(&m,MPERMT);
    assert(coast_reward(&m,grade==1 ? 10 : 1,&o));
    assert(oc_grade(&o)==grade);
    return o;
}
static void verify(creature *p,int expected) {
    int i,base=100;
    for(i=0;i<MAXWEAR;i++) if(p->ready[i]) base-=p->ready[i]->armor;
    compute_ac(p);
    assert(oc_best(p)==expected && p->armor==base-expected);
}
int main(void) {
    object gear[4][3]={{drop(1,1),drop(2,1),drop(2,3)},
        {drop(4,1),drop(6,1),drop(4,3)}, {drop(9,1),drop(6,2),drop(10,2)},
        {drop(8,1),drop(2,2),drop(10,3)}};
    creature p={0};
    int i,j,mask;
    p.fd=1;
    assert(OC_GROUPS==4);
    for(i=0;i<4;i++) {
        for(mask=0;mask<8;mask++) {
            int count=0;
            memset(p.ready,0,sizeof p.ready);
            for(j=0;j<3;j++) if(mask & (1<<j)) {
                object *o=&gear[i][j];
                p.ready[o->wearflag-1]=o;
                count++;
            }
            assert(oc_worn(&p,&oc_groups[i])==count);
            verify(&p,count>1 ? count-1 : 0);
        }
        oc_set_detail(&p,&gear[i][0]);
        assert(strstr(output,"Best set bonus: +2 AC"));
        gear[i][0].shotscur=0;
        verify(&p,1);
        gear[i][0].shotscur=80;
        gear[i][0].key[2][0]='X';
        verify(&p,1);
        gear[i][0].key[2][0]='o';
        for(j=0;j<3;j++) oc_enchant(&gear[i][j],1);
        verify(&p,2);
    }
    object copy=gear[3][1];
    p.ready[FINGER8-1]=&copy;
    p.ready[HEAD-1]=NULL;
    verify(&p,1);
    p.ready[FINGER1-1]=NULL;
    verify(&p,1);
    p.ready[NECK2-1]=&gear[1][2];
    p.ready[ARMS-1]=&gear[1][1];
    verify(&p,1);
    p.ready[BODY-1]=NULL;
    verify(&p,1);
    p.ready[NECK2-1]=NULL;
    verify(&p,0);
    p.ready[FEET-1]=&gear[1][0];
    verify(&p,1);
    assert(hi_write(&gear[1][0],HI_SET,1,""));
    verify(&p,0);
    assert(hi_write(&gear[1][1],HI_SET,1,""));
    verify(&p,2);
    return 0;
}
'''


def check(headers, flags=()):
    player = (headers / "player.c").read_text(encoding="latin1")
    if "oc_best(" not in player:
        player = patch("player.c", player)
    begin = player.index("void compute_ac(ply_ptr)")
    body = player[begin:player.index("\n}", begin)+2]
    assert "ac -= oc_best(ply_ptr);" in body
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root/"compute.inc").write_text(body)
        loot = (HERE/"oceancrest_loot.inc").read_text()
        (root/"coast_with_rarity.inc").write_text("#define OC_IDENTIFY\n"+rarity.patch("creature.c", loot))
        test = rarity.TEST.split("static void check(")[0]+CASES
        subprocess.run(["gcc", "-std=gnu99", *flags, "-I", str(headers), "-I", tmp, "-I", str(HERE),
                        "-I", str(HERE.parent/"engine/extensions"), "-x", "c", "-", "-o", str(root/"check")],
                       input=test, text=True, check=True)
        subprocess.run([str(root/"check")], timeout=15, check=True)
    return "PASS: 32 combinations, affixes, duplicates, removal, marks and AC"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("headers", type=Path)
    parser.add_argument("--native", action="store_true")
    args = parser.parse_args()
    print(check(args.headers, ["-m32"] if args.native else []))
