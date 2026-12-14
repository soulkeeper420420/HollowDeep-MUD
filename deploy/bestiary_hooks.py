"""Register the native Bestiary and observe eligible loot without extra rolls."""
from rarity_hooks import HERE, once

MODULES = ("global.c", "creature.c")


def patch(name, text):
    common = (HERE / "oceancrest_bestiary.inc").read_text()
    if "oc_book" in text or '"bestiary"' in text:
        raise ValueError("Bestiary hook already installed")
    if name == "global.c":
        anchor = '#include "mextern.h"'
        text = once(text, anchor, anchor+"\n"+common)
        anchor = '{ "identify", 245, hd_identify },'
        return once(text, anchor, anchor+'\n    { "bestiary", 260, oc_bestiary },')
    if name != "creature.c":
        raise ValueError("Unexpected module")
    anchor = "static void hunt_prize(creature *mob, int i)"
    text = once(text, anchor, "#define OC_BOOK_KILL\n"+common+"\nstatic int hunt_prize(creature *mob, int i)")
    text = once(text, "if (!copy) return;\n    coast_make", "if (!copy) return 0;\n    coast_make")
    text = once(text, "    add_obj_crt(copy,mob);\n}", "    add_obj_crt(copy,mob);\n    return 1;\n}")
    anchor = "    if (hunter>=0) hunt_prize(mob,hunter);"
    start = text.index(anchor)
    end = text.index("\n}", start)
    return text[:start]+"""    {
        unsigned seen=0;
        if (hunter>=0 && hunt_prize(mob,hunter)) seen=4;
        if (coast_reward(mob, mrand(1,100), &reward)) {
            oc_enchant(&reward, mrand(1,100));
            copy=malloc(sizeof *copy);
            if (copy) {
                *copy=reward;
                add_obj_crt(copy,mob);
                seen |= 1u << (oc_grade(&reward)-1);
            }
        }
        oc_record(killer,mob,hunter,seen);
    }"""+text[end:]
