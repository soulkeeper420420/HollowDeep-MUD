"""Check the native Mindflare roll and interruption without random combat timing."""
import subprocess
import sys
import tempfile
from pathlib import Path

source = Path(sys.argv[1]).resolve() / "src_3.00"
attack = (source / "magic1.c").read_text("latin1")
combat = (source / "update.c").read_text("latin1")
start = attack.index("if (kind == 4 && damage > 0")
arm = attack[start:attack.index("if (kind == 5 && damage > 0", start)]
start = combat.index("if (crt_ptr->type == MONSTER && crt_ptr->lasttime[44]")
block = combat[start:combat.index("for(i=0; i<16;", start)]
test = """
#include <assert.h>
#include <string.h>
#include "mstruct.h"
#define print(...) ((void)0)
#define time(x) clock_test
#undef mrand
#define mrand(a,b) roll
static long clock_test = 100;
static void flare(creature *m, int damage, int rank, int roll) {
    int kind = 4;
""" + arm + """
}
static int attempt(creature *crt_ptr, creature *att_ptr) {
""" + block + """
    return 0;
}
int main(void) {
    creature m = {0}, p = {0};
    m.type = MONSTER;
    m.hpcur = 100;
    p.type = PLAYER;
    flare(&m, 15, 0, 1);
    assert(!attempt(&m, &p));
    F_SET(&m, MMAGIC);
    flare(&m, 15, 0, 36);
    assert(!attempt(&m, &p));
    flare(&m, 15, 0, 35);
    assert(attempt(&m, &p));
    assert(!attempt(&m, &p));
    flare(&m, 15, 100, 60);
    assert(attempt(&m, &p));
    flare(&m, 15, 100, 61);
    assert(!attempt(&m, &p));
    flare(&m, 0, 100, 1);
    assert(!attempt(&m, &p));
    flare(&m, 15, 100, 1);
    clock_test += 9;
    assert(!attempt(&m, &p));
    return 0;
}
"""
with tempfile.TemporaryDirectory(dir=source.parent.parent) as temp:
    binary = Path(temp) / "test"
    subprocess.run(["gcc", "-m32", "-I", str(source), "-x", "c", "-", "-o", str(binary)],
                   input=test, text=True, check=True)
    subprocess.run([str(binary)], check=True)
print("PASS: Mindflare thresholds, immunity, one-shot and expiry")
