"""Patch only random encounters, monster turns and eligible corpse rewards."""
from rarity_hooks import HERE, once

MODULES = ("update.c", "creature.c")

EXTRA = """
static const struct coast_item hunt_prizes[] = {
    {"Shalehide greaves", "greaves", LEGS, ARMOR, 0, 0, 2},
    {"Foamcoil loop", "loop", FINGER, ARMOR, 0, 0, 3},
    {"Galehowl cloak", "cloak", BODY, ARMOR, 0, 0, 5}
};

static void hunt_prize(creature *mob, int i)
{
    object *copy=malloc(sizeof *copy);
    if (!copy) return;
    coast_make(mob,&hunt_prizes[i],"signature",copy);
    oc_enchant(copy,mrand(1,100));
    add_obj_crt(copy,mob);
}
"""


def patch(name, text):
    if "oc_hunter_id(" in text:
        raise ValueError("Hunt hooks already installed")
    common = (HERE / "oceancrest_hunts.inc").read_text()
    if name == "update.c":
        anchor = "void update_random(t)"
        text = once(text, anchor, "#define OC_HUNT_SPAWN\n" + common + "\n" + anchor)
        anchor = "            if(!l)"
        text = once(text, anchor, "            oc_promote(crt_ptr,rom_ptr);\n" + anchor)
        anchor = "i = LT(crt_ptr, LT_HEALS);"
        return once(text, anchor, "oc_special(crt_ptr);\n        " + anchor)
    if name != "creature.c":
        raise ValueError("Unexpected module")
    anchor = "struct coast_item {"
    text = once(text, anchor, common + "\n" + anchor)
    anchor = "else if (strcmp(mob->name, names[i]) || strcmp(mob->key[0], keys[i])) return 0;"
    text = once(text, anchor, """else if ((strcmp(mob->name, names[i]) || strcmp(mob->key[0], keys[i])) &&
               oc_hunter_id(mob,mob->parent_rom,1)<0) return 0;""")
    start = text.index("    memset(item, 0, sizeof *item);", text.index("static int coast_reward("))
    end = text.index("    return 1;", start)
    maker = """static void coast_make(const creature *mob, const struct coast_item *choice,
                       const char *grade, object *item)
{
""" + text[start:end] + "}\n" + EXTRA
    text = text[:start] + "    coast_make(mob,choice,grade,item);\n" + text[end:]
    anchor = "static int coast_reward("
    text = once(text, anchor, maker + "\n" + anchor)
    anchor = "    if (!coast_eligible(mob, killer) || !coast_reward(mob, mrand(1,100), &reward)) return;"
    return once(text, anchor, """    int hunter;
    if (!coast_eligible(mob, killer)) return;
    hunter=oc_hunter_id(mob,mob->parent_rom,1);
    if (hunter>=0) hunt_prize(mob,hunter);
    if (!coast_reward(mob, mrand(1,100), &reward)) return;""")
