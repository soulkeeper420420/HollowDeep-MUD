"""Install set accounting in the native AC and identify paths."""
from rarity_hooks import HERE, once

MODULES = ("player.c", "hollowdeep_game.c")


def patch(name, text):
    if "oc_best(" in text:
        raise ValueError("Set hooks already installed")
    common = (HERE / "oceancrest_sets.inc").read_text()
    if name == "player.c":
        anchor = "void compute_ac(ply_ptr)"
        text = once(text, anchor, common + "\n" + anchor)
        return once(text, "ac -= hi_armor(ply_ptr);", "ac -= oc_best(ply_ptr);")
    if name != "hollowdeep_game.c":
        raise ValueError("Unexpected module")
    anchor = "int hd_identify(creature *player, cmd *command)"
    text = once(text, anchor, "#define OC_SET_ID\n" + common + "\n" + anchor)
    anchor = "    oc_detail(player->fd, item, color);"
    return once(text, anchor, anchor + "\n    oc_set_detail(player, item);")
