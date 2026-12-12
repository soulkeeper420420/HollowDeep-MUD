"""Native defensive spell release against Elemental Mastery."""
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
BASELINE = "c24d0071c4a6f21cc56fcd6c0f5bfbc92175bc35ae5b3b2aef7a1d0fdcd1fc5a"
# name, cost, duration, boss index, first successful loot roll, effect
SPELLS = (
    ("resist-earth", 15, 120, 2, 6, "Reduce incoming monster earth spell damage by one third."),
    ("resist-shock", 15, 120, 3, 6, "Reduce incoming monster wind spell damage by one third."),
    ("fireshield", 25, 60, 0, 6, "Return up to 8 damage per monster melee hit."),
    ("mirror-images", 30, 60, 1, 6, "Two images each absorb one monster melee hit."),
    ("reflect-magic", 35, 60, 3, 11, "Reflect one damaging elemental monster spell."),
    ("remove-silence", 12, 0, 1, 11, "Restore the voice of a silenced player in your room."),
)
HELP = {"help/spellfile", *(f"help/spell.{i}" for i in range(60, 66))}
FILES = ("global.c", "magic1.c", "combat.c", "creature.c", "mstruct.h", "hd_elemental_loot.inc")
TARGETS = {BINARY, *HELP, *(f"src_3.00/{name}" for name in FILES)}
CHECKS = {"six ward scrolls learned", "ward costs and duplicate protection", "wards learned after restart"}
SYMBOLS = {"hd_ward_melee", "hd_clear_wards", *(f"hd_{row[0].replace('-', '_')}" for row in SPELLS)}
verify_world = elemental.verify_world


def fingerprint(world):
    return {path: party.hash_at(world, path) for path in sorted(TARGETS)}


def transform(snapshot):
    def change(file, anchor, replacement):
        snapshot[file] = party.replace(snapshot[file].decode("latin-1"), anchor, replacement).encode("latin-1")

    change("mstruct.h", "} extra;", "    long ward_until[5];\n    int images;\n} extra;")
    entries, functions, table, loot = [], [], [], []
    for i, (name, cost, duration, boss, roll, _) in enumerate(SPELLS):
        fn = "hd_" + name.replace("-", "_")
        entries.append(f'    {{ "{name}", {60+i}, {fn} }},')
        functions.append(f"int {fn}(creature *p, cmd *c, int how)\n{{\n    return ward_cast(p, c, how, {i});\n}}")
        table.append(f'    {{ "{name}", {cost}, {duration} }},')
        loot.append(f'    {{ {boss}, {roll}, "{name}", {61+i} }},')
    anchor = '\t{ "@", -1,0 }'
    change("global.c", anchor, "\n".join(entries) + "\n" + anchor)
    change("global.c", "#define MIGNORE", "extern int " + ", ".join(
        f"hd_{row[0].replace('-', '_')}(creature *, cmd *, int)" for row in SPELLS) + ";\n#define MIGNORE")
    source = ('#include "hollowdeep_artifact.h"\n#include <string.h>\n#include <time.h>\n'
              'static const struct { const char *name; int cost, duration; } ward_table[] = {\n'
              + "\n".join(table) + "\n};\n" + (ROOT / "deploy/wards.inc").read_text()
              + "\n".join(functions) + "\n")
    change("magic1.c", "int cast(ply_ptr, cmnd)", source + "\nint cast(ply_ptr, cmnd)")
    anchor = "        m = MIN(crt_ptr->hpcur, dmg);"
    change("magic1.c", anchor, "        dmg = ward_magic(ply_ptr, crt_ptr, osp->realm, dmg);\n" + anchor)
    change("combat.c", "int update_combat(crt_ptr)", "extern int hd_ward_melee(creature *, creature *, int);\n\nint update_combat(crt_ptr)")
    change("combat.c", "        n = mdice(crt_ptr);", """      {
        n = hd_ward_melee(crt_ptr, att_ptr, mdice(crt_ptr));
        if (n <= 0) {
            ANSI(fd, WHITE);
            return 0;
        }
      }""")
    change("creature.c", """        if (att_ptr->type == MONSTER && !F_ISSET(att_ptr, MDMFOL))
            n = hd_artifact_monster_hit(atd_ptr, n);
        if (n <= 0) return 0;
""", "")
    change("creature.c", "        hd_game_log_event(crt_ptr, HD_GAME_DEATH);",
           "        extern void hd_clear_wards(creature *);\n        hd_clear_wards(crt_ptr);\n        hd_game_log_event(crt_ptr, HD_GAME_DEATH);")
    anchor = "static int hd_elemental_scroll("
    change("hd_elemental_loot.inc", anchor,
           "static const struct { int boss, first; const char *name; int power; } ward_drops[] = {\n"
           + "\n".join(loot) + "\n};\n\n" + anchor)
    change("hd_elemental_loot.inc", "    const struct hd_elemental_boss *entry;",
           "    const struct hd_elemental_boss *entry;\n    const char *name;\n    int power;\n    unsigned int i;")
    change("hd_elemental_loot.inc", "roll > 5", "roll > 15")
    change("hd_elemental_loot.inc", "    entry = &hd_elemental_bosses[kind];", """    entry = &hd_elemental_bosses[kind];
    name = entry->spell;
    power = entry->spell_id + 1;
    if (roll > 5) {
        for (i = 0; i < sizeof ward_drops / sizeof ward_drops[0]; i++) {
            if (ward_drops[i].boss == kind && roll >= ward_drops[i].first && roll < ward_drops[i].first + 5)
                break;
        }
        if (i == sizeof ward_drops / sizeof ward_drops[0]) return 0;
        name = ward_drops[i].name;
        power = ward_drops[i].power;
    }""")
    for line in ('"scroll of %s", entry->spell);', '"A rare scroll inscribed with %s.", entry->spell);',
                 'strcpy(scroll->key[0], entry->spell);'):
        change("hd_elemental_loot.inc", line, line.replace("entry->spell", "name"))
    change("hd_elemental_loot.inc", "scroll->magicpower = entry->spell_id + 1;", "scroll->magicpower = power;")


