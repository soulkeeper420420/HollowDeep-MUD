"""Apply the same native hooks to pinned live sources or disposable test copies."""
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
MODULES = ("creature.c", "command2.c", "command3.c", "hollowdeep_game.c")


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Unexpected rarity hook: " + old[:60])
    return text.replace(old, new)


def patch(name, text):
    if "oc_grade(" in text:
        raise ValueError("Rarity hooks already installed")
    common = (HERE / "oceancrest_rarity.inc").read_text()
    if name == "creature.c":
        anchor = "struct coast_item {"
        text = once(text, anchor, "#define OC_ROLL\n" + common + "\n" + anchor)
        anchor = "copy = malloc(sizeof *copy);\n    if (!copy) return;\n    *copy = reward;"
        return once(text, anchor, "oc_enchant(&reward, mrand(1,100));\n    " + anchor)
    if name == "hollowdeep_game.c":
        anchor = "int hd_identify(creature *player, cmd *command)"
        text = once(text, anchor, "#define OC_IDENTIFY\n" + common + "\n" + anchor)
        anchor = "    type = (unsigned char)item->type;"
        text = once(text, anchor, "    if (oc_grade(item)) name_color = oc_tint(item, color);\n" + anchor)
        anchor = "    identify_flags(player, item, slot, color);"
        return once(text, anchor, "    oc_detail(player->fd, item, color);\n" + anchor)
    if name == "command2.c":
        anchor = "int inventory(ply_ptr, cmnd)"
        text = once(text, anchor, common + "\n" + anchor)
        # Official builds already bound this list and label artifacts.
        color = r'const char *color = artifact && F_ISSET(ply_ptr, PANSIC) ? "\033[36m" : "";'
        if color in text:
            return once(text, color, color[:-3] + "oc_tint(op->obj, F_ISSET(ply_ptr, PANSIC));")
        anchor = 'strcat(str, obj_str(op->obj, m, flags));'
        return once(text, anchor, r'''{
                const char *label = obj_str(op->obj, m, flags);
                const char *tint = oc_tint(op->obj, F_ISSET(ply_ptr, PANSIC));
                const char *reset = *tint ? "\033[0m" : "";
                size_t extra = strlen(label) + strlen(tint) + strlen(reset) + 3;
                if (strlen(str) + extra > 512) {
                    print(fd, "%s\n", str);
                    str[0] = 0;
                }
                if (extra > 512) label = "(item)";
                strcat(str, tint);
                strcat(str, label);
                strcat(str, reset);
            }''')
    if name != "command3.c":
        raise ValueError("Unexpected module")
    anchor = "void equip_list(fd, crt_ptr)"
    text = once(text, anchor, common + "\n" + anchor)
    def colored(match):
        label, item = match.groups()
        return ('{ const char *tint = oc_tint(' + item +
                ', fd >= 0 && fd < PMAX && Ply[fd].ply && F_ISSET(Ply[fd].ply, PANSIC));\n'
                '            print(fd, "' + label + '%s%1i%s\\n", tint, ' + item +
                ', *tint ? "\\033[0m" : ""); }')
    text, count = re.subn(r'print\(fd, "([^"%\n]*)%1i\\n", (crt_ptr->ready\[\w+-1\])\);', colored, text)
    if count != 20:
        raise ValueError(f"Expected 20 equipment displays, found {count}")
    return text
