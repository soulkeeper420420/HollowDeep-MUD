#!/usr/bin/env python3
"""Stage regional Bounty Boards on the verified Character Record release."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("sheet_stage", ROOT / "deploy/stage-sheet.py")
sheet = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sheet)
party, sources, BINARY = sheet.party, sheet.sources, sheet.BINARY
BASELINE = "1e248e52fdf0c19bf58833634920a21e9885bb02d7d2f4271ec662eda23b9c89"
NEW = ("hollowdeep_bounty.c", "hollowdeep_bounty.h", "hd_bounty_store.inc")
PATCHED = ("Makefile", "global.c", "creature.c", "room.c", "update.c", "files1.c",
           "hollowdeep_home.c", "hd_player_store.c", "hollowdeep.c")
HELP = sheet.HELP | {"help/help.248", "help/help.249"}
TARGETS = {BINARY, *HELP, *(f"src_3.00/{name}" for name in (*NEW, *PATCHED))}
ADDED = {"hd_bounty", "hd_bounty_kill", "hd_bounty_monster_origin", "hd_bounty_monster_forget",
         "hd_bounty_room_notice", "hd_bounty_fence", "hd_bounty_reload", "hd_bounty_record_valid",
         "hd_bounty_read", "hd_bounty_update", "hd_bounty_restore_room"}
CHECKS = sheet.CHECKS | {
    "regional boards and native help", "contract acceptance and natural target credit",
    "contract progress survives reconnect and restart", "contract claim pays once and preserves assets",
    "weekly elite contract and private history", "native bounty store failures and corruption",
    "regional bounty command and rotation boundaries",
}
# Stable catalogue identities, independently checked against the installed world.
CATALOG = (
    (17, "giant rat", 200, 239), (40, "sewer rat", 240, 267),
    (322, "goblin", 3010, 3065), (502, "goblin guard", 3024, 3065),
    (218, "alligator", 2053, 2059), (219, "crocodile", 2053, 2059),
    (154, "the crypt keeper", 1392, 1392), (319, "pirate captain", 967, 967),
    (331, "paranoid wizard", 3088, 3088),
)


def verify_catalog(world):
    placements = []
    for number in (2, 1000, 2002):
        data = party.support.regular(world / f"rooms/r{number:05}")
        if len(data) < 484 or struct.unpack_from("<h", data)[0] != number:
            raise RuntimeError(f"Bounty board room {number} is missing or malformed")
    for template, name, first, last in CATALOG:
        data = party.support.regular(world / f"objmon/m{template // 100:02}")
        offset = template % 100 * 1184
        if len(data) < offset + 1184 or data[offset:offset + 80].split(b"\0", 1)[0] != name.encode():
            raise RuntimeError(f"Bounty monster template {template} no longer matches {name}")
        found = []
        for number in range(first, last + 1):
            path = world / f"rooms/r{number:05}"
            if not path.exists():
                continue
            room = party.support.regular(path)
            if len(room) < 484 or struct.unpack_from("<h", room)[0] != number:
                raise RuntimeError(f"Invalid bounty region room {number}")
            random = struct.unpack_from("<10h", room, 192)
            permanent = tuple(struct.unpack_from("<h", room, 224 + i * 12)[0] for i in range(10))
            if template in permanent or (first != last and template in random):
                found.append(number)
        if not found:
            raise RuntimeError(f"No natural spawn for bounty template {template} in its region")
        placements.append({"template": template, "name": name, "rooms": found})
    return placements


def verify_world(world, predecessor):
    snapshot = sources.snapshot_source(world)
    if (sources.source_hashes(snapshot) != predecessor["candidate_source_inputs"] or
            any(party.hash_at(world, name) != digest for name, digest in predecessor["candidate"].items())):
        raise RuntimeError("Live source or release targets differ from the verified Character Record release")
    verify_catalog(world)
    return snapshot


def transform(snapshot):
    def change(name, anchor, replacement):
        snapshot[name] = party.replace(snapshot[name].decode("latin-1"), anchor, replacement).encode("latin-1")

    def function(name, signature, edit):
        data = snapshot[name].decode("latin-1")
        if data.count(signature) != 1:
            raise RuntimeError(f"Unexpected function boundary in {name}: {signature}")
        start = data.index(signature)
        end = data.index("\n}\n", start) + 3
        snapshot[name] = (data[:start] + edit(data[start:end]) + data[end:]).encode("latin-1")

    for name in NEW:
        if name in snapshot:
            raise RuntimeError(f"Bounty source already exists: {name}")
        snapshot[name] = party.support.regular(ROOT / "engine/extensions" / name)
    for name in ("global.c", "creature.c", "room.c", "update.c", "files1.c", "hollowdeep.c"):
        change(name, '#include "mstruct.h"', '#include "mstruct.h"\n#include "hollowdeep_bounty.h"')
    for name, header in (("hollowdeep_home.c", "hollowdeep_home.h"), ("hd_player_store.c", "hd_player_store.h")):
        change(name, f'#include "{header}"', f'#include "{header}"\n#include "hollowdeep_bounty.h"')
    change("hollowdeep_home.c", '#include "hollowdeep_bounty.h"',
           '#include "hollowdeep_bounty.h"\n#include <sys/socket.h>')
    change("Makefile", "frp.new: $(OBJECTS)", "OBJECTS += hollowdeep_bounty.o\n\nfrp.new: $(OBJECTS)")
    snapshot["Makefile"] += (b"\nhollowdeep_bounty.o global.o creature.o room.o update.o files1.o "
                             b"hollowdeep.o hollowdeep_home.o hd_player_store.o: hollowdeep_bounty.h\n"
                             b"hd_player_store.o: hd_bounty_store.inc\n")
    if re.search(rb'\{\s*"(?:bounty|bounties)"|,\s*249\s*,', snapshot["global.c"]):
        raise RuntimeError("Bounty command name or number is occupied")
    change("global.c", '{ "effects", 248, hd_effect },',
           '{ "effects", 248, hd_effect },\n    { "bounty", 249, hd_bounty },\n    { "bounties", 249, hd_bounty },')
    change("hd_player_store.c", '        || !strcmp(claim, "ffffffffffffffffffffffffffffff8a")',
           '        || !strcmp(claim, "ffffffffffffffffffffffffffffff8a")' +
           "".join(f"\n        || !strcmp(claim, HD_BOUNTY_RECEIPT_{i})" for i in range(4)))
    change("hd_player_store.c", '#include "hd_artifact_store.inc"',
           '#include "hd_artifact_store.inc"\n#include "hd_bounty_store.inc"')
    change("hollowdeep_home.c", "case 242: case 244: case 247:", "case 242: case 244: case 247: case 249:")
    snapshot["hollowdeep_home.c"] += b'''
/* Deferred fencing is safe while monster death still holds player pointers. */
void hd_bounty_fence(creature *player)
{
    static const char notice[] = "\\r\\nYour bounty progress needs verification. Please reconnect.\\r\\n";
    home_fence(player);
    if (player && player->fd >= 0 && player->fd < PMAX && Ply[player->fd].ply == player) {
        /* Signal EOF to the next input pass; never free a party member from die().
         * A targeted notice avoids output_buf(), which can disconnect others. */
        (void)write(player->fd, notice, sizeof notice - 1);
        (void)shutdown(player->fd, SHUT_RD);
    }
}
int hd_bounty_reload(creature *player)
{
    home_fence(player);
    print(player->fd, "Bounty save needs verification. Reconnect before continuing.\\n");
    output_buf();
    return DISCONNECT;
}
'''
    # Natural spawns and validated permanent populations from completed room
    # reads certify identity. Generic loads, summons and inspection copies do not.
    function("update.c", "void update_random(t)", lambda text: party.replace(
        text, "            add_active(crt_ptr);",
        "            hd_bounty_monster_origin(crt_ptr, rom_ptr->random[n]);\n            add_active(crt_ptr);"))
    function("room.c", "void add_permcrt_rom(rom_ptr)", lambda text: party.replace(
        text, "\t\t\tif(rom_ptr->first_ply)",
        "            hd_bounty_monster_origin(crt_ptr, rom_ptr->perm_mon[i].misc);\n\t\t\tif(rom_ptr->first_ply)"))
    function("files1.c", "void free_crt(crt_ptr)", lambda text: party.replace(
        text, "\n\tfree(crt_ptr);", "\n\thd_bounty_monster_forget(crt_ptr);\n\tfree(crt_ptr);"))
    function("files1.c", "int read_rom(fd, rom_ptr)", lambda text: party.replace(
        text, "\tif(error)\n\t\treturn(-1);\n\telse\n\t\treturn(0);",
        "\tif(error)\n\t\treturn(-1);\n\thd_bounty_restore_room(rom_ptr);\n\treturn(0);"))
    function("creature.c", "void die(crt_ptr, att_ptr)", lambda text: party.replace(
        text, "        if(F_ISSET(crt_ptr, MPERMT))", """        {
            int bounty_member;
            /* Instant-death attacks enter die() without reducing HP first. */
            crt_ptr->hpcur = 0;
            for (bounty_member = 0; bounty_member < party.count; ++bounty_member)
                hd_bounty_kill(party.players[bounty_member], crt_ptr);
            hd_bounty_monster_forget(crt_ptr);
        }
        if(F_ISSET(crt_ptr, MPERMT))"""))
    def room_notice(text):
        return text[:-2] + "    hd_bounty_room_notice(ply_ptr);\n}\n"
    function("room.c", "void display_rom(ply_ptr, rom_ptr)", room_notice)
    change("hollowdeep.c", '    print(player->fd, "Timed monster XP/gold events: hbonus\\n");',
           '    print(player->fd, "Timed monster XP/gold events: hbonus\\n");\n'
           '    print(player->fd, "Regional contracts: bounty | bounty active | bounty rank\\n");')


def fingerprint(world):
    return {name: party.hash_at(world, name) for name in sorted(TARGETS)}


def stage(world, output, predecessor):
    if output.exists() or world == output or world in output.parents:
        raise RuntimeError("Use a fresh private output directory outside the live world")
    snapshot = verify_world(world, predecessor)
    before = fingerprint(world)
    expected_new = {"help/help.249", *(f"src_3.00/{name}" for name in NEW)}
    if {name for name, value in before.items() if value is None} != expected_new:
        raise RuntimeError("New bounty targets already exist or old release targets are missing")
    placements = verify_catalog(world)
    transform(snapshot)
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    (output / "help").mkdir(mode=0o700)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    for name in HELP - {"help/help.249"}:
        (output / name).write_bytes(party.support.regular(world / name))
    (output / "help/help.249").write_bytes(party.support.regular(ROOT / "engine/extensions/help.249"))
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    binary = party.support.regular(output / BINARY)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in sources.FORBIDDEN_MARKERS) or
            party.symbols(output / BINARY) != party.symbols(world / BINARY) | ADDED):
        raise RuntimeError("Unexpected native bounty binary or public symbols")
    verify_world(world, predecessor)
    if before != fingerprint(world):
        raise RuntimeError("Live inputs changed while the bounty candidate was built")
    manifest = {"baseline": before, "candidate": fingerprint(output), "rooms": {},
                "candidate_source_inputs": sources.source_hashes(snapshot), "bounty_catalog": placements,
                "voidrealm": True, "staff_titles": True, "void2": True, "voidwards": True,
                "mirror5": True, "sheet": True, "bounties": True}
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print("PRIVATE BOUNTY CANDIDATE", party.support.digest(raw), flush=True)


def activate(output, receipt, helpers, predecessor):
    raw = party.support.regular(output / "manifest.json")
    manifest = json.loads(raw)
    checksum = party.support.digest(raw)
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    if (manifest.get("bounties") is not True or replay.get("status") != "passed" or
            replay.get("manifest") != checksum or replay.get("binary") != manifest["candidate"][BINARY] or
            len(replay["checks"]) != len(CHECKS) or set(replay["checks"]) != CHECKS or
            sources.source_hashes(sources.snapshot_source(output)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("Bounty replay does not match the exact candidate")
    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=predecessor["candidate"][BINARY],
                   journal="bounties", allow_existing_clans=True,
                   verify_world=lambda world: verify_world(world, predecessor))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("sheet_manifest", type=Path)
    parser.add_argument("--apply", nargs=2, type=Path)
    args = parser.parse_args()
    raw = party.support.regular(args.sheet_manifest)
    if party.support.digest(raw) != BASELINE:
        parser.error("Supply the verified live Character Record manifest")
    if args.apply:
        activate(args.output.resolve(strict=True), args.apply[0].resolve(strict=True), args.apply[1], json.loads(raw))
    else:
        stage(args.world.resolve(strict=True), args.output.resolve(), json.loads(raw))