def stage(world, output, predecessor):
    if output.exists() or world in output.parents:
        raise RuntimeError("Use a fresh candidate directory outside the live world.")
    snapshot = verify_world(world, predecessor)
    before = fingerprint(world)
    new = HELP - {"help/spellfile"}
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
    (output / "help/spellfile").write_bytes(catalog.rstrip() + b"\n\nDefensive spells:\n"
                                          + "  ".join(row[0] for row in SPELLS).encode() + b"\n")
    for i, (name, cost, duration, boss, _, description) in enumerate(SPELLS, 60):
        target = " <player>" if not duration else ""
        detail = f"Duration: {duration} seconds. Ends on death or disconnect." if duration else ""
        (output / f"help/spell.{i}").write_text(
            f"{name.title()}\n{description}\nMP cost: {cost}\nSyntax: cast {name}{target}\n"
            f"{detail}\nRare scroll from {elemental.SPELLS[boss][5]}. Use study {name}.\n")
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    binary = party.support.regular(output / BINARY)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in sources.FORBIDDEN_MARKERS) or
            party.symbols(output / BINARY) != party.symbols(world / BINARY) | SYMBOLS):
        raise RuntimeError("Unexpected executable format or symbols in the elemental candidate.")
    verify_world(world, predecessor)
    if before != fingerprint(world):
        raise RuntimeError("Live files changed during staging.")
    manifest = {"baseline": before, "candidate": fingerprint(output), "rooms": {},
                "candidate_source_inputs": sources.source_hashes(snapshot), "wards": True}
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print("PRIVATE WARDS CANDIDATE", party.support.digest(raw), flush=True)


def activate(output, receipt, helpers, predecessor):
    raw = party.support.regular(output / "manifest.json")
    manifest = json.loads(raw)
    checksum = party.support.digest(raw)
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    if (manifest.get("wards") is not True or replay.get("status") != "passed" or
            replay.get("manifest") != checksum or replay.get("binary") != manifest["candidate"][BINARY] or
            len(replay["checks"]) != len(CHECKS) or set(replay["checks"]) != CHECKS or
            sources.source_hashes(sources.snapshot_source(output)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("The candidate differs from the tested elemental scroll replay.")

    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=predecessor["candidate"][BINARY],
                   journal="wards", allow_existing_clans=True,
                   verify_world=lambda world: verify_world(world, predecessor))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("elemental_manifest", type=Path)
    parser.add_argument("--apply", nargs=2, type=Path, metavar=("REPLAY_RECEIPT", "REVIEWED_HELPERS"))
    args = parser.parse_args()
    raw = party.support.regular(args.elemental_manifest)
    if party.support.digest(raw) != BASELINE:
        parser.error("Supply the verified live Elemental Mastery manifest.")
    if args.apply:
        activate(args.output.resolve(strict=True), args.apply[0].resolve(strict=True), args.apply[1], json.loads(raw))
    else:
        stage(args.world.resolve(strict=True), args.output.resolve(), json.loads(raw))
