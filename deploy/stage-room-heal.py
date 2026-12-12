"""Native party healing release against Defensive Wards."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("elemental", ROOT / "deploy/stage-elemental-mastery.py")
elemental = importlib.util.module_from_spec(spec)
spec.loader.exec_module(elemental)
party, sources, BINARY = elemental.party, elemental.sources, elemental.BINARY
BASELINE = "b81b8b1120c06c18a28857440c67594149ff67c510ad9213db072924c4e5c771"
HELP = {"help/spellfile", "help/spell.66"}
FILES = ("global.c", "magic1.c", "hd_elemental_loot.inc")
TARGETS = {BINARY, *HELP, *(f"src_3.00/{name}" for name in FILES)}
CHECKS = {"cleric scroll and class restriction", "party heal and bystander isolation", "healing persists after restart"}
SYMBOLS = {"hd_room_heal"}
verify_world = elemental.verify_world


def fingerprint(world):
    return {path: party.hash_at(world, path) for path in sorted(TARGETS)}


def transform(snapshot):
    def change(file, anchor, replacement):
        snapshot[file] = party.replace(snapshot[file].decode("latin-1"), anchor, replacement).encode("latin-1")

    change("global.c", "#define MIGNORE", "extern int hd_room_heal(creature *, cmd *, int);\n#define MIGNORE")
    anchor = '\t{ "@", -1,0 }'
    change("global.c", anchor, '    { "room-heal", 66, hd_room_heal },\n' + anchor)
    snapshot["magic1.c"] += b"\n" + party.support.regular(ROOT / "deploy/room-heal.inc")
    anchor = "} ward_drops[] = {"
    change("hd_elemental_loot.inc", anchor, anchor + '\n    { 2, 11, "room-heal", 67 },')
    anchor = "    scroll->magicpower = power;"
    change("hd_elemental_loot.inc", anchor, anchor + """
    if (power == 67) {
        F_SET(scroll, OCLSEL);
        F_SET(scroll, OCLSEL + CLERIC);
    }""")


def stage(world, output, predecessor):
    if output.exists() or world in output.parents:
        raise RuntimeError("Use a fresh candidate directory outside the live world.")
    snapshot = verify_world(world, predecessor)
    before = fingerprint(world)
    new = HELP - {"help/spellfile"}
    if {path for path, digest in before.items() if digest is None} != new:
        raise RuntimeError("An healing release path differs from its expected baseline.")
    transform(snapshot)
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    (output / "help").mkdir(mode=0o700)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    catalog = party.support.regular(world / "help/spellfile")
    (output / "help/spellfile").write_bytes(catalog.rstrip() + b"\n\nCleric party healing: room-heal (30 MP)\n")
    (output / "help/spell.66").write_text(
        "Room Heal\nMP cost: 30\nSyntax: cast room-heal\n"
        "Clerics restore up to 40 HP to each injured living party member here, including themselves.\n"
        "If nobody needs healing, no mana is spent. Study room-heal from the Adamantine Dragon.\n")
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    binary = party.support.regular(output / BINARY)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in sources.FORBIDDEN_MARKERS) or
            party.symbols(output / BINARY) != party.symbols(world / BINARY) | SYMBOLS):
        raise RuntimeError("Unexpected executable format or symbols in the healing candidate.")
    verify_world(world, predecessor)
    if before != fingerprint(world):
        raise RuntimeError("Live files changed during staging.")
    manifest = {"baseline": before, "candidate": fingerprint(output), "rooms": {},
                "candidate_source_inputs": sources.source_hashes(snapshot), "room_heal": True}
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print("PRIVATE ROOM HEAL CANDIDATE", party.support.digest(raw), flush=True)


def activate(output, receipt, helpers, predecessor):
    raw = party.support.regular(output / "manifest.json")
    manifest = json.loads(raw)
    checksum = party.support.digest(raw)
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    if (manifest.get("room_heal") is not True or replay.get("status") != "passed" or
            replay.get("manifest") != checksum or replay.get("binary") != manifest["candidate"][BINARY] or
            len(replay["checks"]) != len(CHECKS) or set(replay["checks"]) != CHECKS or
            sources.source_hashes(sources.snapshot_source(output)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("The candidate differs from the tested healing replay.")

    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=predecessor["candidate"][BINARY],
                   journal="room_heal", allow_existing_clans=True,
                   verify_world=lambda world: verify_world(world, predecessor))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("wards_manifest", type=Path)
    parser.add_argument("--apply", nargs=2, type=Path, metavar=("REPLAY_RECEIPT", "REVIEWED_HELPERS"))
    args = parser.parse_args()
    raw = party.support.regular(args.wards_manifest)
    if party.support.digest(raw) != BASELINE:
        parser.error("Supply the verified live Defensive Wards manifest.")
    if args.apply:
        activate(args.output.resolve(strict=True), args.apply[0].resolve(strict=True), args.apply[1], json.loads(raw))
    else:
        stage(args.world.resolve(strict=True), args.output.resolve(), json.loads(raw))
