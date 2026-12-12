#!/usr/bin/env python3
"""Stage Artifact Night alongside the verified staff and event release."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("staff_update", ROOT / "deploy/stage-staff-event-operations.py")
staff_update = importlib.util.module_from_spec(spec)
spec.loader.exec_module(staff_update)
party, sources, BINARY = staff_update.party, staff_update.sources, staff_update.BINARY
BASELINE = "505aef20e6ad5cca771b05701aa3a6ec79310ff14cb664779ff96b7090a60337"
NEW = ("hollowdeep_artifact.c", "hollowdeep_artifact.h", "hd_artifact_store.inc")
PATCHED = ("Makefile", "global.c", "creature.c", "command2.c", "hollowdeep_game.c",
           "hollowdeep_home.c", "hollowdeep_staff.c", "hd_player_store.c")
HELP = staff_update.expeditions.ARTIFACT_HELP
TARGETS = {BINARY, HELP, *(f"src_3.00/{name}" for name in (*NEW, *PATCHED))}
BOSSES = ((1392, 154, "the crypt keeper"), (967, 319, "pirate captain"),
          (3088, 331, "paranoid wizard"))
ADDED = {"hd_artifact", "hd_artifact_award", "hd_artifact_boss_defeated", "hd_artifact_identify",
         "hd_artifact_item", "hd_artifact_kind", "hd_artifact_monster_hit", "hd_artifact_reload"}


def hashes(world):
    return {name: party.hash_at(world, name) for name in sorted(TARGETS)}


def verify_bosses(world):
    for room, index, name in BOSSES:
        room_data = party.support.regular(world / f"rooms/r{room:05}")
        monster = party.support.regular(world / f"objmon/m{index // 100:02}")
        offset = index % 100 * 1184
        if (len(room_data) < 480 or len(monster) < offset + 1184 or
                index not in {struct.unpack_from("<h", room_data, 224 + i * 12)[0] for i in range(10)} or
                monster[offset:offset + 80].split(b"\0", 1)[0] != name.encode()):
            raise RuntimeError(f"Boss placement or identity differs in room {room}.")


def transform(snapshot):
    extensions = ROOT / "engine/extensions"
    for name in NEW:
        snapshot[name] = party.support.regular(extensions / name)

    def replace(name, old, new):
        snapshot[name] = party.replace(snapshot[name].decode("latin-1"), old, new).encode("latin-1")

    for name, header in (("global.c", "hollowdeep_game.h"), ("creature.c", "hollowdeep_game.h"),
                         ("command2.c", "mstruct.h"), ("hollowdeep_game.c", "hollowdeep_game.h"),
                         ("hollowdeep_home.c", "hollowdeep_home.h"),
                         ("hd_player_store.c", "hd_player_store.h")):
        anchor = f'#include "{header}"'
        replace(name, anchor, anchor + '\n#include "hollowdeep_artifact.h"')
    replace("Makefile", "frp.new: $(OBJECTS)", "OBJECTS += hollowdeep_artifact.o\n\nfrp.new: $(OBJECTS)")
    snapshot["Makefile"] += (b"\nhollowdeep_artifact.o creature.o command2.o hollowdeep_game.o "
                             b"global.o hollowdeep_home.o hd_player_store.o: hollowdeep_artifact.h\n"
                             b"hd_player_store.o: hd_artifact_store.inc\n")
    replace("global.c", '246, hd_game_log },', '246, hd_game_log },\n\t{ "artifact", 247, hd_artifact },')
    replace("creature.c", "        hd_party_begin(crt_ptr, &party);",
            "        hd_party_begin(crt_ptr, &party);\n        hd_artifact_boss_defeated(crt_ptr, att_ptr);")
    replace("creature.c", "        m = MIN(atd_ptr->hpcur, n);",
            "        if (att_ptr->type == MONSTER && !F_ISSET(att_ptr, MDMFOL))\n"
            "            n = hd_artifact_monster_hit(atd_ptr, n);\n"
            "        if (n <= 0) return 0;\n"
            "        m = MIN(atd_ptr->hpcur, n);")
    # The inventory listing already uses a bounded array. Include the suffix only
    # after checking that the fragment and punctuation fit.
    inventory = snapshot["command2.c"].decode("latin-1")
    start = inventory.index("int inventory(")
    stop = inventory.index("return(0);", inventory.index('print(fd, "%s.\\n", str);', start))
    region = inventory[start:stop]
    fragment = """{
                const char *name = obj_str(op->obj, m, flags);
                int artifact = hd_artifact_kind(op->obj) >= 0;
                const char *color = artifact && F_ISSET(ply_ptr, PANSIC) ? "\\033[36m" : "";
                const char *reset = *color ? "\\033[0m" : "";
                const char *suffix = artifact ? " - An artifact" : "";
                size_t used = strlen(str);
                if (used + strlen(color) + strlen(name) + strlen(reset) + strlen(suffix) + 3 >= sizeof str) break;
                snprintf(str + used, sizeof str - used, "%s%s%s%s, ", color, name, reset, suffix);
            }"""
    region = party.replace(region, 'strcat(str, obj_str(op->obj, m, flags));\n\t\t\tstrcat(str, ", ");', fragment)
    snapshot["command2.c"] = (inventory[:start] + region + inventory[stop:]).encode("latin-1")
    replace("hollowdeep_game.c", "    identify_flags(player, item, slot, color);",
            "    identify_flags(player, item, slot, color);\n    hd_artifact_identify(player, item);")
    replace("hollowdeep_staff.c", 'strcmp(name, "game-log.db")) || !data_directory()',
            'strcmp(name, "game-log.db") && strcmp(name, "artifact-night.db")) || !data_directory()')
    replace("hollowdeep_staff.c", 'strcmp(name, "deities.db")) || !data_directory()',
            'strcmp(name, "deities.db") && strcmp(name, "artifact-night.db")) || !data_directory()')
    replace("hd_player_store.c", '        || !strcmp(claim, HD_CLAN_SANCTUARY_ID)',
            '        || !strcmp(claim, HD_CLAN_SANCTUARY_ID)\n'
            '        || !strcmp(claim, "ffffffffffffffffffffffffffffff88")\n'
            '        || !strcmp(claim, "ffffffffffffffffffffffffffffff89")\n'
            '        || !strcmp(claim, "ffffffffffffffffffffffffffffff8a")')
    replace("hd_player_store.c", '#include "hd_clan_sanctuary_store.inc"',
            '#include "hd_clan_sanctuary_store.inc"\n#include "hd_artifact_store.inc"')
    snapshot["hollowdeep_home.c"] += (b"\nint hd_artifact_reload(creature *player)\n{\n"
                                      b"    home_fence(player);\n"
                                      b'    print(player->fd, "Artifact award needs verification. Reconnect and try the claim again.\\n");\n'
                                      b"    output_buf();\n    return DISCONNECT;\n}\n")
    replace("hollowdeep_home.c", "    case 242: case 244:", "    case 242: case 244: case 247:")


def stage(world, output, baseline):
    if output.exists() or world in output.parents:
        raise RuntimeError("Use a fresh candidate directory outside the live world.")
    snapshot = staff_update.verify_world(world, baseline)
    before = hashes(world)
    if any(before[f"src_3.00/{name}"] is not None for name in NEW) or before[HELP] is not None:
        raise RuntimeError("An Artifact Night target is already defined.")
    verify_bosses(world)
    transform(snapshot)
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    for directory in (source, output / "help"):
        directory.mkdir(mode=0o700)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    (output / HELP).write_bytes(party.support.regular(ROOT / "engine/extensions/help.247"))
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    binary = party.support.regular(output / BINARY)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in staff_update.expeditions.identify.homes.reader.FORBIDDEN_MARKERS) or
            party.symbols(output / BINARY) != party.symbols(world / BINARY) | ADDED):
        raise RuntimeError("Unexpected executable format or symbols in the artifact candidate.")
    staff_update.verify_world(world, baseline)
    verify_bosses(world)
    if before != hashes(world):
        raise RuntimeError("Live files changed during staging.")
    manifest = {"baseline": before, "candidate": hashes(output), "rooms": {},
                "candidate_source_inputs": sources.source_hashes(snapshot), "artifact_night": True}
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print("PRIVATE ARTIFACT NIGHT CANDIDATE", party.support.digest(raw), flush=True)


def activate(output, receipt, helpers, baseline):
    raw = party.support.regular(output / "manifest.json")
    manifest = json.loads(raw)
    checksum = party.support.digest(raw)
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    checks = staff_update.expeditions.ARTIFACT_CHECKS
    if (manifest.get("artifact_night") is not True or replay.get("status") != "passed" or
            replay.get("manifest") != checksum or replay.get("binary") != manifest["candidate"][BINARY] or
            len(replay["checks"]) != len(checks) or set(replay["checks"]) != checks or
            sources.source_hashes(sources.snapshot_source(output)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("The candidate differs from the tested Artifact Night replay.")

    def guard(world):
        staff_update.verify_world(world, baseline)
        verify_bosses(world)

    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=baseline["candidate"][BINARY],
                   journal="artifact-night", allow_existing_clans=True, verify_world=guard)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("staff_manifest", type=Path)
    parser.add_argument("--apply", nargs=2, type=Path, metavar=("REPLAY_RECEIPT", "REVIEWED_HELPERS"))
    args = parser.parse_args()
    raw = party.support.regular(args.staff_manifest)
    if not re.fullmatch(r"[0-9a-f]{64}", BASELINE) or party.support.digest(raw) != BASELINE:
        parser.error("Supply the verified live staff release manifest.")
    baseline = json.loads(raw)
    if args.apply:
        receipt, helpers = args.apply
        activate(args.output.resolve(strict=True), receipt.resolve(strict=True), helpers, baseline)
    else:
        stage(args.world.resolve(strict=True), args.output.resolve(), baseline)
