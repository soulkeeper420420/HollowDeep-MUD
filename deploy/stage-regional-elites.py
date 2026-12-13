#!/usr/bin/env python3
"""Stage named regional elites over the exact reviewed Hunter Services realm."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("elite_predecessor", ROOT / "deploy/stage-hunter-services.py")
previous = importlib.util.module_from_spec(spec)
spec.loader.exec_module(previous)
party, sources, BINARY = previous.party, previous.sources, previous.BINARY
sys.path.insert(0, str(ROOT / "engine"))
try:
    import elite_native
    import elite_world
finally:
    sys.path.pop(0)

# Completed Hunter Services candidate: exact ELF32 build and all 24 inherited
# native replay gates passed. Any other live source or manifest fails closed.
BASELINE = "a35aaa45d5b70612249b07a9ed813927719720342e778d90b57be6ab08482d3c"
NEW = ("hollowdeep_elite.c", "hollowdeep_elite.h")
PATCHED = ("Makefile", "global.c", "hollowdeep.c", "hollowdeep_home.c", "room.c",
           "files1.c", "combat.c", "command5.c", "creature.c")
GUIDE = "help/help.251"
HELP = frozenset(previous.HELP | {GUIDE})
WORLD_TARGETS = frozenset({elite_world.TEMPLATE_PATH, *elite_world.ROOM_PATHS})
TARGETS = {BINARY, GUIDE, *WORLD_TARGETS,
           *(f"src_3.00/{name}" for name in (*NEW, *PATCHED))}
NEW_SYMBOLS = {
    "hd_elites", "hd_elite_spawn", "hd_elite_restore_room", "hd_elite_forget",
    "hd_elite_depart", "hd_elite_before_attack", "hd_elite_outgoing",
    "hd_elite_physical", "hd_elite_prepare_death", "hd_elite_drop_ready", "hd_elite_drop", "hd_elite_item_kind",
}
DISCOVERY_CHECK = "named elite discovery and native help"
SPAWN_CHECK = "natural regional elite spawns and distinct combat phases"
DEFENSE_CHECK = "elite ward layering and physical magic bypass"
CANCELLATION_CHECK = "elite lunge cancellation on flee retarget and restore"
LOOT_CHECK = "elite natural death loot and one decision"
PERSISTENCE_CHECK = "regional elite gear persists through native save reload"
REGRESSION_CHECK = "ordinary monsters and prior progression preserved"
WORLD_CHECK = "regional elite world collision and locked activation recheck"
CHECKS = previous.CHECKS | {DISCOVERY_CHECK, SPAWN_CHECK, DEFENSE_CHECK, CANCELLATION_CHECK,
                            LOOT_CHECK, PERSISTENCE_CHECK, REGRESSION_CHECK, WORLD_CHECK}


def require_baseline():
    if not isinstance(BASELINE, str) or not re.fullmatch(r"[0-9a-f]{64}", BASELINE):
        raise RuntimeError("Regional elites are unpinned: review the completed Hunter Services manifest first")


def load_predecessor(path):
    require_baseline()
    raw = party.support.regular(path)
    if party.support.digest(raw) != BASELINE:
        raise RuntimeError("Supply the exact reviewed Hunter Services manifest")
    return json.loads(raw)


def world_plan(world):
    try:
        updates, baselines = elite_world.plan_world_update(world)
    except ValueError as error:
        raise RuntimeError("Regional elite world check failed: " + str(error)) from error
    metadata = {path: {"before_sha256": baselines[path],
                       "after_sha256": party.support.digest(data), "bytes": len(data)}
                for path, data in sorted(updates.items())}
    if set(metadata) != WORLD_TARGETS:
        raise RuntimeError("Unexpected regional elite world target set")
    return updates, metadata


def verify_world(world, predecessor, reviewed_plan=None):
    require_baseline()
    if (predecessor.get("hunter_services") is not True or predecessor.get("quest_journal") is not True or
            predecessor.get("hunters") is not True or predecessor.get("bounties") is not True):
        raise RuntimeError("The reviewed Hunter Services predecessor is required")
    snapshot = sources.snapshot_source(world)
    if (sources.source_hashes(snapshot) != predecessor["candidate_source_inputs"] or
            any(party.hash_at(world, name) != value for name, value in predecessor["candidate"].items()) or
            any(party.hash_at(world, name) != value for name, value in predecessor["replay_world"].items())):
        raise RuntimeError("Live files differ from the reviewed Hunter Services release")
    # The earlier catalogue remains relevant even though these encounters add
    # no bounty IDs. Keep its existing target identities and natural spawns.
    previous.previous.previous.verify_catalog(world)
    updates, plan = world_plan(world)
    if reviewed_plan is not None and plan != reviewed_plan:
        raise RuntimeError("Regional elite world inputs changed after review")
    return snapshot, updates, plan


def _include(text, filename):
    return elite_native.replace_once(text, '#include "mstruct.h"',
                                     '#include "mstruct.h"\n#include "hollowdeep_elite.h"',
                                     filename + " elite include")


def patch_combat(text):
    """Reviewed private melee branch; all existing ward behavior is retained."""
    text = _include(text, "combat.c")
    def combat(body):
        body = elite_native.replace_once(body, "   int      n = 0,rtn = 0,p = 0,fd,t = 0;",
                                         "   int      n = 0,rtn = 0,p = 0,fd,t = 0;\n"
                                         "   long hd_elite_now;", "elite combat timestamp")
        body = elite_native.replace_once(body, "   crt_ptr->NUMHITS++;",
                                         "   hd_elite_now = time(0);\n"
                                         "   if (!p && hd_elite_before_attack(crt_ptr, att_ptr, hd_elite_now)) return 0;\n"
                                         "   crt_ptr->NUMHITS++;", "elite telegraph before hit roll")
        return elite_native.replace_once(body,
            "        n = hd_ward_melee(crt_ptr, att_ptr, mdice(crt_ptr));",
            "        n = hd_elite_outgoing(crt_ptr, att_ptr, mdice(crt_ptr), hd_elite_now);\n"
            "        n = hd_ward_melee(crt_ptr, att_ptr, n);", "elite damage before existing wards")
    return elite_native.function(text, "update_combat", combat)


def patch_death(text):
    text = _include(text, "creature.c")
    def death(body):
        body = elite_native.replace_once(body, "        hd_party_begin(crt_ptr, &party);",
            "        hd_elite_prepare_death(crt_ptr);\n"
            "        hd_party_begin(crt_ptr, &party);", "elite native death state")
        anchor = "#else\nply_ptr->experience += expdiv;\n#endif"
        return elite_native.replace_once(body, anchor,
            anchor + "\n                if (expdiv > 0) {\n" +
            elite_native.loot_block(indentation="                    ") + "\n                }",
            "elite actual XP contributor")
    return elite_native.function(text, "die", death)


def transform(snapshot):
    """Preserve complete private files and fail before publishing partial edits."""
    try:
        if any(name in snapshot for name in NEW) or any(
                b"hd_elite_" in snapshot[name] for name in PATCHED):
            raise RuntimeError("Named elite hooks are already present")
        if re.search(rb'\{\s*"(?:elite|elites)"|,\s*251\s*,', snapshot["global.c"], re.I):
            raise RuntimeError("Elite command name or help number 251 is occupied")
        candidate = dict(snapshot)
        for name in NEW:
            candidate[name] = party.support.regular(ROOT / "engine/extensions" / name)
        text = candidate["global.c"].decode("latin-1")
        text = elite_native.replace_once(text, '#include "hollowdeep_bounty.h"',
            '#include "hollowdeep_bounty.h"\n#include "hollowdeep_elite.h"', "elite command include")
        anchor = '{ "hjournal", 250, hd_journal },'
        text = elite_native.replace_once(text, anchor,
            anchor + '\n    { "elites", 251, hd_elites },\n    { "elite", 251, hd_elites },',
            "elite command registration")
        candidate["global.c"] = text.encode("latin-1")
        candidate["Makefile"] = elite_native.replace_once(candidate["Makefile"].decode("latin-1"),
            "frp.new: $(OBJECTS)", "OBJECTS += hollowdeep_elite.o\n\nfrp.new: $(OBJECTS)",
            "elite object build").encode("latin-1")
        candidate["Makefile"] += (
            b"\nhollowdeep_elite.o global.o room.o files1.o combat.o command5.o creature.o: hollowdeep_elite.h\n")
        candidate["hollowdeep_home.c"] = elite_native.replace_once(
            candidate["hollowdeep_home.c"].decode("latin-1"),
            "case 242: case 244: case 247: case 249: case 250:",
            "case 242: case 244: case 247: case 249: case 250: case 251:",
            "read-only elite guide in homes").encode("latin-1")
        anchor = '    print(player->fd, "Chronicles: hquest, hquest accept <id>, hquest survey, hquest claim <id>, hprofile\\n");'
        candidate["hollowdeep.c"] = elite_native.replace_once(
            candidate["hollowdeep.c"].decode("latin-1"), anchor,
            anchor + '\n    print(player->fd, "Regional elite field notes: elites | help elites\\n");',
            "elite command discovery").encode("latin-1")

        text = _include(candidate["room.c"].decode("latin-1"), "room.c")
        anchor = "hd_bounty_monster_origin(crt_ptr, rom_ptr->perm_mon[i].misc);"
        text = elite_native.replace_once(text, anchor,
            anchor + "\n            hd_elite_spawn(crt_ptr, rom_ptr->perm_mon[i].misc);",
            "natural fixed-room elite origin")
        text = elite_native.function(text, "del_ply_rom", lambda body: elite_native.replace_once(
            body, "\tply_ptr->parent_rom = 0;",
            "    hd_elite_depart(ply_ptr);\n\tply_ptr->parent_rom = 0;", "elite departure cancellation"))
        candidate["room.c"] = text.encode("latin-1")
        text = _include(candidate["files1.c"].decode("latin-1"), "files1.c")
        text = elite_native.replace_once(text, "hd_bounty_restore_room(rom_ptr);",
            "hd_bounty_restore_room(rom_ptr);\n    hd_elite_restore_room(rom_ptr);",
            "successful elite restoration")
        text = elite_native.replace_once(text, "\thd_bounty_monster_forget(crt_ptr);\n\tfree(crt_ptr);",
            "\thd_bounty_monster_forget(crt_ptr);\n    hd_elite_forget(crt_ptr);\n\tfree(crt_ptr);",
            "elite creature lifetime")
        candidate["files1.c"] = text.encode("latin-1")
        candidate["combat.c"] = patch_combat(candidate["combat.c"].decode("latin-1")).encode("latin-1")
        text = _include(candidate["command5.c"].decode("latin-1"), "command5.c")
        text = elite_native.function(text, "attack_crt", lambda body: elite_native.replace_once(
            body, '        print(fd, "You hit for %d damage.\\n", n);',
            '        n = hd_elite_physical(crt_ptr, ply_ptr, n);\n'
            '        print(fd, "You hit for %d damage.\\n", n);', "elite physical contribution ordering"))
        candidate["command5.c"] = text.encode("latin-1")
        candidate["creature.c"] = patch_death(candidate["creature.c"].decode("latin-1")).encode("latin-1")
    except (KeyError, ValueError) as error:
        raise RuntimeError("Native elite transform refused: " + str(error)) from error
    changed = {name for name in candidate if candidate[name] != snapshot.get(name)}
    if changed != set(NEW) | set(PATCHED):
        raise RuntimeError("Elite transform changed an unexpected native source set")
    snapshot.clear()
    snapshot.update(candidate)


def fingerprint(world):
    return {name: party.hash_at(world, name) for name in sorted(TARGETS)}


def replay_world(world):
    return {name: party.hash_at(world, name) for name in sorted(HELP)}


def validate_binary(candidate, baseline):
    binary = party.support.regular(candidate)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in sources.FORBIDDEN_MARKERS) or
            party.symbols(candidate) != party.symbols(baseline) | NEW_SYMBOLS):
        raise RuntimeError("Unexpected regional elite ELF32 executable or public symbols")


def verify_candidate(output, manifest):
    require_baseline()
    try:
        metadata_ok = (
            manifest.get("regional_elites") is True and manifest.get("hunter_services") is True and
            manifest.get("quest_journal") is True and manifest.get("hunters") is True and
            manifest.get("bounties") is True and
            manifest.get("predecessor_manifest") == BASELINE and
            set(manifest["baseline"]) == TARGETS and set(manifest["candidate"]) == TARGETS and
            set(manifest["replay_world"]) == HELP and set(manifest["elite_world"]) == WORLD_TARGETS and
            manifest.get("rooms") == {path: manifest["candidate"][path] for path in elite_world.ROOM_PATHS} and
            {path for path, value in manifest["baseline"].items() if value is None}.difference(
                {GUIDE, elite_world.TEMPLATE_PATH, *("src_3.00/" + name for name in NEW)}) == set() and
            all(manifest["baseline"][path] is None for path in {GUIDE, *("src_3.00/" + name for name in NEW)}) and
            all(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)
                for group in ("candidate", "replay_world") for value in manifest[group].values()) and
            all(value is None or (isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value))
                for value in manifest["baseline"].values()) and
            all(row["before_sha256"] == manifest["baseline"][path] and
                row["after_sha256"] == manifest["candidate"][path] and
                type(row["bytes"]) is int and 0 < row["bytes"] <= elite_world.MAX_ROOM_BYTES
                for path, row in manifest["elite_world"].items())
        )
        files_ok = (metadata_ok and fingerprint(output) == manifest["candidate"] and
                    replay_world(output) == manifest["replay_world"] and
                    sources.source_hashes(sources.snapshot_source(output)) == manifest["candidate_source_inputs"] and
                    all(len(party.support.regular(output / path)) == row["bytes"]
                        for path, row in manifest["elite_world"].items()))
    except (KeyError, TypeError, AttributeError):
        files_ok = False
    if not files_ok:
        raise RuntimeError("The regional elite candidate differs from its exact manifest")


def stage(world, output, predecessor):
    require_baseline()
    if output.exists() or output.is_symlink() or world == output or world in output.parents:
        raise RuntimeError("Use a fresh private candidate directory outside the live world")
    snapshot, updates, plan = verify_world(world, predecessor)
    before, inherited_help = fingerprint(world), previous.replay_world(world)
    expected_new = {GUIDE, *("src_3.00/" + name for name in NEW)}
    if plan[elite_world.TEMPLATE_PATH]["before_sha256"] is None:
        expected_new.add(elite_world.TEMPLATE_PATH)
    if ({name for name, value in before.items() if value is None} != expected_new or
            any(value is None for value in inherited_help.values())):
        raise RuntimeError("A new elite source/help target exists or a predecessor file is absent")
    transform(snapshot)
    output.mkdir(mode=0o700)
    for directory in ("src_3.00", "help", "rooms", "objmon"):
        (output / directory).mkdir(mode=0o700)
    for name, data in snapshot.items():
        (output / "src_3.00" / name).write_bytes(data)
    for name in HELP:
        origin = ROOT / "engine/extensions/help.251" if name == GUIDE else world / name
        (output / name).write_bytes(party.support.regular(origin))
    for name, data in updates.items():
        (output / name).write_bytes(data)
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(output / "src_3.00"),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    validate_binary(output / BINARY, world / BINARY)
    verify_world(world, predecessor, plan)
    if before != fingerprint(world) or inherited_help != previous.replay_world(world):
        raise RuntimeError("Live inputs changed during regional elite staging")
    manifest = {
        "predecessor_manifest": BASELINE, "baseline": before, "candidate": fingerprint(output),
        "candidate_source_inputs": sources.source_hashes(snapshot), "replay_world": replay_world(output),
        "elite_world": plan, "rooms": {path: party.support.digest(updates[path]) for path in elite_world.ROOM_PATHS},
        "voidrealm": True, "staff_titles": True, "void2": True, "voidwards": True,
        "mirror5": True, "sheet": True, "regional": True, "bounties": True,
        "hunters": True, "quest_journal": True, "hunter_services": True, "regional_elites": True,
    }
    verify_candidate(output, manifest)
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print("PRIVATE REGIONAL ELITES CANDIDATE", party.support.digest(raw), flush=True)


def activate(output, receipt, helpers, predecessor):
    require_baseline()
    raw = party.support.regular(output / "manifest.json")
    manifest = json.loads(raw)
    verify_candidate(output, manifest)
    checksum = party.support.digest(raw)
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    if (replay.get("status") != "passed" or replay.get("manifest") != checksum or
            replay.get("binary") != manifest["candidate"][BINARY] or
            not isinstance(replay.get("checks"), list) or len(replay["checks"]) != len(CHECKS) or
            set(replay["checks"]) != CHECKS or manifest["baseline"][BINARY] != predecessor["candidate"][BINARY]):
        raise RuntimeError("Regional elite replay does not match the exact candidate")
    # party.activate invokes this callback while holding native-update.lock,
    # and repeats it immediately before installation. It audits the complete
    # room/template collision surface again, not just the four edited paths.
    party.activate(output, checksum, helpers, targets=TARGETS,
                   baseline_binary=predecessor["candidate"][BINARY], journal="regional-elites",
                   allow_existing_clans=True,
                   verify_world=lambda world: verify_world(world, predecessor, manifest["elite_world"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("hunter_services_manifest", type=Path)
    parser.add_argument("--apply", nargs=2, type=Path)
    args = parser.parse_args()
    try:
        predecessor = load_predecessor(args.hunter_services_manifest)
        if args.apply:
            activate(args.output.resolve(strict=True), args.apply[0].resolve(strict=True), args.apply[1], predecessor)
        else:
            stage(args.world.resolve(strict=True), args.output.resolve(), predecessor)
    except (RuntimeError, ValueError) as error:
        parser.error(str(error))
