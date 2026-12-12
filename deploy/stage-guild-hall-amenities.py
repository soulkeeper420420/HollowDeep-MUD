#!/usr/bin/env python3
"""Build and activate guild amenities against the tested Wardens release."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("wardens", ROOT / "deploy/stage-oceancrest-wardens.py")
wardens = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wardens)
party, sources, BINARY = wardens.party, wardens.source_tools, wardens.BINARY
verified_manifest = "9a7af0c67fbeee8dd598c9bdf9f6b43df864b523753856d5240bd7b2be8e1797"
COPIED = ("hollowdeep_social.c", "hollowdeep_social.h", "hollowdeep_home.c", "hd_clan_sanctuary_store.inc")
TARGETS = {BINARY, wardens.HELP, *(f"src_3.00/{name}" for name in
           (*COPIED, "command8.c", "hd_player_store.c", "Makefile"))}
NEW_SYMBOLS = {"hd_clan_workshop", "hd_clan_repair_price", "hd_clan_sanctuary_restore", "hd_clan_sanctuary_reload"}


def live_snapshot(world, baseline):
    snapshot = sources.snapshot_source(world)
    if (sources.source_hashes(snapshot) != baseline["candidate_source_inputs"] or
            party.hash_at(world, BINARY) != baseline["candidate"][BINARY] or
            party.hash_at(world, wardens.HELP) != baseline["candidate"][wardens.HELP] or
            wardens.fingerprint(world, baseline["rooms"]) != baseline["rooms"]):
        raise RuntimeError("The live world differs from the tested Wardens baseline.")
    return snapshot


def stage(world, output, baseline):
    if output.exists() or world in output.parents:
        raise RuntimeError("Use a fresh candidate directory outside the live world.")
    snapshot = live_snapshot(world, baseline)
    before = wardens.fingerprint(world, TARGETS)
    extensions = ROOT / "engine/extensions"
    for name in COPIED:
        snapshot[name] = party.support.regular(extensions / name)
    if any(b"ffffffffffffffffffffffffffffff87" in data for name, data in snapshot.items()
           if name != "hollowdeep_social.h"):
        raise RuntimeError("The Sanctuary receipt ID is already in use.")

    def replace(name, old, new):
        snapshot[name] = party.replace(snapshot[name].decode("latin-1"), old, new).encode("latin-1")

    repair = snapshot["command8.c"].decode("latin-1")
    prefix, body = repair.split("int repair(ply_ptr, cmnd)", 1)
    prefix = party.replace(prefix, '#include "mstruct.h"', '#include "mstruct.h"\n#include "hollowdeep_social.h"')
    body = party.replace(body, "int\tfd, broke;", "int\tfd, broke, workshop;")
    body = party.replace(body, "if(!F_ISSET(rom_ptr, RREPAI)) {",
                         "workshop = hd_clan_workshop(ply_ptr);\n\tif(!workshop && !F_ISSET(rom_ptr, RREPAI)) {")
    body = party.replace(body, "cost = obj_ptr->value / 2;",
                         "cost = obj_ptr->value / 2;\n\tif(workshop) cost = hd_clan_repair_price(cost);")
    snapshot["command8.c"] = (prefix + "int repair(ply_ptr, cmnd)" + body).encode("latin-1")
    replace("hd_player_store.c", "        || !strcmp(claim, HD_CLAN_VAULT_ID)",
            "        || !strcmp(claim, HD_CLAN_VAULT_ID)\n        || !strcmp(claim, HD_CLAN_SANCTUARY_ID)")
    replace("hd_player_store.c", '#include "hd_clan_vault_store.inc"',
            '#include "hd_clan_vault_store.inc"\n#include "hd_clan_sanctuary_store.inc"')
    snapshot["Makefile"] += (b"\ncommand8.o: hollowdeep_social.h\n"
                             b"hd_player_store.o: hd_clan_sanctuary_store.inc\n")
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    for directory in (source, output / "help", output / "rooms"):
        directory.mkdir(mode=0o700)
    for path, expected in baseline["rooms"].items():
        data = party.support.regular(world / path)
        if party.support.digest(data) != expected:
            raise RuntimeError(f"Expedition room changed while staging: {path}")
        (output / path).write_bytes(data)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    (output / wardens.HELP).write_bytes(party.support.regular(extensions / "help.240"))
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    binary = party.support.regular(output / BINARY)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in wardens.expeditions.identify.homes.reader.FORBIDDEN_MARKERS) or
            party.symbols(output / BINARY) != party.symbols(world / BINARY) | NEW_SYMBOLS):
        raise RuntimeError("Unexpected executable format or symbols for guild amenities.")
    live_snapshot(world, baseline)
    if before != wardens.fingerprint(world, TARGETS):
        raise RuntimeError("Live inputs changed during staging.")
    manifest = {"baseline": before, "candidate": wardens.fingerprint(output, TARGETS),
                "candidate_source_inputs": sources.source_hashes(snapshot), "rooms": baseline["rooms"],
                "wardens": True, "amenities": True}
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print("PRIVATE GUILD AMENITIES CANDIDATE", party.support.digest(raw), flush=True)


def activate(output, receipt, helpers, baseline):
    raw = party.support.regular(output / "manifest.json")
    manifest = json.loads(raw)
    checksum = party.support.digest(raw)
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    checks = (wardens.expeditions.REPLAY_CHECKS | wardens.expeditions.WARDENS_CHECKS |
              wardens.expeditions.AMENITY_CHECKS)
    if (manifest.get("amenities") is not True or manifest["rooms"] != baseline["rooms"] or
            replay.get("status") != "passed" or replay.get("binary") != manifest["candidate"][BINARY] or
            replay.get("manifest") != checksum or set(replay["checks"]) != checks or
            len(replay["checks"]) != len(checks) or
            sources.source_hashes(sources.snapshot_source(output)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("The candidate differs from the tested guild amenities replay.")
    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=baseline["candidate"][BINARY],
                   journal="guild-amenities", allow_existing_clans=True,
                   verify_world=lambda world: live_snapshot(world, baseline))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("wardens_manifest", type=Path)
    parser.add_argument("--apply", nargs=2, type=Path, metavar=("REPLAY_RECEIPT", "REVIEWED_HELPERS"))
    args = parser.parse_args()
    raw = party.support.regular(args.wardens_manifest)
    if party.support.digest(raw) != verified_manifest:
        parser.error("Supply the verified Wardens manifest.")
    baseline = json.loads(raw)
    if args.apply:
        receipt, helpers = args.apply
        activate(args.output.resolve(strict=True), receipt.resolve(strict=True), helpers, baseline)
    else:
        stage(args.world.resolve(strict=True), args.output.resolve(), baseline)
