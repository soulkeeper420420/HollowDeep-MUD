"""Resolve fatal incoming hits before retaliation in the native combat loop."""
from pathlib import Path
import subprocess
import tempfile

START = "if(att_ptr->type == PLAYER && !F_ISSET(att_ptr, PNOAAT) && !p)"
DEAD = "if(att_ptr->hpcur < 1)"
FLEE = "else if(F_ISSET(att_ptr, PWIMPY))"


def sections(text):
    if any(text.count(s) != 1 for s in (START, DEAD, FLEE)):
        raise ValueError("Unexpected combat structure")
    a, b, c = [text.index(s) for s in (START, DEAD, FLEE)]
    if not a < b < c or text[a:b].count("attack_crt(att_ptr, crt_ptr)") != 2:
        raise ValueError("Unexpected retaliation paths")
    if text[b:c].count("die(att_ptr, crt_ptr);") != 1 or "return 1;" not in text[b:c]:
        raise ValueError("Unexpected death handler")
    return a, b, c


def transform(text):
    a, b, c = sections(text)
    return text[:a] + text[b:c] + text[a:b] + text[c+len("else "):]


def regression(text, cc="gcc", flags=()):
    """Compile the actual extracted branches with counted death and attack callbacks."""
    a, b, c = sections(text)
    snippets = [text[a:c], text[b:c] + text[a:b]]
    harness = """
#include <assert.h>
typedef struct { int hpcur, type, fd, auto_off; struct { int ltime; } lasttime[1]; } Actor;
#define PLAYER 1
#define MONSTER 2
#define ANSI(...) ((void)0)
#define print(...) ((void)0)
#define broadcast_rom2(...) ((void)0)
#define F_ISSET(x,y) ((x)->auto_off)
#define LT_ATTCK 0
#define LT(x,y) ((x)->lasttime[0].ltime)
static int deaths, attacks, lethal;
static int attack_crt(Actor *x, Actor *y) { attacks++; return lethal; }
static void die(Actor *x, Actor *y) { deaths++; }
"""
    for i, branch in enumerate(snippets):
        harness += f"""
static int run{i}(int hp, int off, int ready) {{
    Actor victim = {{hp, PLAYER, 0, off}}, enemy = {{5, MONSTER}};
    Actor *att_ptr=&victim, *crt_ptr=&enemy;
    int p=0, t=1, rtn=0;
    victim.lasttime[0].ltime = !ready;
    deaths=attacks=0;
    {branch}
    return 0;
}}
"""
    harness += """
int main(void) {
    lethal=1;
    assert(run0(0,0,1)==1 && deaths==0 && attacks==1);
    for(int hp=-1;hp<=1;hp++)
      for(int off=0;off<=1;off++)
        for(int ready=0;ready<=1;ready++)
          for(lethal=0;lethal<=1;lethal++) {
            int can = hp>0 && (!off || ready);
            int result=run1(hp,off,ready);
            assert(deaths==(hp<=0) && attacks==can);
            assert(result==(hp<=0 || (can && lethal)));
          }
}
"""
    if transform(text)[a:c] != snippets[1]:
        raise ValueError("Test and staged combat branches differ")
    with tempfile.TemporaryDirectory() as tmp:
        test = Path(tmp) / "combat"
        subprocess.run([cc, *flags, "-std=c99", "-x", "c", "-", "-o", str(test)],
                       text=True, input=harness, check=True)
        subprocess.run([str(test)], check=True, timeout=5)
    print("PASS: original zero-HP regression reproduced and 24 corrected outcomes verified")
