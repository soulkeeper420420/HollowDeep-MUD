"""Native voidrealm proficiency release against Room Heal."""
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
BASELINE = "44101f4ed0f67712d7167e68739ce5c19c934653f36dec2dc1f7b846456b8464"
SPELLS = (("harm", 24, 0, "Deals 4d6 + 24 damage."),
          ("drain-mana", 8, 3, "Transfers up to 14 MP from a monster with mana."),
          ("drain-soul", 22, 1, "Deals 3d6 + 15 damage and restores half the damage dealt as HP."))
HELP = {"help/spellfile", "help/spell.67", "help/spell.68", "help/spell.69"}
FILES = ("global.c", "magic1.c", "hd_elemental_loot.inc", "player.c", "command4.c", "mtype.h", "hollowdeep.c")
TARGETS = {BINARY, *HELP, *(f"src_3.00/{name}" for name in FILES)}
CHECKS = {"scroll learning and separate proficiency", "shared realm progression", "rank survives restart and drains work"}
SYMBOLS = {"hd_voidrealm_xp", "hd_train_voidrealm", "hd_harm", "hd_drain_mana", "hd_drain_soul"}
verify_world = elemental.verify_world


def fingerprint(world):
    return {path: party.hash_at(world, path) for path in sorted(TARGETS)}


def transform(snapshot):
    def change(file, anchor, replacement):
        snapshot[file] = party.replace(snapshot[file].decode("latin-1"), anchor, replacement).encode("latin-1")

    change("global.c", "#define MIGNORE", "extern int hd_harm(), hd_drain_mana(), hd_drain_soul();\n#define MIGNORE")
    change("mtype.h", "#define EARTH ", "#define VOID_REALM 5\n#define EARTH ")
    anchor = "int mprofic(ply_ptr, index)"
    change("player.c", anchor, (ROOT / "deploy/voidrealm-realm.inc").read_text() + "\n" + anchor)
    change("player.c", "n = ply_ptr->realm[index-1];",
           "if (index == VOID_REALM) n = hd_voidrealm_xp(ply_ptr);\n"
           "    else if (index >= EARTH && index <= WATER) n = ply_ptr->realm[index-1];\n"
           "    else return 0;")
    anchor = "mprofic(ply_ptr, FIRE), mprofic(ply_ptr, WATER));"
    change("command4.c", anchor, anchor + '\n    print(fd, "Void: %d%%\\n", mprofic(ply_ptr, VOID_REALM));')
    anchor = "qsort(known, count, sizeof(known[0]), spell_name_order);"
    change("hollowdeep.c", anchor, anchor + """
    {
        extern long hd_voidrealm_xp(creature *);
        extern int mprofic();
        print(player->fd, "Void: %d%% (%ld realm XP)\\n", mprofic(player, VOID_REALM), hd_voidrealm_xp(player));
    }""")
    anchor = '\t{ "@", -1,0 }'
    entries = "".join(f'    {{ "{name}", {i}, hd_{name.replace("-", "_")} }},\n'
                      for i, (name, *_) in enumerate(SPELLS, 67))
    change("global.c", anchor, entries + anchor)
    snapshot["magic1.c"] += b"\n" + party.support.regular(ROOT / "deploy/voidrealm-spells.inc")
    anchor = "} ward_drops[] = {"
    drops = "".join(f'\n    {{ {boss}, 16, "{name}", {i} }},'
                    for i, (name, _, boss, _) in enumerate(SPELLS, 68))
    change("hd_elemental_loot.inc", anchor, anchor + drops)
    change("hd_elemental_loot.inc", "roll > 15", "roll > 20")
    change("hd_elemental_loot.inc", "scroll->magicrealm = entry->realm;",
           "scroll->magicrealm = power >= 68 ? VOID_REALM : entry->realm;")


def stage(world, output, predecessor):
    if output.exists() or world in output.parents:
        raise RuntimeError("Use a fresh candidate directory outside the live world.")
    snapshot = verify_world(world, predecessor)
    before = fingerprint(world)
    new = HELP - {"help/spellfile"}
    if {path for path, digest in before.items() if digest is None} != new:
        raise RuntimeError("A Void release path differs from its expected baseline.")
    transform(snapshot)
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    (output / "help").mkdir(mode=0o700)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    catalog = party.support.regular(world / "help/spellfile")
    (output / "help/spellfile").write_bytes(catalog.rstrip() + b"\nVoid realm: harm, drain-mana, drain-soul\n")
    for i, (name, cost, boss, detail) in enumerate(SPELLS, 67):
        (output / f"help/spell.{i}").write_text(
            f"{name}\nMP cost: {cost}\nSyntax: cast {name} <monster>\n{detail}\n"
            f"Void realm. Cast on XP-bearing monsters to train. Check spells for proficiency.\n"
            f"Study the rare scroll from {elemental.SPELLS[boss][5]}. Magic resistance applies.\n")
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    binary = party.support.regular(output / BINARY)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in sources.FORBIDDEN_MARKERS) or
            party.symbols(output / BINARY) != party.symbols(world / BINARY) | SYMBOLS):
        raise RuntimeError("Unexpected executable format or symbols in the voidrealm candidate.")
    verify_world(world, predecessor)
    if before != fingerprint(world):
        raise RuntimeError("Live files changed during staging.")
    manifest = {"baseline": before, "candidate": fingerprint(output), "rooms": {},
                "candidate_source_inputs": sources.source_hashes(snapshot), "voidrealm": True}
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print("PRIVATE VOID_REALM CANDIDATE", party.support.digest(raw), flush=True)


def activate(output, receipt, helpers, predecessor):
    raw = party.support.regular(output / "manifest.json")
    manifest = json.loads(raw)
    checksum = party.support.digest(raw)
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    if (manifest.get("voidrealm") is not True or replay.get("status") != "passed" or
            replay.get("manifest") != checksum or replay.get("binary") != manifest["candidate"][BINARY] or
            len(replay["checks"]) != len(CHECKS) or set(replay["checks"]) != CHECKS or
            sources.source_hashes(sources.snapshot_source(output)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("The candidate differs from the tested voidrealm replay.")

    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=predecessor["candidate"][BINARY],
                   journal="voidrealm", allow_existing_clans=True,
                   verify_world=lambda world: verify_world(world, predecessor))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("healing_manifest", type=Path)
    parser.add_argument("--apply", nargs=2, type=Path, metavar=("REPLAY_RECEIPT", "REVIEWED_HELPERS"))
    args = parser.parse_args()
    raw = party.support.regular(args.healing_manifest)
    if party.support.digest(raw) != BASELINE:
        parser.error("Supply the verified live Room Heal manifest.")
    if args.apply:
        activate(args.output.resolve(strict=True), args.apply[0].resolve(strict=True), args.apply[1], json.loads(raw))
    else:
        stage(args.world.resolve(strict=True), args.output.resolve(), json.loads(raw))
