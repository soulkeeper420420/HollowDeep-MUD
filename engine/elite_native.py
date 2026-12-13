"""Exact elite hooks for the checksum-pinned portable Mordor preparation.

Private production sources have additional combat and persistence boundaries;
their guarded deployment adapter supplies independently reviewed anchors.
"""
import re


def replace_once(text, before, after, label):
    if text.count(before) != 1:
        raise ValueError(f"{label}: expected exactly one native anchor")
    return text.replace(before, after, 1)


def function(text, name, transform):
    pattern = r"(?ms)^(?:int|void) " + re.escape(name) + r"\(.*?^\}"
    matches = list(re.finditer(pattern, text))
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one native {name} function")
    match = matches[0]
    return text[:match.start()] + transform(match[0]) + text[match.end():]


def loot_block(contributor="ply_ptr", indentation="                "):
    """The caller has already established a positive native XP award."""
    return "\n".join(indentation + line if line else "" for line in (
        f"if (hd_elite_drop_ready(crt_ptr, {contributor})) {{",
        "    object hd_elite_item;",
        f"    if (hd_elite_drop(crt_ptr, {contributor}, mrand(1, 100), &hd_elite_item)) {{",
        "        object *hd_elite_loot = (object *)malloc(sizeof(object));",
        '        if (!hd_elite_loot) merror("regional elite loot", FATAL);',
        "        else {",
        "            *hd_elite_loot = hd_elite_item;",
        "            add_obj_crt(hd_elite_loot, crt_ptr);",
        "        }",
        "    }",
        "}",
    ))


def patch_portable(name, text):
    """Return a complete file with only reviewed elite insertions changed."""
    if name not in ("room.c", "files1.c", "combat.c", "command5.c", "creature.c"):
        raise ValueError("No portable elite hooks for " + name)
    if "hd_elite_" in text or '"hollowdeep_elite.h"' in text:
        raise ValueError("Elite hooks are already present")
    text = replace_once(text, '#include "mstruct.h"',
                        '#include "mstruct.h"\n#include "hollowdeep_elite.h"', name + " include")
    if name == "room.c":
        text = function(text, "add_permcrt_rom", lambda body: replace_once(
            body, "\t\t\tadd_crt_rom(crt_ptr, rom_ptr);",
            "\t\t\tadd_crt_rom(crt_ptr, rom_ptr);\n"
            "            hd_elite_spawn(crt_ptr, rom_ptr->perm_mon[i].misc);", "natural permanent origin"))
        return function(text, "del_ply_rom", lambda body: replace_once(
            body, "\tply_ptr->parent_rom = 0;",
            "    hd_elite_depart(ply_ptr);\n\tply_ptr->parent_rom = 0;", "player departure"))
    if name == "files1.c":
        text = function(text, "free_crt", lambda body: replace_once(
            body, "\tint\ti;\n", "\tint\ti;\n    hd_elite_forget(crt_ptr);\n", "creature lifetime"))
        return function(text, "read_rom", lambda body: replace_once(
            body, "\tif(error)\n\t\treturn(-1);\n\telse\n\t\treturn(0);",
            "\tif(error)\n\t\treturn(-1);\n"
            "    hd_elite_restore_room(rom_ptr);\n\treturn(0);", "successful room restore"))
    if name == "command5.c":
        return function(text, "attack_crt", lambda body: replace_once(
            body, '        print(fd, "You hit for %d damage.\\n", n);',
            '        n = hd_elite_physical(crt_ptr, ply_ptr, n);\n'
            '        print(fd, "You hit for %d damage.\\n", n);', "physical defense ordering"))
    if name == "combat.c":
        def combat(body):
            body = replace_once(body, "   int      n = 0,rtn = 0,p = 0,fd,t = 0;",
                                "   int      n = 0,rtn = 0,p = 0,fd,t = 0;\n"
                                "   long hd_elite_now;", "turn timestamp declaration")
            body = replace_once(body, "   crt_ptr->NUMHITS++;",
                                "   hd_elite_now = time(0);\n"
                                "   if (!p && hd_elite_before_attack(crt_ptr, att_ptr, hd_elite_now)) return 0;\n"
                                "   crt_ptr->NUMHITS++;", "telegraph before attack roll")
            return replace_once(body, "      else\n        n = mdice(crt_ptr);",
                                "      else {\n        n = mdice(crt_ptr);\n"
                                "        n = hd_elite_outgoing(crt_ptr, att_ptr, n, hd_elite_now);\n"
                                "      }", "ordinary melee damage")
        return function(text, "update_combat", combat)

    def death(body):
        body = replace_once(body, "        struct hd_party_rewards party;\n",
                            "        struct hd_party_rewards party;\n"
                            "        hd_elite_prepare_death(crt_ptr);\n", "named elite death state")
        anchor = "                ply_ptr->experience += expdiv;"
        return replace_once(body, anchor, anchor + "\n                if (expdiv > 0) {\n" +
                            loot_block(indentation="                    ") + "\n                }",
                            "positive XP contributor loot")
    return function(text, "die", death)
