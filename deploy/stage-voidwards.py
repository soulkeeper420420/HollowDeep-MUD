"""Stage the defensive Void spells on the Void tier two baseline."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess

spec = importlib.util.spec_from_file_location("void", Path(__file__).with_name("stage-voidrealm.py"))
void = importlib.util.module_from_spec(spec)
spec.loader.exec_module(void)
party, sources, BINARY = void.party, void.sources, void.BINARY
BASELINE = "5eec3bd520623c01ff43f506ca13b9b91507f64fd77245f842d2cfca3d0177f3"
PREVIOUS = void.HELP | {f"help/spell.{i}" for i in range(70, 74)}
HELP = PREVIOUS | {f"help/spell.{i}" for i in range(74, 77)}
TARGETS = {BINARY, *HELP, *("src_3.00/" + name for name in ("global.c", "magic1.c", "mstruct.h", "command4.c", "combat.c", "magic7.c", "hd_elemental_loot.inc"))}
CHECKS = void.CHECKS | {"staff titles and normal class fallback", "second Void scroll tier", "Void defenses"}


SPELLS = (
    ("resist-void", 16, 1, "Halve monster energy drain XP loss and incoming Void spell damage for 120 seconds."),
    ("mana-shield", 22, 3, "Spend 1 MP per point absorbed, up to one third of ordinary monster melee and direct spell damage for 60 seconds."),
    ("shadowcloak", 20, 2, "Gain a 20% chance to evade ordinary monster melee attacks for 60 seconds."),
)


def transform(snapshot):
    def change(file, anchor, replacement):
        snapshot[file] = party.replace(snapshot[file].decode("latin-1"), anchor, replacement).encode("latin-1")

    change("mstruct.h", "long ward_until[5];", "long ward_until[9];")
    anchor = "extern int hd_harm(), hd_drain_mana(), hd_drain_soul();"
    change("global.c", anchor, anchor + "\nextern int hd_resist_void(), hd_mana_shield(), hd_shadowcloak();")
    anchor = '\t{ "@", -1,0 }'
    change("global.c", anchor, "".join(f'    {{ "{name}", {i}, hd_{name.replace("-", "_")} }},\n'
        for i, (name, *_) in enumerate(SPELLS, 74)) + anchor)
    anchor = "} ward_drops[] = {"
    change("hd_elemental_loot.inc", anchor, anchor + "".join(
        f'\n    {{ {boss}, 26, "{name}", {i} }},' for i, (name, cost, boss, detail) in enumerate(SPELLS, 75)))
    change("hd_elemental_loot.inc", "roll > 25", "roll > 30")
    anchor = '{ "remove-silence", 12, 0 },'
    change("magic1.c", anchor, anchor + "".join(
        f'\n    {{ "{name}", {cost}, {120 if i == 0 else 60} }},' for i, (name, cost, *_) in enumerate(SPELLS)))
    change("magic1.c", "HD_CAN_CAST(p, 60 + index)", "HD_CAN_CAST(p, (index >= 6 ? 68 : 60) + index)")
    change("magic1.c", "state->ward_until[index] = now + ward_table[index].duration;",
           """int duration = ward_table[index].duration;
        if (index >= 6 && how == CAST) duration += MIN(100, mprofic(p, VOID_REALM)) / 5;
        state->ward_until[index] = now + duration;""")
    change("magic1.c", "ward_table[index].duration);", "duration);")
    for i, (name, *_) in enumerate(SPELLS, 6):
        ident = name.replace("-", "_")
        snapshot["magic1.c"] += f"\nint hd_{ident}(creature *p, cmd *c, int how) {{ return ward_cast(p, c, how, {i}); }}\n".encode()
    anchor = "int hd_ward_melee(creature *monster, creature *p, int damage)"
    change("magic1.c", anchor, r"""
int hd_void_drain(creature *monster, creature *p, int loss)
{
    extra *state = ward_state(p);
    if (state && loss > 0 && monster && monster->type == MONSTER &&
        !F_ISSET(monster, MDMFOL) && state->ward_until[6] > time(NULL)) {
        print(p->fd, "Resist Void blunts the energy drain.\n");
        return loss / 2;
    }
    return loss;
}

static int shield_cost(creature *p, extra *state, long now, int damage)
{
    int spent;
    if (state->ward_until[7] <= now || p->mpcur < 1 || damage < 3) return damage;
    spent = MIN(p->mpcur, damage / 3);
    p->mpcur -= spent;
    print(p->fd, "Mana Shield absorbs %d damage for %d MP.\n", spent, spent);
    return damage - spent;
}

