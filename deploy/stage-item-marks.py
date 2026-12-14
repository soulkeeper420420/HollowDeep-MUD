#!/usr/bin/env python3
"""Stage per-copy item marks without changing the native object layout."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("expeditions", ROOT / "deploy/stage-clan-expeditions.py")
expeditions = importlib.util.module_from_spec(spec)
spec.loader.exec_module(expeditions)
party, sources, BINARY = expeditions.party, expeditions.previous, expeditions.BINARY
BASELINE = "c49f41d1543894dbb9b1f876fd386565c365013efbdbfe241cbaf3ce2b10de2c"
spec = importlib.util.spec_from_file_location("item_hooks", ROOT / "engine/item_hooks.py")
hooks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hooks)
MODULES = ("global.c", "hollowdeep_help.c", "hollowdeep_game.c", *hooks.MODULES)
HELP = {"help/help.245", "help/help.95"}
TARGETS = {BINARY, *HELP, *(f"src_3.00/{name}" for name in MODULES)}


def fingerprint(world):
    return {path: party.hash_at(world, path) for path in sorted(TARGETS)}


def verify_world(world, baseline):
    snapshot = sources.snapshot_source(world)
    if (sources.source_hashes(snapshot) != baseline["candidate_source_inputs"] or
            party.hash_at(world, BINARY) != baseline["candidate"][BINARY]):
        raise RuntimeError("The live sources differ from the verified flag atlas release.")
    return snapshot


def native_hooks(module, text):
    """The official flee handler gets its object types via the player store."""
    store = '#include "hd_player_store.h"'
    stock = '#include "mstruct.h"'
    if module != "command7.c" or stock in text:
        return hooks.patch(module, text)
    normalized = party.replace(text, store, stock)
    return party.replace(hooks.patch(module, normalized), stock, store)


def transform(snapshot):
    """Apply the same reviewed native edits during staging and verification."""
    snapshot = dict(snapshot)
    extensions = ROOT / "engine/extensions"
    header = (extensions / "hd_item_flags.h").read_text()
    def apply(name, transform):
        snapshot[name] = transform(snapshot[name].decode("latin-1")).encode("latin-1")
    for module in hooks.MODULES:
        apply(module, lambda text: party.replace(native_hooks(module, text), '#include "hd_item_flags.h"', header))
    def table(text):
        anchor = '{ "id", 245, hd_identify },'
        return party.replace(text, anchor, anchor + '\n    { "salvage", 245, hd_identify },\n    { "*itemflag", 245, hd_identify },')
    apply("global.c", table)
    def game(text):
        anchor = "int hd_identify(creature *player, cmd *command)"
        additions = (extensions / "hd_item_commands.inc").read_text()
        text = party.replace(text, anchor, "#include <stdlib.h>\n" + header + additions + anchor)
        anchor = "    if (command->num != 2"
        text = party.replace(text, anchor, '    if (!strcasecmp(command->str[0], "salvage") || !strcasecmp(command->str[0], "*itemflag"))\n        return hi_command(player,command);\n' + anchor)
        anchor = "    identify_flags(player, item, slot, color);"
        return party.replace(text, anchor, anchor + "\n    hi_describe(player,item);")
    apply("hollowdeep_game.c", game)
    def help_index(text):
        anchor = "    if (number == 94)"
        text = party.replace(text, anchor, "    if (number == HD_IDENTIFY_COMMAND) return player->class >= DM;\n" + anchor)
        start = text.index("/* Native names use the constants from mtype.h.")
        stop = text.index("int dmcommands(creature *player, cmd *command)", start)
        catalog = (extensions / "hd_flag_catalog.inc").read_text()
        catalog = party.replace(catalog, '#include "hd_flags.h"', (extensions / "hd_flags.h").read_text())
        catalog = party.replace(catalog, '#include "hd_item_flags.h"', header)
        return text[:start] + catalog + "\n" + text[stop:]
    apply("hollowdeep_help.c", help_index)
    return snapshot


def validate_binary(candidate, baseline):
    binary = party.support.regular(candidate)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in expeditions.identify.homes.reader.FORBIDDEN_MARKERS) or
            party.symbols(candidate) != party.symbols(baseline)):
        raise RuntimeError("Unexpected executable format or symbols in the item update.")


def stage(world, output, baseline):
    if output.exists() or world in output.parents:
        raise RuntimeError("Use a fresh candidate directory outside the live world.")
    snapshot = verify_world(world, baseline)
    before = fingerprint(world)
    if any(value is None for value in before.values()):
        raise RuntimeError("A native item update target is missing.")
    snapshot = transform(snapshot)
    extensions = ROOT / "engine/extensions"
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    for directory in (source, output / "help"):
        directory.mkdir(mode=0o700)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    for path in HELP:
        (output / path).write_bytes(party.support.regular(extensions / Path(path).name))
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    validate_binary(output / BINARY, world / BINARY)
    verify_world(world, baseline)
    if before != fingerprint(world):
        raise RuntimeError("Live inputs changed during staging.")
    manifest = {"baseline": before, "candidate": fingerprint(output), "rooms": {},
                "candidate_source_inputs": sources.source_hashes(snapshot), "item_marks": True}
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print("PRIVATE ITEM MARKS CANDIDATE", party.support.digest(raw), flush=True)


def activate(output, receipt, helpers, baseline):
    raw = party.support.regular(output / "manifest.json")
    manifest = json.loads(raw)
    checksum = party.support.digest(raw)
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    checks = {"binding and drop protection", "salvage and item permissions", "marks survive restart"}
    if (manifest.get("item_marks") is not True or replay.get("status") != "passed" or
            replay.get("manifest") != checksum or replay.get("binary") != manifest["candidate"][BINARY] or
            len(replay["checks"]) != len(checks) or set(replay["checks"]) != checks or
            sources.source_hashes(sources.snapshot_source(output)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("The candidate differs from the tested item replay.")
    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=baseline["candidate"][BINARY],
                   journal="item-marks", allow_existing_clans=True,
                   verify_world=lambda world: verify_world(world, baseline))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("atlas_manifest", type=Path)
    parser.add_argument("--apply", nargs=2, type=Path, metavar=("REPLAY_RECEIPT", "REVIEWED_HELPERS"))
    args = parser.parse_args()
    raw = party.support.regular(args.atlas_manifest)
    if party.support.digest(raw) != BASELINE:
        parser.error("Supply the verified live flag atlas manifest.")
    baseline = json.loads(raw)
    if args.apply:
        receipt, helpers = args.apply
        activate(args.output.resolve(strict=True), receipt.resolve(strict=True), helpers, baseline)
    else:
        stage(args.world.resolve(strict=True), args.output.resolve(), baseline)
