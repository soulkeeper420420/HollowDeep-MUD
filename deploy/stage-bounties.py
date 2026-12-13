#!/usr/bin/env python3
"""Stage regional bounties against an independently verified Character Record manifest.

This is a build-only adapter. No activation, service restart, or production
writes are implemented. The reviewed manifest SHA256 must come from the host's
existing deployment receipt, not from an untrusted candidate.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import struct
import subprocess

HERE = Path(__file__).resolve().parent
BINARY = "src_3.00/frp.new"
HELP = "help/help.249"
TARGETS = {BINARY, "src_3.00/global.c", "src_3.00/hollowdeep.c", "src_3.00/creature.c", HELP}
ROOMS = (2002, 8940, 8946, 8600, 758, 760, 759, 804, 2090, 2498, 977)


def transform(snapshot, body=None):
    """Patch the command table, journal translation unit, and reviewed boss death hook."""
    if body is None:
        body = "\n".join((HERE / name).read_text(encoding="ascii")
                         for name in ("bounty-command.inc", "bounty-repeat.inc"))
    g = snapshot["global.c"].decode("latin-1")
    anchor = '{ "effects", 248, hd_effect },'
    declaration = "extern int hd_effect();"
    if g.count(anchor) != 1 or g.count(declaration) != 1:
        raise RuntimeError("Character Record command table differs")
    if re.search(r'\{\s*"bount(?:y|ies)"\s*,|\{\s*"[^"]+"\s*,\s*249\s*,', g):
        raise RuntimeError("Bounty name or command ID 249 already registered")
    g = g.replace(declaration, declaration + "\nextern int hd_bounty();", 1)
    g = g.replace(anchor, anchor + '\n    { "bounty", 249, hd_bounty },\n    { "bounties", 249, hd_bounty },', 1)
    source = snapshot["hollowdeep.c"].decode("latin-1")
    for signature in ("static int load_journal(", "static int save_journal(",
                      "static void storage_error(", "struct hd_state {"):
        if source.count(signature) != 1:
            raise RuntimeError("Unexpected Chronicle helper: " + signature)
    if "hd_bounty" in source:
        raise RuntimeError("Bounty code already present")
    death = snapshot["creature.c"].decode("latin-1")
    hook = "            if (kind >= 0 && hd_elemental_scroll(&scroll, kind, mrand(1, 100))) {"
    start = death.index("void die(crt_ptr, att_ptr)")
    marker = "int kind = hd_elemental_loot_kind(crt_ptr, att_ptr);"
    if (death.count(hook) != 1 or death.count(marker) != 1 or
            not start < death.index(marker) < death.index(hook) or
            "hd_bounty_boss_defeated" in death):
        raise RuntimeError("Native boss-death anchor differs")
    death = death.replace(hook,
        "            if (kind >= 0) {\n"
        "                extern void hd_bounty_boss_defeated(creature *, creature *);\n"
        "                hd_bounty_boss_defeated(crt_ptr, att_ptr);\n"
        "            }\n" + hook, 1)
    ordinary = "        hd_party_begin(crt_ptr, &party);"
    if death.count(ordinary) != 1 or not start < death.index(ordinary) < death.index(marker):
        raise RuntimeError("Unexpected ordinary monster death anchor")
    death = death.replace(ordinary, ordinary +
        "\n        {\n"
        "            extern void hd_bounty_ordinary_defeated(creature *, creature *);\n"
        "            hd_bounty_ordinary_defeated(crt_ptr, att_ptr);\n"
        "        }", 1)
    snapshot["creature.c"] = death.encode("latin-1")
    snapshot["global.c"] = g.encode("latin-1")
    snapshot["hollowdeep.c"] = (source + "\n" + body).encode("latin-1")


def load_tools():
    spec = importlib.util.spec_from_file_location("sheet", HERE / "stage-sheet.py")
    sheet = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sheet)
    return sheet


def stage(world, output, predecessor_path, expected_sha):
    sheet = load_tools()
    party, sources = sheet.party, sheet.sources
    if output.exists() or output == world or world in output.parents:
        raise RuntimeError("Use a fresh staging directory outside the world")
    raw = party.support.regular(predecessor_path)
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha) or party.support.digest(raw) != expected_sha:
        raise RuntimeError("Supply the independently reviewed Character Record manifest hash")
    previous = json.loads(raw)
    for key in ("sheet", "mirror5", "voidwards", "void2", "voidrealm", "staff_titles"):
        if previous.get(key) is not True:
            raise RuntimeError("Unexpected predecessor feature set")

    def fingerprint(root):
        return {name: party.hash_at(root, name) for name in sorted(TARGETS)}

    def verify():
        snap = sheet.void.verify_world(world, previous)
        for path, sha in previous["candidate"].items():
            if party.hash_at(world, path) != sha:
                raise RuntimeError("Predecessor file differs: " + path)
        room_hashes = {}
        for room in ROOMS:
            path = f"rooms/r{room:05}"
            data = party.support.regular(world / path)
            if len(data) < 2 or struct.unpack_from("<h", data)[0] != room:
                raise RuntimeError("Regional checkpoint room differs: " + path)
            room_hashes[path] = party.support.digest(data)
        return snap, room_hashes

    snapshot, room_hashes = verify()
    before = fingerprint(world)
    if before[HELP] is not None:
        raise RuntimeError("Help page 249 already exists")
    transform(snapshot)
    output.mkdir(mode=0o700)
    src = output / "src_3.00"
    src.mkdir(mode=0o700)
    (output / "help").mkdir(mode=0o700)
    for name, data in snapshot.items():
        (src / name).write_bytes(data)
    (output / HELP).write_bytes((HERE / "bounty-help.txt").read_bytes())
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(src),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)
    binary = party.support.regular(output / BINARY)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in sources.FORBIDDEN_MARKERS) or
            party.symbols(output / BINARY) != party.symbols(world / BINARY) | {"hd_bounty", "hd_bounty_boss_defeated", "hd_bounty_ordinary_defeated"}):
        raise RuntimeError("Unexpected candidate binary")
    _, final_rooms = verify()
    if before != fingerprint(world) or final_rooms != room_hashes:
        raise RuntimeError("Live inputs changed during staging")
    manifest = {key: previous[key] for key in
                ("sheet", "mirror5", "voidwards", "void2", "voidrealm", "staff_titles")}
    manifest.update(bounties=True, elite_bounties=True, repeatable_bounties=True, activation_allowed=False, baseline=before,
                    candidate=fingerprint(output), predecessor_sha256=expected_sha,
                    candidate_source_inputs=sources.source_hashes(snapshot),
                    verified_room_inputs=room_hashes, rooms={})
    data = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(data)
    print("BOUNTY CANDIDATE (not released):", party.support.digest(data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("sheet_manifest", type=Path)
    parser.add_argument("--sheet-sha256", required=True)
    args = parser.parse_args()
    stage(args.world.resolve(strict=True), args.output.resolve(),
          args.sheet_manifest.resolve(strict=True), args.sheet_sha256)