""" + anchor)
    anchor = "damage = hd_artifact_monster_hit(p, damage);"
    change("magic1.c", anchor, r"""if (state->ward_until[8] > now && mrand(1, 100) <= 20) {
        print(p->fd, "Shadowcloak lets you slip past the blow.\n");
        return 0;
    }
    """ + anchor + "\n    damage = shield_cost(p, state, now, damage);")
    change("magic1.c", "return damage - damage / 3;\n    }\n    return damage;",
           """damage -= damage / 3;
    }
    if (realm == VOID_REALM && state->ward_until[6] > now) damage /= 2;
    return shield_cost(p, state, now, damage);""")
    for file, anchor, line in (
        ("combat.c", "n = MAX(0,MIN(n,vic_ptr->experience));", "n = hd_void_drain(crt_ptr, vic_ptr, n);"),
        ("magic7.c", "loss = MIN(loss, crt_ptr->experience);", "loss = hd_void_drain(ply_ptr, crt_ptr, loss);")):
        change(file, anchor, anchor + "\n        { extern int hd_void_drain(creature *, creature *, int); " + line + " }")
    anchor = r'print(fd, "Void: %d%%\n", mprofic(ply_ptr, VOID_REALM));'
    change("command4.c", anchor, anchor + r"""
    if (fd >= 0 && fd < PMAX && Ply[fd].ply == ply_ptr && Ply[fd].extr) {
        static const char *names[] = {"resist-void", "mana-shield", "shadowcloak"};
        long now = time(NULL);
        int k;
        for (k = 0; k < 3; k++) {
            long left = Ply[fd].extr->ward_until[6+k] - now;
            if (left > 0) print(fd, "  %s: %ld seconds remaining\n", names[k], left);
        }
    }""")


def fingerprint(root):
    return {key: party.hash_at(root, key) for key in sorted(TARGETS)}


def stage(world, output, predecessor):
    if output.exists() or world in output.parents:
        raise RuntimeError("Use a fresh private output directory")
    snapshot = void.verify_world(world, predecessor)
    before = fingerprint(world)
    transform(snapshot)
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    (output / "help").mkdir(mode=0o700)
    for name in PREVIOUS:
        (output / name).write_bytes(party.support.regular(world / name))
    if any(before[key] is not None for key in HELP - PREVIOUS):
        raise RuntimeError("Unexpected existing spell help")
    with (output / "help/spellfile").open("ab") as catalog:
        catalog.write(b"Void realm: resist-void, mana-shield, shadowcloak\n")
    for i, (name, cost, boss, detail) in enumerate(SPELLS, 74):
        (output / f"help/spell.{i}").write_text(
            f"{name}\nMP cost: {cost}\nSyntax: cast {name}\n{detail}\n"
            f"Void realm. Study the rare scroll from {void.elemental.SPELLS[boss][5]}. Void proficiency adds up to 20 seconds. Check info. Death and logout clear wards.\n")
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    binary = party.support.regular(output / BINARY)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in sources.FORBIDDEN_MARKERS) or
            party.symbols(output / BINARY) != party.symbols(world / BINARY) | {"hd_void_drain"} | {"hd_" + row[0].replace("-", "_") for row in SPELLS}):
        raise RuntimeError("Unexpected native candidate")
    void.verify_world(world, predecessor)
    if before != fingerprint(world):
        raise RuntimeError("Live files changed during staging")
    manifest = {"baseline": before, "candidate": fingerprint(output), "rooms": {},
                "candidate_source_inputs": sources.source_hashes(snapshot),
                "voidrealm": True, "staff_titles": True, "void2": True, "voidwards": True}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


def activate(output, receipt, helpers, predecessor):
    raw = party.support.regular(output / "manifest.json")
    manifest = json.loads(raw)
    checksum = party.support.digest(raw)
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    if (manifest.get("voidwards") is not True or replay.get("status") != "passed" or
            replay.get("manifest") != checksum or replay.get("binary") != manifest["candidate"][BINARY] or
            len(replay["checks"]) != len(CHECKS) or set(replay["checks"]) != CHECKS or
            sources.source_hashes(sources.snapshot_source(output)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("Replay does not match the Void tier build")
    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=predecessor["candidate"][BINARY],
                   journal="voidwards", allow_existing_clans=True,
                   verify_world=lambda world: void.verify_world(world, predecessor))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("void_manifest", type=Path)
    parser.add_argument("--apply", nargs=2, type=Path)
    args = parser.parse_args()
    raw = party.support.regular(args.void_manifest)
    if party.support.digest(raw) != BASELINE:
        parser.error("Supply the verified live Void tier two manifest")
    if args.apply:
        activate(args.output.resolve(strict=True), args.apply[0].resolve(strict=True), args.apply[1], json.loads(raw))
    else:
        stage(args.world.resolve(strict=True), args.output.resolve(), json.loads(raw))
