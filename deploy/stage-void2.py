"""Stage the second Void scroll tier on the staff title baseline."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess

spec = importlib.util.spec_from_file_location("void", Path(__file__).with_name("stage-voidrealm.py"))
void = importlib.util.module_from_spec(spec)
spec.loader.exec_module(void)
party, sources, BINARY = void.party, void.sources, void.BINARY
BASELINE = "35bf7fe9236d7241d55e613f3a78affefa7cbab1dc0bdd92cd96cf0df4943d80"
HELP = void.HELP | {f"help/spell.{i}" for i in range(70, 74)}
TARGETS = {BINARY, *HELP, *("src_3.00/" + name for name in ("global.c", "magic1.c", "update.c", "hd_elemental_loot.inc"))}
CHECKS = void.CHECKS | {"staff titles and normal class fallback", "second Void scroll tier"}


SPELLS = (("shadowbolt", 12, 2, "Deals 2d6 + 10 damage plus a Void bonus."),
          ("mindflare", 18, 3, "Deals 3d6 + 13 damage plus a Void bonus. Has a 35-60% chance to interrupt the next monster spell within 8 seconds."),
          ("voidburn", 28, 0, "Deals 2d6 + 9 damage plus a Void bonus, then burns three times at two-second intervals. Stay in combat. Recasting refreshes the burn."),
          ("annihilate", 32, 1, "Deals 6d6 + 34 damage plus a Void bonus."))


def transform(snapshot):
    def change(file, anchor, replacement):
        snapshot[file] = party.replace(snapshot[file].decode("latin-1"), anchor, replacement).encode("latin-1")

    anchor = "extern int hd_harm(), hd_drain_mana(), hd_drain_soul();"
    change("global.c", anchor, anchor + "\nextern int hd_shadowbolt(), hd_mindflare(), hd_voidburn(), hd_annihilate();")
    anchor = '\t{ "@", -1,0 }'
    change("global.c", anchor, "".join(f'    {{ "{name}", {i}, hd_{name} }},\n'
        for i, (name, *_) in enumerate(SPELLS, 70)) + anchor)
    anchor = "} ward_drops[] = {"
    change("hd_elemental_loot.inc", anchor, anchor + "".join(
        f'\n    {{ {boss}, 21, "{name}", {i} }},' for i, (name, cost, boss, detail) in enumerate(SPELLS, 71)))
    change("hd_elemental_loot.inc", "roll > 20", "roll > 25")
    change("magic1.c", "{24, 8, 22}", "{24, 8, 22, 12, 18, 28, 32}")
    change("magic1.c", '{"harm", "drain-mana", "drain-soul"}',
           '{"harm", "drain-mana", "drain-soul", "shadowbolt", "mindflare", "voidburn", "annihilate"}')
    anchor = "else damage = dice(3, 6, 15 + rank / 6);"
    change("magic1.c", anchor, """else if (kind == 3) damage = dice(2, 6, 10 + rank / 8);
    else if (kind == 4) damage = dice(3, 6, 13 + rank / 6);
    else if (kind == 5) damage = dice(2, 6, 9 + rank / 8);
    else if (kind == 6) damage = dice(6, 6, 34 + rank / 3);
    """ + anchor)
    anchor = r'print(p->fd, "Your %s hits %m for %d damage.\n", names[kind], m, damage);'
    change("magic1.c", anchor, r"""if (kind >= 3) { ANSI(p->fd, MAGENTA); }
    """ + anchor + r"""
    if (kind >= 3) { ANSI(p->fd, WHITE); }
    if (kind == 4 && damage > 0 && m->hpcur > 0 && F_ISSET(m, MMAGIC) &&
        mrand(1, 100) <= 35 + rank / 4) {
        m->lasttime[44].ltime = time(0);
        m->lasttime[44].interval = 8;
        print(p->fd, "Mindflare disrupts %m's concentration.\n", m);
    }
    if (kind == 5 && damage > 0 && m->hpcur > 0 && strlen(p->name) < 3 * sizeof(lasttime)) {
        memset(&m->lasttime[40], 0, 4 * sizeof(lasttime));
        memcpy(&m->lasttime[40], p->name, strlen(p->name) + 1);
        m->lasttime[43].interval = 3;
        m->lasttime[43].ltime = time(0) + 2;
        m->lasttime[43].misc = MAX(1, damage / 2);
    }""")
    for i, (name, *_) in enumerate(SPELLS, 3):
        snapshot["magic1.c"] += f"\nint hd_{name}(creature *p, cmd *c, int how) {{ return voidrealm_attack(p, c, how, {i}); }}\n".encode()
    anchor = "void update_active(t)"
    change("update.c", anchor, Path(__file__).with_name("voidburn.inc").read_text() + "\n" + anchor)
    anchor = "i = LT(crt_ptr, LT_ATTCK);"
    change("update.c", anchor, """if (voidburn_tick(crt_ptr, t)) {
            cp = first_active;
            continue;
        }
        """ + anchor)
    anchor = "int known[10], knowctr = 0;"
    change("update.c", anchor, anchor + r"""
    if (crt_ptr->type == MONSTER && crt_ptr->lasttime[44].interval == 8 &&
        time(0) <= LT(crt_ptr, 44)) {
        memset(&crt_ptr->lasttime[44], 0, sizeof(lasttime));
        if (att_ptr->type == PLAYER && att_ptr->fd >= 0)
            print(att_ptr->fd, "Mindflare interrupts %m's spell.\n", crt_ptr);
        return 1;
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
    for name in void.HELP:
        (output / name).write_bytes(party.support.regular(world / name))
    if any(before[key] is not None for key in HELP - void.HELP):
        raise RuntimeError("Unexpected existing spell help")
    with (output / "help/spellfile").open("ab") as catalog:
        catalog.write(b"Void realm: shadowbolt, mindflare, voidburn, annihilate\n")
    for i, (name, cost, boss, detail) in enumerate(SPELLS, 70):
        (output / f"help/spell.{i}").write_text(
            f"{name}\nMP cost: {cost}\nSyntax: cast {name} <monster>\n{detail}\n"
            f"Void realm. Study the rare scroll from {void.elemental.SPELLS[boss][5]}. Magic resistance applies.\n")
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    binary = party.support.regular(output / BINARY)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in sources.FORBIDDEN_MARKERS) or
            party.symbols(output / BINARY) != party.symbols(world / BINARY) | {"hd_" + row[0] for row in SPELLS}):
        raise RuntimeError("Unexpected native candidate")
    void.verify_world(world, predecessor)
    if before != fingerprint(world):
        raise RuntimeError("Live files changed during staging")
    manifest = {"baseline": before, "candidate": fingerprint(output), "rooms": {},
                "candidate_source_inputs": sources.source_hashes(snapshot),
                "voidrealm": True, "staff_titles": True, "void2": True}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


def activate(output, receipt, helpers, predecessor):
    raw = party.support.regular(output / "manifest.json")
    manifest = json.loads(raw)
    checksum = party.support.digest(raw)
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    if (manifest.get("void2") is not True or replay.get("status") != "passed" or
            replay.get("manifest") != checksum or replay.get("binary") != manifest["candidate"][BINARY] or
            len(replay["checks"]) != len(CHECKS) or set(replay["checks"]) != CHECKS or
            sources.source_hashes(sources.snapshot_source(output)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("Replay does not match the Void tier build")
    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=predecessor["candidate"][BINARY],
                   journal="void2", allow_existing_clans=True,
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
        parser.error("Supply the verified live staff title manifest")
    if args.apply:
        activate(args.output.resolve(strict=True), args.apply[0].resolve(strict=True), args.apply[1], json.loads(raw))
    else:
        stage(args.world.resolve(strict=True), args.output.resolve(), json.loads(raw))
