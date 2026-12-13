"""Display the HollowDeep character sheet and personal effects."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess

spec = importlib.util.spec_from_file_location("defense", Path(__file__).with_name("stage-voidwards.py"))
defense = importlib.util.module_from_spec(spec)
spec.loader.exec_module(defense)
void = defense.void
party, sources, BINARY = void.party, void.sources, void.BINARY
BASELINE = "a686b2775372bce0df152c95af2737399c36c12e06133e2d0d9181b55dc2f9e1"
HELP = defense.HELP | {"help/spell.63"}
TARGETS = {BINARY, "src_3.00/command4.c", "src_3.00/global.c", "help/help.248", *HELP}
CHECKS = defense.CHECKS | {"five Mirror Images", "personal spell effects and sheet"}


def transform(snapshot):
    def include(name):
        return Path(__file__).with_name(name + ".inc").read_text()
    g = snapshot["global.c"].decode("latin-1")
    anchor = '{ "artifact", 247, hd_artifact },'
    g = party.replace(g, anchor, anchor + '\n    { "effect", 248, hd_effect },\n    { "effects", 248, hd_effect },')
    g = party.replace(g, "#define MIGNORE", "extern int hd_effect();\n#define MIGNORE")
    snapshot["global.c"] = g.encode("latin-1")
    c = snapshot["command4.c"].decode("latin-1")
    anchor = "int info(ply_ptr, cmnd)"
    c = party.replace(c, anchor, include("sheet-helpers") + "\n" + anchor)
    anchor = r'print(fd, "\n%s the %s:\n\n", ply_ptr->name, title_ply(ply_ptr));'
    c = party.replace(c, anchor, r"""hd_sheet_section(fd, "HOLLOWDEEP  /  CHARACTER RECORD");
    ANSI(fd, YELLOW);
    print(fd, "  %s the %s:\n", ply_ptr->name, title_ply(ply_ptr));
    ANSI(fd, WHITE);""")
    start = c.rindex("print(fd,", c.index("int info("), c.index("Hit Points: %-4d", c.index("int info(")))
    end = c.index("F_SET(ply_ptr, PREADI);", start)
    if "ward_until[6+k]" not in c[start:end]:
        raise RuntimeError("Unexpected info body")
    c = c[:start] + include("sheet-body") + c[end:]
    # Use the registry-aware spellbook so staff and learned spells agree.
    start = c.index(r'strcpy(str, "\nSpells known: ");')
    end = c.index("F_CLR(Ply[fd].ply, PREADI);", start)
    c = c[:start] + """
    {
        extern int spells(creature *, cmd *);
        cmd book;
        memset(&book, 0, sizeof book);
        book.num = 1;
        hd_sheet_section(fd, "Spellbook");
        spells(ply_ptr, &book);
    }
    """ + c[end:]
    c = c.replace('print(fd, "Str: ', 'hd_sheet_section(fd, "Attributes");\n    print(fd, "  Str: ')
    for key in ("Int:", "Level:", "Class:", "Time played:"):
        c = c.replace('print(fd, "' + key, 'print(fd, "  ' + key, 1)
    snapshot["command4.c"] = (c + "\n" + include("effect-command")).encode("latin-1")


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
    for name in HELP:
        (output / name).write_bytes(party.support.regular(world / name))
    for number in (74, 75, 76):
        page = output / f"help/spell.{number}"
        page.write_text(party.replace(page.read_text(), "Check info.", "Check effect."))
    if before["help/help.248"] is not None:
        raise RuntimeError("Effect help page already exists")
    (output / "help/help.248").write_text("EFFECT  (alias: effects)\nShow your active spells, ward timers and remaining Mirror Images.\nUse info for your character record.\n")
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    binary = party.support.regular(output / BINARY)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in sources.FORBIDDEN_MARKERS) or
            party.symbols(output / BINARY) != party.symbols(world / BINARY) | {"hd_effect"}):
        raise RuntimeError("Unexpected native candidate")
    void.verify_world(world, predecessor)
    if before != fingerprint(world):
        raise RuntimeError("Live files changed during staging")
    manifest = {"baseline": before, "candidate": fingerprint(output), "rooms": {},
                "candidate_source_inputs": sources.source_hashes(snapshot),
                "voidrealm": True, "staff_titles": True, "void2": True, "voidwards": True, "mirror5": True, "sheet": True}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


def activate(output, receipt, helpers, predecessor):
    raw = party.support.regular(output / "manifest.json")
    manifest = json.loads(raw)
    checksum = party.support.digest(raw)
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    if (manifest.get("sheet") is not True or replay.get("status") != "passed" or
            replay.get("manifest") != checksum or replay.get("binary") != manifest["candidate"][BINARY] or
            len(replay["checks"]) != len(CHECKS) or set(replay["checks"]) != CHECKS or
            sources.source_hashes(sources.snapshot_source(output)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("Replay does not match the character sheet build")
    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=predecessor["candidate"][BINARY],
                   journal="sheet", allow_existing_clans=True,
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
        parser.error("Supply the verified live Mirror Images manifest")
    if args.apply:
        activate(args.output.resolve(strict=True), args.apply[0].resolve(strict=True), args.apply[1], json.loads(raw))
    else:
        stage(args.world.resolve(strict=True), args.output.resolve(), json.loads(raw))
