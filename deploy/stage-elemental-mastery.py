#!/usr/bin/env python3
"""Stage and activate the 32 MP elemental scroll release."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("artifact_update", ROOT / "deploy/stage-artifact-night.py")
artifact = importlib.util.module_from_spec(spec)
spec.loader.exec_module(artifact)
party, sources, BINARY = artifact.party, artifact.sources, artifact.BINARY
BASELINE = "c8ae102c3032965c6dba89039a91784c865aa399506cc307e17ea5fa78634a89"
SPELLS = (
    ("ashen-surge", "SASHEN", "FIRE", 804, 93, "red dragon", "Red Dragon's Habitat"),
    ("rimefall", "SRIMEF", "WATER", 2498, 364, "Brumfundl the Frost Giant", "The Great Frost Giant Throne Room"),
    ("basalt-crash", "SBASAL", "EARTH", 2090, 232, "the Adamantine Dragon", "Adamantine Dragon's Cave"),
    ("tempest-lance", "STEMPL", "WIND", 977, 330, "Annetol the Blue Dragon", "Annetol's Cave"),
)
FIRST_ID = 56
LOOT = "hd_elemental_loot.inc"
HELP = {"help/spellfile", *(f"help/spell.{i}" for i in range(FIRST_ID, FIRST_ID + len(SPELLS)))}
TARGETS = {BINARY, *HELP, *(f"src_3.00/{name}" for name in ("global.c", "creature.c", "mtype.h", "Makefile", LOOT))}
CHECKS = {"all four rare scrolls teach their matching spells", "all four spells cast for exactly 32 MP",
          "elemental spells survive a restart and scrolls remain consumed"}


def verify_world(world, predecessor):
    snapshot = artifact.staff_update.verify_world(world, predecessor)
    for _, _, _, room, monster, name, _ in SPELLS:
        room_data = party.support.regular(world / f"rooms/r{room:05}")
        monster_data = party.support.regular(world / f"objmon/m{monster // 100:02}")
        offset = (monster % 100) * 1184
        if (len(room_data) < 480 or len(monster_data) < offset + 1184 or
                monster not in {struct.unpack_from("<h", room_data, 224 + i * 12)[0] for i in range(10)} or
                monster_data[offset:offset + 80].split(b"\0", 1)[0] != name.encode()):
            raise RuntimeError(f"Elemental scroll boss mismatch in room {room}.")
    return snapshot


def fingerprint(world):
    return {path: party.hash_at(world, path) for path in sorted(TARGETS)}


def transform(snapshot):
    def change(file, old, new):
        snapshot[file] = party.replace(snapshot[file].decode("latin-1"), old, new).encode("latin-1")

    registry = snapshot["global.c"].decode("latin-1").split("} spllist[] = {", 1)[1].split("\n};", 1)[0]
    names = re.findall(r'{\s*"([^"]+)",\s*(-?\w+),', registry)
    constants = {name: int(value) for name, value in re.findall(
        rb"(?m)^#define[ \t]+(S[A-Z0-9]+)[ \t]+(\d+)\b", snapshot["mtype.h"])}
    if ([constants.get(symbol.encode()) for _, symbol in names[:-1]] != list(range(FIRST_ID)) or
            names[-1] != ("@", "-1") or
            any(symbol.encode() in constants for _, symbol, *_ in SPELLS)):
        raise RuntimeError("Native spell IDs or table order differ from the reviewed scroll layout.")

    definitions = "".join(f"#define {symbol} {i}\n" for i, (_, symbol, *_) in enumerate(SPELLS, FIRST_ID))
    change("mtype.h", "#define SFORTU", definitions + "#define SFORTU")
    registry_entries = "".join(f'\t{{ "{name}", {symbol}, offensive_spell }},\n' for name, symbol, *_ in SPELLS)
    change("global.c", '\t{ "@", -1,0 }', registry_entries + '\t{ "@", -1,0 }')
    attacks = "".join(f"\t{{ {symbol}, {realm}, 32, 4, 6, 36, 3 }},\n" for _, symbol, realm, *_ in SPELLS)
    change("global.c", "\t{ -1, 0, 0, 0, 0, 0, 0 }", attacks + "\t{ -1, 0, 0, 0, 0, 0, 0 }")

    rows = "".join(f'    {{ {room}, "{boss}", "{name}", {symbol}, {realm} }},\n'
                   for name, symbol, realm, room, _, boss, _ in SPELLS)
    table = ("static const struct hd_elemental_boss {\n"
             "    int room;\n    const char *boss, *spell;\n    int spell_id, realm;\n"
             "} hd_elemental_bosses[] = {\n" + rows + "};\n\n")
    snapshot[LOOT] = table.encode() + party.support.regular(ROOT / "engine/extensions" / LOOT)
    change("creature.c", "void die(crt_ptr, att_ptr)", '#include "' + LOOT + '"\n\nvoid die(crt_ptr, att_ptr)')
    change("creature.c", "        hd_artifact_boss_defeated(crt_ptr, att_ptr);",
           "        hd_artifact_boss_defeated(crt_ptr, att_ptr);\n"
           "        {\n"
           "            int kind = hd_elemental_loot_kind(crt_ptr, att_ptr);\n"
           "            object scroll, *drop;\n"
           "            if (kind >= 0 && hd_elemental_scroll(&scroll, kind, mrand(1, 100))) {\n"
           "                drop = malloc(sizeof *drop);\n"
           "                if (drop) {\n"
           "                    *drop = scroll;\n"
           "                    add_obj_crt(drop, crt_ptr);\n"
           "                }\n"
           "            }\n"
           "        }")
    snapshot["Makefile"] += b"\ncreature.o: hd_elemental_loot.inc\n"


def stage(world, output, predecessor):
    if output.exists() or world in output.parents:
        raise RuntimeError("Use a fresh candidate directory outside the live world.")
    snapshot = verify_world(world, predecessor)
    before = fingerprint(world)
    new = {f"src_3.00/{LOOT}", *(path for path in HELP if path != "help/spellfile")}
    if {path for path, digest in before.items() if digest is None} != new:
        raise RuntimeError("An elemental release path differs from its expected baseline.")
    transform(snapshot)
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    (output / "help").mkdir(mode=0o700)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    catalog = party.support.regular(world / "help/spellfile")
    (output / "help/spellfile").write_bytes(catalog.rstrip() + b"\n\nMaster elemental spells (32 MP):\n"
                                          + "  ".join(row[0] for row in SPELLS).encode() + b"\n")
    for i, (name, _, realm, _, _, boss, room) in enumerate(SPELLS, FIRST_ID):
        (output / f"help/spell.{i}").write_text(
            f"{name.title()}\n\nA master {realm.lower()} attack against one target.\n"
            f"MP cost: 32\nSyntax: cast {name} <target>\n\n"
            f"A rare scroll may drop from {boss} in {room}.\n"
            f"Study it with: study {name}\n")
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    binary = party.support.regular(output / BINARY)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in sources.FORBIDDEN_MARKERS) or
            party.symbols(output / BINARY) != party.symbols(world / BINARY)):
        raise RuntimeError("Unexpected executable format or symbols in the elemental candidate.")
    verify_world(world, predecessor)
    if before != fingerprint(world):
        raise RuntimeError("Live files changed during staging.")
    manifest = {"baseline": before, "candidate": fingerprint(output), "rooms": {},
                "candidate_source_inputs": sources.source_hashes(snapshot), "elemental_mastery": True}
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print("PRIVATE ELEMENTAL MASTERY CANDIDATE", party.support.digest(raw), flush=True)


def activate(output, receipt, helpers, predecessor):
    raw = party.support.regular(output / "manifest.json")
    manifest = json.loads(raw)
    checksum = party.support.digest(raw)
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    if (manifest.get("elemental_mastery") is not True or replay.get("status") != "passed" or
            replay.get("manifest") != checksum or replay.get("binary") != manifest["candidate"][BINARY] or
            len(replay["checks"]) != len(CHECKS) or set(replay["checks"]) != CHECKS or
            sources.source_hashes(sources.snapshot_source(output)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("The candidate differs from the tested elemental scroll replay.")

    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=predecessor["candidate"][BINARY],
                   journal="elemental-mastery", allow_existing_clans=True,
                   verify_world=lambda world: verify_world(world, predecessor))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("artifact_manifest", type=Path)
    parser.add_argument("--apply", nargs=2, type=Path, metavar=("REPLAY_RECEIPT", "REVIEWED_HELPERS"))
    args = parser.parse_args()
    raw = party.support.regular(args.artifact_manifest)
    if party.support.digest(raw) != BASELINE:
        parser.error("Supply the verified live Artifact Night manifest.")
    if args.apply:
        activate(args.output.resolve(strict=True), args.apply[0].resolve(strict=True), args.apply[1], json.loads(raw))
    else:
        stage(args.world.resolve(strict=True), args.output.resolve(), json.loads(raw))
