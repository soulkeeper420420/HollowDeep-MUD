#!/usr/bin/env python3
"""Copy a reviewed native source tree into a NEW source-only staging directory.

No world rooms, character records, binaries, service actions, or native writes.
Refuse unexpected anchor counts. Build and replay are separate operations.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import shutil
from huntguide_catalog import check as check_huntguide_catalog

HERE = Path(__file__).resolve().parent
SUPPORT = ("finder.c", "finder.h", "adapter.c", "adapter.h", "native_bridge.c", "native_bridge.h", "native_ready.inc", "native_event.inc", "native_showid.inc", "native_compare.inc", "native_cooldowns.inc", "native_daily.inc", "native_skillmaster.inc", "native_proficiencies.inc", "skillmaster.h", "native_huntguide.inc", "native_huntguide_data.inc", "native_huntguide_catalog.h", "native_huntplan.inc", "native_firststeps.inc", "native_spy.c", "native_spy.h")
NATIVE = ("command1.c", "io.c", "creature.c", "dm1.c", "dm2.c", "dm4.c", "magic3.c",
          "hollowdeep_social.c", "hollowdeep_staff.c", "hollowdeep_game.c", "hollowdeep_help.c", "global.c", "update.c", "Makefile")
INCLUDE = '#include "native_bridge.h"\n#include "native_spy.h"'
VISIBILITY = {
    "dm1.c": (("ply_ptr", "PDMINV"),),
    "dm2.c": (("ply_ptr", "PDMINV"),),
    "dm4.c": (("ply_ptr", "PINVIS"),),
    "magic3.c": (("ply_ptr", "PINVIS"), ("crt_ptr", "PINVIS")),
}

def sha(content):
    return hashlib.sha256(content).hexdigest()

def once(text, old, new, label):
    if text.count(old) != 1:
        raise ValueError(f"{label}: expected one source anchor, found {text.count(old)}")
    return text.replace(old, new, 1)

def include(text, label, sources):
    anchor = '#include "mstruct.h"'
    # The existing player-store shim may supply the native structs in the
    # login translation unit. Confirm its header chain, not merely its name.
    if label == "command1.c" and text.count(anchor) == 0:
        shim = '#include "hd_player_store.h"'
        header = sources.get("hd_player_store.h", b"").decode("latin-1")
        if header.count(anchor) != 1 or text.count(shim) != 1:
            raise ValueError("Unreviewed native player-store declaration chain")
        anchor = shim
    return once(text, anchor, anchor + "\n" + INCLUDE, label)

def after_line(text, literal, addition, expected, label):
    pattern = rf"^(?P<indent>[ \t]*){re.escape(literal)}[ \t]*$"
    new, count = re.subn(pattern, lambda m: m.group(0) + "\n" + m["indent"] + addition,
                         text, flags=re.MULTILINE)
    if count != expected:
        raise ValueError(f"{label}: expected {expected} source anchors, found {count}")
    return new

# Exact public handler review. Private timer variants require a fresh audit.
COOLDOWN_HANDLERS = {
    "command4.c": "1c2934dc2f39aec1382973ea9fd468c2a69d41c85b57f5c2ce4d0f9a88567622",
    "command5.c": "f96d28cfa3e00acbc1042f387ae634afcb31fe3dd033a65b159c24b59d6d6752",
    "command6.c": "efd4ac67e8f5417dcd49eadeabd1015d5f7d9f48a8122d364a78f317e221159a",
    "command9.c": "749ab0a4ffbe5d8668a2680366d97d73d459c442648ea20c3a7a9bcb958291c7",
    "command12.c": "062016482a2e5abfdd5b3ab89c0f4f2db179d5fe4546518cf371ed192581ab8f",
    "magic1.c": "66796104eaf9922f2bd22a9e2df93a3dee92de72bc3a2f61cd3160dfdd504801",
    "magic3.c": "a044f83e1d82fe5ebfc41b609c78d4a982062934822d3e00f9fa4aa9c044ca65",
}

# Read-only daily quota projection requires these exact native quota writers,
# structure definitions and reset semantics. Private variants must be re-audited.
DAILY_HANDLERS = {
    "command4.c": "1c2934dc2f39aec1382973ea9fd468c2a69d41c85b57f5c2ce4d0f9a88567622",
    "magic4.c": "883467a9f32fae0ee2b917093cb68700049bacf21a3dc58143406ef23b03fb16",
    "magic5.c": "60734f3c2cfbb4226fc553dd287d4ad36818c97bac5edd300d0b02cbbca97d67",
    "command12.c": "062016482a2e5abfdd5b3ab89c0f4f2db179d5fe4546518cf371ed192581ab8f",
    "player.c": "b655d1b85b3513f2a5122a9a2bb2fc179908c898d87a45e2eaee0b16f8f748fa",
    "misc.c": "23dafb30c5b0fa46847af6356cc8b0de822f9fdd325893a94bc908e80caacf7f",
    "mstruct.h": "0b88d8b0510692c6839fd24226251f09b1f612cb7a3433a5a8eba915886bcfda",
    "mtype.h": "d6345f8a4b63c7c7b6f33bc699daadd1f75e2a28a9f75ac61044fe5e95943a22",
    "action.c": "f4fdfb000ea3c314b25ee590c5678f93eb6e9634bc3f94d64828ab863287b4b2",
    "dm4.c": "228340fbcbc8f667e05474d0f3ea8fe09b61ad1ff54fde608b91699199e0b672",
    "hollowdeep_remort.c": "c499a4d1073344eb71b99e28a210151c8b5a68aab6ff5665901ed52cab8a7f1d",
}

# Native equipment dispatch and dice bounds are also version-specific.
COMPARE_HANDLERS = {
    "command3.c": "c8c5ce78e2485f54f0d33ad533a09d6c34095c54bf6eed16cfa8dfd9d733e212",
    "misc.c": "23dafb30c5b0fa46847af6356cc8b0de822f9fdd325893a94bc908e80caacf7f",
}

def command_registrations(text):
    """Read only the actual native interpreter table, not spell registries."""
    tables = re.findall(r"(?ms)\bcmdlist[ \t]*\[[ \t]*\][ \t]*=[ \t]*\{(.*?)^[ \t]*\};", text)
    if len(tables) != 1:
        raise ValueError("Expected one native command table")
    table = tables[0]
    entry = r'\{\s*"(?:[^"\\]|\\.)*"\s*,\s*(-?\d+)\s*,\s*(\w+)\s*\}'
    # Refuse unreviewed initializer shapes instead of dropping entries with
    # a macro, cast, expression, or another unexpected dispatch form.
    if re.sub(r"[\s,]", "", re.sub(entry, "", table)):
        raise ValueError("Unexpected native command table initializer")
    return re.findall(entry, table)

def transform(sources):
    check_huntguide_catalog()
    for name, digest in COMPARE_HANDLERS.items():
        if name not in sources or sha(sources[name]) != digest:
            raise ValueError(f"Equipment compare predecessor changed: {name}; review slots and dice")
    for name, digest in COOLDOWN_HANDLERS.items():
        if name not in sources or sha(sources[name]) != digest:
            raise ValueError(f"Cooldown handler changed: {name}; review native gates")
    for name, digest in DAILY_HANDLERS.items():
        if name not in sources or sha(sources[name]) != digest:
            raise ValueError(f"Daily quota predecessor changed: {name}; review quota writers and reset")
    for name, raw in sources.items():
        if name.endswith((".c", ".inc")) and name not in DAILY_HANDLERS and re.search(rb"\b(?:dec_daily\s*\(|daily\s*\[)", raw):
            raise ValueError(f"Unexpected daily quota reference: {name}")
    if sha(sources.get("room.c", b"")) != "8aa468aae2b68696165a176ea83f997ac58e6d6049cc0cfe9f7e3462118bc625":
        raise ValueError("Native darkness rule changed; review preview statements")
    if missing := set(NATIVE) - set(sources):
        raise ValueError(f"Missing required source files: {sorted(missing)}")
    if any(name in sources for name in SUPPORT):
        raise ValueError("Finder files already present; require an unmodified predecessor")
    texts = {name: sources[name].decode("latin-1") for name in NATIVE}
    for name in NATIVE:
        if name != "Makefile":
            texts[name] = include(texts[name], name, sources)
    texts["command1.c"] = after_line(texts["command1.c"],
        "hd_game_log_event(Ply[fd].ply, HD_GAME_JOIN);",
        "hd_finder_native_login(fd); hd_spy_login(fd);", 2, "authenticated login and character creation")
    # Reject unexpected login paths rather than silently omitting lifecycle hooks.
    if len(re.findall(r"\binit_ply\s*\(\s*Ply\[fd\]\.ply\s*\)", texts["command1.c"])) != 2:
        raise ValueError("Unexpected native init_ply login path count")
    dispatch = "return((*cmdlist[cmdno].cmdfn)(Ply[fd].ply, cmnd));"
    texts["command1.c"] = once(texts["command1.c"], dispatch,
        "{ int result; hd_spy_begin(fd,cmdlist[cmdno].cmdno,cmdlist[cmdno].cmdstr,cmnd); result = (*cmdlist[cmdno].cmdfn)(Ply[fd].ply, cmnd); hd_spy_end(); hd_finder_native_observe(); return result; }",
        "post-dispatch visibility reconciliation")
    special = "return(special_cmd(Ply[fd].ply, 0-cmdlist[cmdno].cmdno, cmnd));"
    texts["command1.c"] = once(texts["command1.c"], special,
        "{ int result; hd_spy_begin(fd,cmdlist[cmdno].cmdno,cmdlist[cmdno].cmdstr,cmnd); result = special_cmd(Ply[fd].ply, 0-cmdlist[cmdno].cmdno, cmnd); hd_spy_end(); hd_finder_native_observe(); return result; }",
        "post-special-command visibility reconciliation")
    texts["update.c"] = once(texts["update.c"], "\tupdate_action(t);",
        "\tupdate_action(t);\n    hd_finder_native_observe(); hd_spy_tick();", "end-of-game-tick reconciliation")
    texts["io.c"] = once(texts["io.c"], "\tctag\t*crm, *ctemp;\n\n#ifdef WIN32",
        "\tctag\t*crm, *ctemp;\n\n\thd_finder_native_logout(fd); hd_spy_logout(fd);\n#ifdef WIN32", "disconnect before teardown")
    texts["creature.c"] = after_line(texts["creature.c"], "hd_game_log_event(crt_ptr, HD_GAME_DEATH);",
        "hd_finder_native_withdraw(crt_ptr);", 1, "player death")
    # Audit named flag mutations throughout the entire C tree. A different
    # predecessor must be reviewed instead of blindly patching new writers.
    visibility_hits = {}
    pattern = r"\bF_SET\s*\(\s*(\w+)\s*,\s*(PINVIS|PDMINV)\s*\)\s*;"
    for name, raw in sources.items():
        if name.endswith(".c"):
            hits = tuple(re.findall(pattern, raw.decode("latin-1")))
            if hits:
                visibility_hits[name] = hits
    if visibility_hits != VISIBILITY:
        raise ValueError(f"Native visibility writers changed: expected {VISIBILITY}; found {visibility_hits}")
    for name, hits in VISIBILITY.items():
        for actor, flag in hits:
            # Existing audited writers are standalone statements in a block.
            p = rf"^(?P<indent>[ \t]*)F_SET\(\s*{actor}\s*,\s*{flag}\s*\);[ \t]*$"
            texts[name], count = re.subn(p, lambda m: m.group(0) + "\n" + m["indent"] +
                                            f"hd_finder_native_withdraw({actor});", texts[name], flags=re.MULTILINE)
            if count != 1:
                raise ValueError(f"{name}: unexpected visibility write shape")
    # Replace the legacy raw socket/input spy, including the POSIX duplicate-write bug.
    # Reject any extra raw Spy users in another translation unit.
    for name, raw in sources.items():
        if name.endswith(".c") and name not in ("dm2.c", "io.c", "global.c", "main.c") and re.search(r"\bSpy\s*\[", raw.decode("latin-1")):
            raise ValueError(f"Unexpected legacy Spy writer: {name}")
    dm = texts["dm2.c"]
    marker = "int dm_spy(ply_ptr, cmnd)"
    if dm.count(marker) != 1 or not dm.rstrip().endswith("}") or sha(sources["dm2.c"].split(marker.encode(), 1)[1]) != "73c0c1d99a4d3027be959752959060d3979d3ff5604512a0edc259d950ef1d39":
        raise ValueError("Unexpected legacy spy handler")
    prefix, old = dm.split(marker, 1)
    if old.count("Spy[") != 4 or old.count("F_SET(ply_ptr, PSPYON)") != 1:
        raise ValueError("Unexpected legacy spy handler body")
    texts["dm2.c"] = prefix + marker + "\ncreature *ply_ptr;\ncmd *cmnd;\n{\n    return hd_spy_command(ply_ptr, cmnd);\n}\n"
    io = texts["io.c"]
    pattern = r"\n\t/\*\s*Brooke: you could handle spy here.*?\n\t\t\}\n"
    io, count = re.subn(pattern, "\n", io, flags=re.S)
    if count != 2: raise ValueError("Unexpected legacy socket spy hooks")
    raw_input = '\t\t\tif(Spy[i] > -1) {\n\t\t\t\tscwrite(Spy[i], buf, strlen(buf));\n\t\t\t\tscwrite(Spy[i], "\\n\\r", 2);\n\t\t\t}\n'
    # A housing-enabled predecessor may already exclude home rooms from
    # raw forwarding. The new observer has its own unconditional housing
    # exclusion, so remove only this exact reviewed legacy branch too.
    if io.count(raw_input) == 1:
        io = once(io, raw_input, "", "legacy raw input forwarding")
    else:
        protected = (r"(?m)^[ \t]*if\(Spy\[i\] > -1[ \t]*\n"
                     r"[ \t]*#ifdef HD_HOME_NATIVE[ \t]*\n"
                     r"[ \t]*&& \(!Ply\[i\]\.ply \|\| !hd_home_is_room\(Ply\[i\]\.ply->rom_num\)\)[ \t]*\n"
                     r"[ \t]*#endif[ \t]*\n"
                     r"[ \t]*\) \{[ \t]*\n"
                     r"[ \t]*scwrite\(Spy\[i\], buf, strlen\(buf\)\);[ \t]*\n"
                     r'[ \t]*scwrite\(Spy\[i\], "\\n\\r", 2\);[ \t]*\n'
                     r"[ \t]*\}[ \t]*\n")
        io, count = re.subn(protected, "", io)
        if count != 1:
            raise ValueError("Unexpected housing-protected legacy input forwarding")
    io = once(io, "\tPly[fd].io->otail = otail;\n}", "\tPly[fd].io->otail = otail;\n    hd_spy_output(fd, msg);\n}", "formatted gameplay output")
    # No residual delivery path. Existing legacy disconnected flags are cleared by
    # original teardown only; no new flags or persisted state are introduced.
    if len(re.findall(r"\bSpy\s*\[", io)) != 3:
        raise ValueError("Unexpected remaining legacy Spy references")
    texts["io.c"] = io
    cmd = texts["command1.c"]
    cmd = once(cmd, 'if(match == 0) {', 'if(match == 0) {\n        hd_spy_unresolved(fd);', 'unknown command metadata')
    cmd = once(cmd, 'else if(match > 1) {', 'else if(match > 1) {\n        hd_spy_unresolved(fd);', 'ambiguous command metadata')
    texts["command1.c"] = cmd
    texts["update.c"] = once(texts["update.c"], "        update_active(t);", "        { hd_spy_combat_begin(); update_active(t); hd_spy_end(); }", "asynchronous combat output scope")
    # Never classify a changed command number as safe by accident. Aliases
    # may share a number, but every such registration must use the reviewed handler.
    safe_handlers = {1: 'move',
        2: 'look',
        5: 'get',
        6: 'inventory',
        7: 'drop',
        9: 'wear',
        10: 'remove_obj',
        11: 'equipment',
        12: 'hold',
        13: 'ready',
        15: 'health',
        18: 'follow',
        19: 'lose',
        21: 'track',
        22: 'peek',
        23: 'attack',
        24: 'search',
        26: 'hide',
        30: 'go',
        31: 'openexit',
        32: 'closeexit',
        33: 'unlock',
        34: 'lock',
        35: 'picklock',
        36: 'steal',
        37: 'flee',
        38: 'cast',
        39: 'study',
        40: 'readscroll',
        41: 'list',
        42: 'buy',
        43: 'sell',
        44: 'value',
        45: 'backstab',
        46: 'train',
        47: 'give',
        48: 'repair',
        49: 'prt_time',
        50: 'circle',
        51: 'bash',
        52: 'savegame',
        58: 'drink',
        60: 'zap',
        62: 'turn',
        63: 'bribe',
        64: 'haste',
        65: 'pray',
        66: 'prepare',
        67: 'use',
        70: 'sneak',
        81: 'bard_song2',
        82: 'meditate',
        83: 'touch_of_death',
        90: 'hstance',
        91: 'spells',
        97: 'skills',
        242: 'hd_report'}
    declared_safe = {int(n) for n in re.findall(r"case (\d+):", (HERE / "native_spy.c").read_text().split("static int gameplay",1)[1].split("default:",1)[0])}
    if declared_safe != set(safe_handlers): raise ValueError("Spy gameplay handler review mismatch")
    registrations = command_registrations(texts["global.c"])
    if any(abs(int(number)) == 265 for number, _ in registrations) or re.search(r'\{\s*"firststeps"\s*,', texts["global.c"]):
        raise ValueError("First Steps command name or number already in use")
    if re.search(r'\{\s*"daily"\s*,', texts["global.c"]):
        raise ValueError("Daily command name already in use")
    if any(abs(int(number)) == 266 for number, _ in registrations) or re.search(r'\{\s*"prof[^"]*"\s*,', texts["global.c"]):
        raise ValueError("Proficiency command name or number already in use")
    if re.search(r'\{\s*"skillmaster"\s*,', texts["global.c"]):
        raise ValueError("Skillmaster command name already in use")
    seen = {(int(number), fn) for number, fn in registrations if int(number) in safe_handlers}
    if seen != set(safe_handlers.items()): raise ValueError("Spy gameplay command mappings changed")
    texts["global.c"] = once(texts["global.c"], '{ "*spy", 122, dm_spy },', '{ "*spy", 122, dm_spy },\n    { "spy", 122, dm_spy },', "spy alias")
    texts["global.c"] = once(texts["global.c"], '#include "hollowdeep_game.h"',
        '#include "hollowdeep_game.h"\nextern int hd_showid(creature *, cmd *);\nextern int hd_compare(creature *, cmd *);', "ShowID declaration")
    texts["global.c"] = once(texts["global.c"], '{ "id", 245, hd_identify },',
        '{ "id", 245, hd_identify },\n    { "showid", 245, hd_showid },\n    { "compare", 245, hd_compare },', "ShowID and comparison registration")
    # Reuse this predecessor's exact identify lookup, slot and marks helpers.
    texts["hollowdeep_game.c"] = once(texts["hollowdeep_game.c"], 'static int valid_name(const char *name)',
        '#include "native_showid.inc"\n#include "native_compare.inc"\n\nstatic int valid_name(const char *name)', "ShowID identify adapter")
    helptext = texts["hollowdeep_help.c"]
    helptext = once(helptext, 'if (number == 94)', 'if (number == 122) return hd_staff_rank(hd_staff_role(player)) >= hd_staff_rank(HD_ROLE_ADMIN);\n    if (number == 94)', 'role-scoped legacy alias')
    helptext = once(helptext, 'snprintf(file, sizeof(file), "help.%d", number);', 'if (number == 122) { print(player->fd, "spy <name> | spy status | spy off: Admin/Owner only; notified, audited, 10-minute gameplay observation. Private rooms and content excluded.\\n"); return 0; }\n        snprintf(file, sizeof(file), "help.%d", number);', 'regular spy help')
    helptext = once(helptext, 'snprintf(file,sizeof file,"help.%d",cmdlist[i].cmdno);', 'if (cmdlist[i].cmdno == 122) { print(player->fd,"*spy <name> | *spy status | *spy off: Admin/Owner only; notified, audited, 10-minute gameplay observation. Private rooms and content excluded.\\n"); return 0; }\n                snprintf(file,sizeof file,"help.%d",cmdlist[i].cmdno);', 'DM spy help')
    helptext = once(helptext, 'if (hd_staff_can_read_game_log(player)) print', 'if (rank >= 2) print(player->fd,"spy <name> | spy status | spy off (*spy alias; gameplay only)\\n");\n    if (hd_staff_can_read_game_log(player)) print', 'DM command list')
    helptext, count = re.subn(r"(?m)^(        )if \(cmdlist\[i\]\.cmdno == HD_LOG_COMMAND", r"\1if (cmdlist[i].cmdno == 122 && !hd_native_command_allowed(player,122)) continue;\n\1if (cmdlist[i].cmdno == HD_LOG_COMMAND", helptext)
    if count != 2: raise ValueError("Unexpected spy help catalog anchors")
    helptext = once(helptext, 'snprintf(file, sizeof(file), "help.%d", number);',
        'if (number == 241) print(player->fd, "Ready checks: hparty readycheck | ready | notready | readystatus | readycancel. Same-room party of 2-8; expires in 60 seconds.\\n");\n        snprintf(file, sizeof(file), "help.%d", number);',
        "party ready help")
    helptext = once(helptext, 'snprintf(file, sizeof(file), "help.%d", number);',
        'if (number == 245) print(player->fd, "Share an item: showid <say|broadcast|gtalk> <keyword> [number]. Normal channel restrictions apply.\\n");\n        snprintf(file, sizeof(file), "help.%d", number);',
        "ShowID help")
    helptext = once(helptext, 'snprintf(file, sizeof(file), "help.%d", number);',
        'if (number == 245) print(player->fd, "compare <item keyword> [number]: compare raw stats with your equipped slot(s); no changes.\\n");\n        snprintf(file, sizeof(file), "help.%d", number);',
        "equipment comparison help")
    helptext = once(helptext, 'snprintf(file, sizeof(file), "help.%d", number);',
        'if (number == 241) print(player->fd, "Event Board: hparty events | schedule <activity> <region> <5-60 minutes> | rsvp <host> | unrsvp | eventstatus | eventcancel.\\n");\n        snprintf(file, sizeof(file), "help.%d", number);',
        "Adventurer's Event Board help")
    helptext = once(helptext, 'int skills(creature *player, cmd *command)',
        '#include "native_cooldowns.inc"\n\nint skills(creature *player, cmd *command)', "cooldown renderer")
    helptext = once(helptext, 'if (count != 1 && !all) { print(player->fd, "skills | skills all\\n"); return 0; }',
        'if (count > 0 && !strncmp("cooldowns", token[0], strlen(token[0]))) { if (count != 1) { print(player->fd, "Usage: cooldowns (your own timers only)\\n"); return 0; } return hd_cooldown_view_at(player, time(NULL)); }\n    if (count == 2 && !strcmp(token[0], "skills") && !strcmp(token[1], "cooldowns")) return hd_cooldown_view_at(player, time(NULL));\n'
        '    if (count != 1 && !all) { print(player->fd, "skills | skills all | skills cooldowns | cooldowns\\n"); return 0; }', "cooldown entry")
    helptext = once(helptext, 'Known magic: spells. Full skill catalog: skills all.', 'Native cooldowns: cooldowns. Known magic: spells. Full skill catalog: skills all.', "skill discovery")
    helptext = once(helptext, 'help policy | dmcommands | skills\\n', 'help policy | dmcommands | skills | cooldowns\\n', "help discovery")
    helptext = once(helptext, 'snprintf(file, sizeof(file), "help.%d", number);',
        'if (number == 97) print(player->fd, "cooldowns | skills cooldowns: view your native timer gates. No resets or readiness guarantees.\\n");\n        snprintf(file, sizeof(file), "help.%d", number);', "cooldown help")
    helptext = once(helptext, 'int skills(creature *player, cmd *command)',
        '#include "native_daily.inc"\n\nint skills(creature *player, cmd *command)', "daily renderer")
    helptext = once(helptext, 'if (count != 1 && !all) { print(player->fd, "skills | skills all | skills cooldowns | cooldowns\\n"); return 0; }',
        'if (count > 0 && !strncmp("daily", token[0], strlen(token[0]))) { if (count != 1) { print(player->fd, "Usage: daily (your own quotas only)\\n"); return 0; } return hd_daily_view_at(player, time(NULL)); }\n'
        '    if (count == 2 && !strcmp(token[0], "skills") && !strcmp(token[1], "daily")) return hd_daily_view_at(player, time(NULL));\n'
        '    if (count != 1 && !all) { print(player->fd, "skills | skills all | skills cooldowns | cooldowns | skills daily | daily\\n"); return 0; }', "daily entry")
    helptext = once(helptext, 'Native cooldowns: cooldowns. Known magic:', 'Native cooldowns: cooldowns. Daily quotas: daily. Known magic:', "daily discovery")
    helptext = once(helptext, 'snprintf(file, sizeof(file), "help.%d", number);',
        'if (number == 97) print(player->fd, "daily | skills daily: view your native daily quotas. No resets or readiness guarantees.\\n");\n        snprintf(file, sizeof(file), "help.%d", number);', "daily help")
    helptext = once(helptext, 'int skills(creature *player, cmd *command)',
        '#include "native_skillmaster.inc"\n\nint skills(creature *player, cmd *command)', "Skillmaster preview")
    helptext = once(helptext, 'if (count != 1 && !all) { print(player->fd, "skills | skills all | skills cooldowns | cooldowns | skills daily | daily\\n"); return 0; }',
        'if (hd_skillmaster_dispatch(player, count, token)) return 0;\n'
        '    if (count != 1 && !all) { print(player->fd, "skills | skills all | skills cooldowns | cooldowns | skills daily | daily | skills trainer\\n"); return 0; }', "Skillmaster dispatch")
    helptext = once(helptext, 'Daily quotas: daily. Known magic:', 'Daily quotas: daily. Skillmaster preview: skills trainer. Known magic:', "Skillmaster discovery")
    helptext = once(helptext, 'snprintf(file, sizeof(file), "help.%d", number);',
        'if (number == 97) print(player->fd, "skills trainer | skillmaster: preview proposed permanent lessons; no purchases.\\n");\n        snprintf(file, sizeof(file), "help.%d", number);', "Skillmaster help")
    helptext = once(helptext, 'int skills(creature *player, cmd *command)',
        '#include "native_huntguide.inc"\n\nint skills(creature *player, cmd *command)', "hunting guide adapter")
    helptext = once(helptext, 'help policy | dmcommands | skills | cooldowns\\n', 'help policy | dmcommands | skills | cooldowns | huntguide\\n', "huntguide discovery")
    helptext = once(helptext, 'snprintf(file, sizeof(file), "help.%d", number);',
        'if (number == 84) print(player->fd, "huntguide [all|here|streets|trail|dunes|piers|marsh|ruins]: Oceancrest route guide.\\n");\n        snprintf(file, sizeof(file), "help.%d", number);', "huntguide help")
    helptext = once(helptext, 'int skills(creature *player, cmd *command)',
        '#include "native_firststeps.inc"\n\nint skills(creature *player, cmd *command)', "firststeps adapter")
    helptext = once(helptext, 'help policy | dmcommands | skills | cooldowns | huntguide\\n',
        'help policy | dmcommands | skills | cooldowns | huntguide | firststeps\\n', "firststeps discovery")
    helptext = once(helptext, 'snprintf(file, sizeof(file), "help.%d", number);',
        'if (number == 265) { print(player->fd, "firststeps [gear|combat|magic|progress|party]: personal beginner guidance. No automatic actions or rewards.\\n"); return 0; }\n        snprintf(file, sizeof(file), "help.%d", number);', "firststeps help")
    helptext = once(helptext, 'snprintf(file, sizeof(file), "help.%d", number);',
        'if (number == 241) print(player->fd, "Party hunt planner: hparty huntplan (same-room party level bands).\\n");\n        snprintf(file, sizeof(file), "help.%d", number);', "party hunt plan help")
    helptext = once(helptext, 'int skills(creature *player, cmd *command)',
        '#include "native_proficiencies.inc"\n\nint skills(creature *player, cmd *command)', "proficiency view")
    helptext = once(helptext, 'snprintf(file, sizeof(file), "help.%d", number);',
        'if (number == 266) { print(player->fd, "proficiencies | prof: your own weapon and magic points, percentages and active accuracy bonus. No changes.\\n"); return 0; }\n        snprintf(file, sizeof(file), "help.%d", number);', "proficiency help")
    helptext = once(helptext, 'Skillmaster preview: skills trainer. Known magic:',
        'Skillmaster preview: skills trainer. Combat training: proficiencies. Known magic:', "proficiency discovery")
    texts["hollowdeep_help.c"] = helptext
    texts["global.c"] = once(texts["global.c"], 'extern int hd_compare(creature *, cmd *);',
        'extern int hd_compare(creature *, cmd *);\nextern int hd_huntguide(creature *, cmd *);', "huntguide declaration")
    texts["global.c"] = once(texts["global.c"], '{ "hcommands", 84, hcommands },',
        '{ "hcommands", 84, hcommands },\n    { "huntguide", 84, hd_huntguide },', "huntguide registration")
    texts["global.c"] = once(texts["global.c"], 'extern int hd_huntguide(creature *, cmd *);',
        'extern int hd_huntguide(creature *, cmd *);\nextern int hd_firststeps(creature *, cmd *);', "firststeps declaration")
    texts["global.c"] = once(texts["global.c"], '{ "huntguide", 84, hd_huntguide },',
        '{ "huntguide", 84, hd_huntguide },\n    { "firststeps", 265, hd_firststeps },', "firststeps registration")
    texts["global.c"] = once(texts["global.c"], '{ "skills", 97, skills },',
        '{ "skills", 97, skills },\n    { "cooldowns", 97, skills },\n    { "daily", 97, skills },\n    { "skillmaster", 97, skills },', "cooldown, daily and Skillmaster registration")
    texts["global.c"] = once(texts["global.c"], 'extern int hd_firststeps(creature *, cmd *);',
        'extern int hd_firststeps(creature *, cmd *);\nextern int hd_proficiencies(creature *, cmd *);', "proficiencies declaration")
    texts["global.c"] = once(texts["global.c"], '{ "firststeps", 265, hd_firststeps },',
        '{ "firststeps", 265, hd_firststeps },\n    { "proficiencies", 266, hd_proficiencies },\n    { "prof", 266, hd_proficiencies },', "proficiency registration")
    social = "int hparty(creature *player, cmd *command)\n{\n    return party_view(player, command, 1);\n}"
    texts["hollowdeep_social.c"] = once(texts["hollowdeep_social.c"], social,
        social.replace("    return party_view", "    if (hd_finder_native_command(player, command)) return 0;\n    return party_view"),
        "extended hparty dispatch")
    staff = texts["hollowdeep_staff.c"]
    # Keep legacy create-if-missing behavior for existing staff commands, but
    # provide a strictly non-creating read path for Finder queries.
    staff = once(staff, "static int data_directory(void)", "static int data_directory_mode(int allow_create)", "staff directory mode")
    staff = once(staff, "if (errno != ENOENT || mkdir(HOLLOWDEEP_DATA_DIR, 0700) < 0)",
        "if (!allow_create || errno != ENOENT || mkdir(HOLLOWDEEP_DATA_DIR, 0700) < 0)", "staff directory creation guard")
    staff = once(staff, "static int valid_audit(struct audit_entry *entry)",
        "static int data_directory(void) { return data_directory_mode(1); }\n\nstatic int valid_audit(struct audit_entry *entry)",
        "preserve existing directory semantics")
    staff = once(staff, "static int load_staff(struct staff_state *state)", "static int load_staff_mode(struct staff_state *state, int allow_create)", "staff reader mode")
    staff = once(staff, "if (!data_directory()) return 0;\n    fd = open(HD_STAFF_FILE,",
        "if (!data_directory_mode(allow_create)) return 0;\n    fd = open(HD_STAFF_FILE,", "strict read-only staff access")
    staff = once(staff, "static int save_staff(const struct staff_state *state)",
        "static int load_staff(struct staff_state *state) { return load_staff_mode(state, 1); }\n\nstatic int save_staff(const struct staff_state *state)",
        "preserve existing staff reader semantics")
    staff = once(staff, "int hd_staff_blocks_command(creature *player, int command_number)",
        (HERE / "native_staff.inc").read_text() + "\nint hd_staff_blocks_command(creature *player, int command_number)",
        "silent validated staff eligibility")
    staff = once(staff,
        'if (!audit_action(&state, player, "mute", target, number, now)) { storage_error(player); return 0; }',
        'if (!audit_action(&state, player, "mute", target, number, now)) { storage_error(player); return 0; }\n        hd_finder_native_withdraw_name(target);',
        "committed mute")
    role = '!strcmp(action, "grant") ? ROLE_NAMES[desired] : "-", now)) { storage_error(player); return 0; }'
    staff = once(staff, role, role + "\n        hd_finder_native_withdraw_name(target);", "committed role change")
    texts["hollowdeep_staff.c"] = staff
    makefile = texts["Makefile"]
    if not re.search(r"^OBJECTS\s*=.*\bhollowdeep_social\.o\b", makefile, flags=re.MULTILINE):
        raise ValueError("Unexpected native Makefile object registration")
    makefile, count = re.subn(r"^(OBJECTS\s*=.*)$", r"\1 finder.o adapter.o native_bridge.o native_spy.o", makefile, flags=re.MULTILINE)
    if count != 1:
        raise ValueError("Unexpected Makefile object line count")
    makefile += "\n# Party Finder staging dependencies\nfinder.o adapter.o native_bridge.o native_spy.o: finder.h adapter.h native_bridge.h native_ready.inc native_event.inc native_huntplan.inc native_huntguide_catalog.h native_huntguide_data.inc native_spy.h\nhollowdeep_game.o: native_showid.inc native_compare.inc\nhollowdeep_help.o: native_cooldowns.inc native_daily.inc native_skillmaster.inc skillmaster.h native_proficiencies.inc native_huntguide.inc native_huntguide_catalog.h native_huntguide_data.inc native_firststeps.inc\n"
    for file in NATIVE:
        if file.endswith(".c"):
            makefile += f"{file[:-2]}.o: native_bridge.h native_spy.h\n"
    texts["Makefile"] = makefile
    result = dict(sources)
    result.update({name: content.encode("latin-1") for name, content in texts.items()})
    result.update({name: ((HERE.parent / "skillmaster" / name) if name == "skillmaster.h" else (HERE / name)).read_bytes() for name in SUPPORT})
    return result

def stage(source, output):
    source, output = source.resolve(strict=True), output.absolute()
    if not source.is_dir() or source == output or source in output.resolve().parents or output.exists() or output.is_symlink():
        raise ValueError("Require a new output directory outside input source")
    if not output.parent.is_dir():
        raise ValueError("Output parent must exist")
    raw = {}
    for p in source.iterdir():
        if p.name != "Makefile" and p.suffix not in (".c", ".h", ".inc"):
            continue
        if p.is_symlink() or not p.is_file():
            raise ValueError(f"Not a regular source file: {p.name}")
        raw[p.name] = p.read_bytes()
    if not {"mstruct.h", "mtype.h", "mextern.h"} <= set(raw):
        raise ValueError("Require a native source directory")
    result = transform(raw)
    changes = {name: {"before": sha(raw[name]) if name in raw else None, "after": sha(value)}
               for name, value in sorted(result.items()) if raw.get(name) != value}
    pending = Path(tempfile.mkdtemp(prefix=".party-finder-", dir=output.parent))
    try:
        for name, content in result.items():
            (pending / name).write_bytes(content)
        (pending / "party-finder-stage.json").write_text(json.dumps({"scope": "source-only", "changes": changes}, indent=2) + "\n")
        if output.exists() or output.is_symlink():
            raise ValueError("Output unexpectedly exists")
        os.rename(pending, output)
    finally:
        if pending.exists():
            shutil.rmtree(pending)
    return changes

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    a = p.parse_args()
    try:
        changes = stage(a.source, a.output)
    except (OSError, ValueError) as e:
        p.exit(1, f"Staging refused: {e}\n")
    print(f"Party Finder staged {len(changes)} source changes; no game data or services touched.")

if __name__ == "__main__":
    main()
