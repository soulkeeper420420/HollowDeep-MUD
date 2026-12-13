#!/usr/bin/env python3
"""Stage independent bonus timers and the role-filtered DM grid."""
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
BASELINE = "74402875707ae0b121d2178581201a31c9845ae5d4896602bab1c7d978530e95"
MODULES = ("global.c", "update.c", "hollowdeep_help.c", "hollowdeep_bonus.c", "hollowdeep_bonus.h")
HELP = {"help/help.94", "help/help.95"}
TARGETS = {BINARY, *HELP, *(f"src_3.00/{name}" for name in MODULES)}


def fingerprint(world):
    return {path: party.hash_at(world, path) for path in sorted(TARGETS)}


def verify_world(world, baseline):
    snapshot = sources.snapshot_source(world)
    if (sources.source_hashes(snapshot) != baseline["candidate_source_inputs"] or
            party.hash_at(world, BINARY) != baseline["candidate"][BINARY]):
        raise RuntimeError("The live sources differ from the verified journal release.")
    return snapshot


def stage(world, output, baseline):
    if output.exists() or world in output.parents:
        raise RuntimeError("Use a fresh candidate directory outside the live world.")
    snapshot = verify_world(world, baseline)
    before = fingerprint(world)
    if any(value is None for value in before.values()):
        raise RuntimeError("A native staff update target is missing.")
    extensions = ROOT / "engine/extensions"
    # Preserve native-only classes, command aliases and role gates.
    for module in ("hollowdeep_bonus.c", "hollowdeep_bonus.h"):
        snapshot[module] = party.support.regular(extensions / module)
    native = snapshot["hollowdeep_help.c"].decode("latin-1")
    help_code = (extensions / "hollowdeep_help.c").read_text()
    def fragment(start, end):
        a = help_code.index(start)
        return help_code[a:help_code.index(end, a)]
    anchor = "    if (!player || player->type != PLAYER || player->class < CARETAKER) return 0;"
    native = party.replace(native, anchor, fragment("    if (!player || player->type != PLAYER)", "    switch (number)").rstrip())
    for start, end in (
        ("    if (mode == 2 && page == 0)", "    pages = (total"),
        ("    if (count == 1 && !strcmp(token[0],", '    if (count >= 2 && !strcmp(token[1], "native"))'),
        ('        print(player->fd, "*expbonus', '        print(player->fd, "Your event limits:'),
        ('    if (player->class >= CARETAKER || rank >= 1) catalog', '    if (rank == 0 && build == 0'),
    ):
        native = party.replace(native, end, fragment(start, end) + end)
    native = party.replace(native, 'if (count > 3 || (count == 3 && !(page = page_number(token[2])))) goto usage;\n        catalog(player, 2, NULL, page);',
                           'if (count > 3 || (count == 3 && !(page = page_number(token[2])))) goto usage;\n        catalog(player, 2, NULL, count == 2 ? 0 : page);')
    snapshot["hollowdeep_help.c"] = native.encode("latin-1")
    table = snapshot["global.c"].decode("latin-1")
    anchor = '{ "hbonus", 94, hbonus },'
    additions = '\n'.join(['    { "*expbonus", 94, hbonus },', '    { "*goldbonus", 94, hbonus },',
                            '    { "*dmcommands", 95, dmcommands },'])
    snapshot["global.c"] = party.replace(table, anchor, anchor + "\n" + additions).encode("latin-1")
    update = snapshot["update.c"].decode("latin-1")
    snapshot["update.c"] = ("extern void hd_bonus_tick(void);\n" + party.replace(
        update, "last_update = t;", "last_update = t;\n    hd_bonus_tick();")).encode("latin-1")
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
    binary = party.support.regular(output / BINARY)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in expeditions.identify.homes.reader.FORBIDDEN_MARKERS) or
            party.symbols(output / BINARY) != party.symbols(world / BINARY) | {"hd_bonus_tick"}):
        raise RuntimeError("Unexpected executable format or symbols in the staff update.")
    verify_world(world, baseline)
    if before != fingerprint(world):
        raise RuntimeError("Live inputs changed during staging.")
    manifest = {"baseline": before, "candidate": fingerprint(output), "rooms": {},
                "candidate_source_inputs": sources.source_hashes(snapshot), "staff_events": True, "bonus_banners": True}
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print("PRIVATE BONUS BANNERS CANDIDATE", party.support.digest(raw), flush=True)


def activate(output, receipt, helpers, baseline):
    raw = party.support.regular(output / "manifest.json")
    manifest = json.loads(raw)
    checksum = party.support.digest(raw)
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    checks = expeditions.STAFF_EVENT_CHECKS | {"DM grid and simultaneous bonus banners", "last minute and expiration"}
    if (manifest.get("staff_events") is not True or replay.get("status") != "passed" or
            replay.get("manifest") != checksum or replay.get("binary") != manifest["candidate"][BINARY] or
            len(replay["checks"]) != len(checks) or set(replay["checks"]) != checks or
            sources.source_hashes(sources.snapshot_source(output)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("The candidate differs from the tested staff event replay.")
    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=baseline["candidate"][BINARY],
                   journal="bonus-banners", allow_existing_clans=True,
                   verify_world=lambda world: verify_world(world, baseline))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("journal_manifest", type=Path)
    parser.add_argument("--apply", nargs=2, type=Path, metavar=("REPLAY_RECEIPT", "REVIEWED_HELPERS"))
    args = parser.parse_args()
    raw = party.support.regular(args.journal_manifest)
    if party.support.digest(raw) != BASELINE:
        parser.error("Supply the verified live journal manifest.")
    baseline = json.loads(raw)
    if args.apply:
        receipt, helpers = args.apply
        activate(args.output.resolve(strict=True), receipt.resolve(strict=True), helpers, baseline)
    else:
        stage(args.world.resolve(strict=True), args.output.resolve(), baseline)
