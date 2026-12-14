"""Exact source hooks for the reviewed native sanctuary combat paths."""
import re

MODULES = ("command1.c", "command5.c", "command7.c", "command8.c",
           "magic1.c", "magic7.c", "combat.c", "creature.c")


def replace(text, anchor, replacement, label):
    if text.count(anchor) != 1:
        raise ValueError("Unexpected sanctuary hook: " + label)
    return text.replace(anchor, replacement, 1)


def function(text, name, transform):
    matches = list(re.finditer(r"(?ms)^int " + re.escape(name) + r"\(.*?^\}", text))
    if len(matches) != 1:
        raise ValueError("Expected one sanctuary combat function: " + name)
    match = matches[0]
    return text[:match.start()] + transform(match.group()) + text[match.end():]


def guard(actor, indent="    ", silent=False):
    if silent:
        return (indent + "if (" + actor + "->parent_rom &&\n" +
                indent + "    hd_sanctuary_status(" + actor + "->parent_rom->rom_num)) return 0;\n")
    return (indent + "if (" + actor + "->parent_rom) {\n" +
            indent + "    int policy = hd_sanctuary_status(" + actor + "->parent_rom->rom_num);\n" +
            indent + "    if (policy) {\n" +
            indent + '        print(' + actor + '->fd, "%s\\n", hd_sanctuary_message(policy));\n' +
            indent + "        return 0;\n" + indent + "    }\n" + indent + "}\n")


def patch(name, text):
    if name not in MODULES or "hd_sanctuary_status(" in text:
        raise ValueError("Unreviewed or repeated sanctuary source: " + name)
    if '#include "hd_flags.h"' not in text:
        text = replace(text, '#include "mstruct.h"', '#include "mstruct.h"\n#include "hd_flags.h"', name)
    if name == "command1.c":
        # Native command 83 is touch of death. Resolve aliases before denial.
        anchor = "\tif(hd_staff_blocks_command(Ply[fd].ply, cmdlist[cmdno].cmdno)) return 0;\n"
        return replace(text, anchor, anchor + "\tif (cmdlist[cmdno].cmdno == 83) {\n" +
                       guard("Ply[fd].ply", "\t\t") + "\t}\n", name)
    if name == "command5.c":
        anchor = "    fd = ply_ptr->fd;\n"
        return function(text, "attack_crt", lambda body: replace(
            body, anchor, anchor + guard("ply_ptr"), "ordinary melee before attack costs"))
    if name in ("command7.c", "command8.c"):
        anchor = "\trom_ptr = ply_ptr->parent_rom;\n"
        return function(text, "backstab" if name == "command7.c" else "bash",
                        lambda body: replace(body, anchor, anchor + guard("ply_ptr", "\t"), name))
    if name in ("magic1.c", "magic7.c"):
        anchor = "    rom_ptr = ply_ptr->parent_rom;\n"
        return function(text, "offensive_spell" if name == "magic1.c" else "drain_exp",
                        lambda body: replace(body, anchor, anchor + guard("ply_ptr"), name))
    if name == "combat.c":
        anchor = "   rom_ptr = crt_ptr->parent_rom;\n"
        return function(text, "update_combat", lambda body: replace(
            body, anchor, anchor + guard("crt_ptr", "   ", silent=True),
            "automatic combat before enemy and spell processing"))
    anchor = "\tif(att_ptr->type !=MONSTER || atd_ptr->type != MONSTER)"
    return function(text, "attack_mon", lambda body: replace(
        body, anchor, guard("att_ptr", "\t", silent=True) + anchor, "monster versus monster melee"))
