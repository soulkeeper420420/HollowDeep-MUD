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

HERE = Path(__file__).resolve().parent
SUPPORT = ("finder.c", "finder.h", "adapter.c", "adapter.h", "native_bridge.c", "native_bridge.h")
NATIVE = ("command1.c", "io.c", "creature.c", "dm1.c", "dm2.c", "dm4.c", "magic3.c",
          "hollowdeep_social.c", "hollowdeep_staff.c", "update.c", "Makefile")
INCLUDE = '#include "native_bridge.h"'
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

def include(text, label):
    return once(text, '#include "mstruct.h"', '#include "mstruct.h"\n' + INCLUDE, label)

def after_line(text, literal, addition, expected, label):
    pattern = rf"^(?P<indent>[ \t]*){re.escape(literal)}[ \t]*$"
    new, count = re.subn(pattern, lambda m: m.group(0) + "\n" + m["indent"] + addition,
                         text, flags=re.MULTILINE)
    if count != expected:
        raise ValueError(f"{label}: expected {expected} source anchors, found {count}")
    return new

def transform(sources):
    if missing := set(NATIVE) - set(sources):
        raise ValueError(f"Missing required source files: {sorted(missing)}")
    if any(name in sources for name in SUPPORT):
        raise ValueError("Finder files already present; require an unmodified predecessor")
    texts = {name: sources[name].decode("latin-1") for name in NATIVE}
    for name in NATIVE:
        if name != "Makefile":
            texts[name] = include(texts[name], name)
    texts["command1.c"] = after_line(texts["command1.c"],
        "hd_game_log_event(Ply[fd].ply, HD_GAME_JOIN);",
        "hd_finder_native_login(fd);", 2, "authenticated login and character creation")
    # Reject unexpected login paths rather than silently omitting lifecycle hooks.
    if len(re.findall(r"\binit_ply\s*\(\s*Ply\[fd\]\.ply\s*\)", texts["command1.c"])) != 2:
        raise ValueError("Unexpected native init_ply login path count")
    dispatch = "return((*cmdlist[cmdno].cmdfn)(Ply[fd].ply, cmnd));"
    texts["command1.c"] = once(texts["command1.c"], dispatch,
        "{ int result = (*cmdlist[cmdno].cmdfn)(Ply[fd].ply, cmnd); hd_finder_native_observe(); return result; }",
        "post-dispatch visibility reconciliation")
    special = "return(special_cmd(Ply[fd].ply, 0-cmdlist[cmdno].cmdno, cmnd));"
    texts["command1.c"] = once(texts["command1.c"], special,
        "{ int result = special_cmd(Ply[fd].ply, 0-cmdlist[cmdno].cmdno, cmnd); hd_finder_native_observe(); return result; }",
        "post-special-command visibility reconciliation")
    texts["update.c"] = once(texts["update.c"], "\tupdate_action(t);",
        "\tupdate_action(t);\n    hd_finder_native_observe();", "end-of-game-tick reconciliation")
    texts["io.c"] = once(texts["io.c"], "\tctag\t*crm, *ctemp;\n\n#ifdef WIN32",
        "\tctag\t*crm, *ctemp;\n\n\thd_finder_native_logout(fd);\n#ifdef WIN32", "disconnect before teardown")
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
    makefile, count = re.subn(r"^(OBJECTS\s*=.*)$", r"\1 finder.o adapter.o native_bridge.o", makefile, flags=re.MULTILINE)
    if count != 1:
        raise ValueError("Unexpected Makefile object line count")
    makefile += "\n# Party Finder staging dependencies\nfinder.o adapter.o native_bridge.o: finder.h adapter.h native_bridge.h\n"
    for file in NATIVE:
        if file.endswith(".c"):
            makefile += f"{file[:-2]}.o: native_bridge.h\n"
    texts["Makefile"] = makefile
    result = dict(sources)
    result.update({name: content.encode("latin-1") for name, content in texts.items()})
    result.update({name: (HERE / name).read_bytes() for name in SUPPORT})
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
