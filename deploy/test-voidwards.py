"""Exercise the staged 32-bit ward functions with deterministic time and rolls."""
from pathlib import Path
import subprocess
import sys
import tempfile

src = Path(sys.argv[1]).resolve() / "src_3.00"
magic = (src / "magic1.c").read_text("latin1")
code = """
#include <string.h>
#include <assert.h>
#include "mstruct.h"
#undef mrand
#define mrand(a,b) roll
#define time(a) 100L
#define print(...) ((void)0)
#define hd_artifact_monster_hit(p,d) (d)
static int roll;
static extra state;
static extra *ward_state(creature *p) { return p->type == PLAYER ? &state : NULL; }
""" + magic[magic.index("void hd_clear_wards("):magic.index("static int ward_cast(")] + magic[magic.index("static void backlash("):magic.index("int hd_resist_earth(creature *p, cmd *c, int how)")]+ """
int main(void) {
    creature m = {0}, p = {0};
    p.type = PLAYER;
    p.mpcur = 30;
    m.type = MONSTER;
    m.hpcur = 100;
    state.ward_until[6] = state.ward_until[7] = state.ward_until[8] = 101;
    assert(hd_void_drain(&m,&p,100) == 50);
    assert(hd_void_drain(&p,&p,100) == 100);
    assert(ward_magic(&m,&p,VOID_REALM,30) == 10 && p.mpcur == 25);
    assert(ward_magic(&p,&p,FIRE,30) == 30 && p.mpcur == 25);
    state.ward_until[0] = 101;
    assert(ward_magic(&m,&p,EARTH,30) == 14 && p.mpcur == 19);
    state.ward_until[4] = 101;
    assert(ward_magic(&m,&p,FIRE,30) == 0 && p.mpcur == 19);
    state.ward_until[3] = 101;
    state.images = 1;
    roll = 20;
    assert(hd_ward_melee(&m,&p,30) == 0 && p.mpcur == 19 && !state.images);
    assert(hd_ward_melee(&m,&p,30) == 0 && p.mpcur == 19);
    roll = 21;
    assert(hd_ward_melee(&m,&p,30) == 20 && p.mpcur == 9);
    assert(hd_ward_melee(&m,&p,30) == 21 && p.mpcur == 0);
    assert(hd_ward_melee(&m,&p,30) == 30 && !p.mpcur);
    p.mpcur = 30;
    F_SET(&m, MDMFOL);
    assert(hd_void_drain(&m,&p,100) == 100);
    assert(hd_ward_melee(&m,&p,30) == 30 && p.mpcur == 30);
    F_CLR(&m, MDMFOL);
    state.ward_until[6] = state.ward_until[7] = state.ward_until[8] = 100;
    roll = 1;
    assert(hd_void_drain(&m,&p,100) == 100);
    assert(hd_ward_melee(&m,&p,30) == 30 && p.mpcur == 30);
    state.ward_until[6] = state.ward_until[7] = state.ward_until[8] = 101;
    hd_clear_wards(&p);
    assert(!state.ward_until[6] && !state.ward_until[7] && !state.ward_until[8]);
    return 0;
}
"""
if "--mirror5" in sys.argv:
    assignment, = (line for line in magic.splitlines() if "if (index == 3) state->images =" in line)
    marker = "int main(void) {"
    code = code.replace(marker, """
static void arm_images(extra *state, int index) {
    state->ward_until[index] = 160;
    """ + assignment + """
}
""" + marker)
    marker = "    state.ward_until[6] = state.ward_until[7] = state.ward_until[8] = 101;"
    code = code.replace(marker, """
    {
        int hit;
        arm_images(&state, 3);
        assert(state.images == 5);
        for (hit = 1; hit <= 5; hit++) {
            assert(hd_ward_melee(&m,&p,17) == 0);
            assert(state.images == 5 - hit);
        }
        assert(state.ward_until[3] == 0);
        assert(hd_ward_melee(&m,&p,17) == 17);
        arm_images(&state, 3);
        state.ward_until[3] = 100;
        assert(hd_ward_melee(&m,&p,17) == 17);
        hd_clear_wards(&p);
    }
""" + marker, 1)
with tempfile.TemporaryDirectory(dir=src.parent.parent) as temp:
    binary = Path(temp) / "wardtest"
    subprocess.run(["gcc", "-m32", "-I", str(src), "-x", "c", "-", "-o", str(binary)],
                   input=code, text=True, check=True)
    subprocess.run([str(binary)], check=True)
print("PASS: ward mitigation, precedence, exclusions, expiry and cleanup")
