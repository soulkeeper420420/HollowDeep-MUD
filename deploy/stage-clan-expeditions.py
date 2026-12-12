#!/usr/bin/env python3
"""Stage an expedition/vault candidate on the verified Compact Identify release."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("identify", ROOT / "deploy/stage-identify-display.py")
identify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(identify)
party, previous = identify.party, identify.previous
BINARY = identify.BINARY
IDENTIFY_MANIFEST = "23bd18c813b04925f5be72c69aab52e6d3fb80f77f7c372e6455e01381c8b730"
NEW_MODULES = ("hd_clan_vault_store.inc",)
REPLACEMENTS = ("hollowdeep_home.c", "hollowdeep_social.c", "hollowdeep_social.h", "hollowdeep_staff.h")
SOURCE_TARGETS = (*NEW_MODULES, *REPLACEMENTS, "Makefile", "hd_player_store.c", "hollowdeep_staff.c")
TARGETS = {BINARY, "help/help.240", *(f"src_3.00/{name}" for name in SOURCE_TARGETS)}
SYMBOLS = {"hd_clan_vault_receipt", "hd_clan_vault_gold", "hd_clan_vault_reload", "hd_staff_sync_data"}
ROOMS = (757, 758, 759, 760, 8600, 8601, 8602, 8603)
REPLAY_CHECKS = {"three ordered checkpoints", "first completion and weekly guard",
                 "member deposit and leader withdrawal", "balance and history after restart"}
WARDENS_CHECKS = {"War Table locked at two renown", "third report unlocks Oceancrest Wardens",
                  "War Table and vault persist after restart"}
AMENITY_CHECKS = {"Workshop purchase and native repair access",
                  "Sanctuary purchase recorded once with exact vault debits",
                  "Sanctuary restores all three resources with a saved cooldown",
                  "Sanctuary recovery and cooldown persist after restart"}
STAFF_EVENT_HELP = {"help/help.88", "help/help.89", "help/help.94"}
STAFF_EVENT_CHECKS = {"moderators review saved characters without admin access",
                      "admin audit filters by actor or target",
                      "event presets enforce rank and stacking rules",
                      "active mute and preset rewards survive restart"}
ARTIFACT_HELP = "help/help.247"
ARTIFACT_CHECKS = {"only authorized staff can open Artifact Night",
                   "reserved award is delivered once and identified",
                   "artifact and one-copy claim survive restart"}


def verified_sources(oceancrest, identify_manifest):
    baseline = identify.baseline_sources(oceancrest)
    raw = party.support.regular(identify_manifest)
    if identify.homes.digest(raw) != IDENTIFY_MANIFEST:
        raise RuntimeError("Supply the verified Compact Identify manifest.")
    updated = json.loads(raw)["candidate"]
    baseline.update({name: value for name, value in updated.items()
                     if name.startswith("src_3.00/") and name != BINARY})
    return baseline, updated[BINARY]


def fingerprint(world):
    return {path: party.hash_at(world, path) for path in sorted(TARGETS)}


def verify_live(world, sources, binary):
    if (party.hash_at(world, BINARY) != binary or
            previous.source_hashes(previous.snapshot_source(world)) != sources):
        raise RuntimeError("The native baseline differs from the verified Compact Identify build.")
    for name in NEW_MODULES:
        if party.hash_at(world, "src_3.00/" + name) is not None:
            raise RuntimeError(f"Unexpected existing native module: {name}")


def stage(world, output, baseline):
    if output.exists() or world in output.parents:
        raise RuntimeError("Use a fresh candidate directory outside the live world.")
    sources, binary = baseline
    verify_live(world, sources, binary)
    before = fingerprint(world)
    room_inputs = {f"rooms/r{number:05}": party.hash_at(world, f"rooms/r{number:05}") for number in ROOMS}
    if any(value is None for value in room_inputs.values()):
        raise RuntimeError("An Oceancrest expedition checkpoint is missing.")
    snapshot = previous.snapshot_source(world)
    extensions = ROOT / "engine/extensions"
    claim = b"ffffffffffffffffffffffffffffff86"
    if any(claim in data for data in snapshot.values()):
        raise RuntimeError("The vault receipt ID is already reserved.")
    for name in (*REPLACEMENTS, *NEW_MODULES):
        snapshot[name] = party.support.regular(extensions / name)

    def replace(name, anchor, replacement):
        snapshot[name] = party.replace(snapshot[name].decode("latin-1"), anchor, replacement).encode("latin-1")

    replace("Makefile", "CFLAGS += -DHD_CLAN_HALLS\n",
            "CFLAGS += -DHD_CLAN_HALLS -DHD_CLAN_EXPEDITIONS\n")
    snapshot["Makefile"] += b"\nhd_player_store.o: hd_clan_vault_store.inc\n"
    replace("hd_player_store.c", '#include "hd_home_store.inc"',
            '#include "hd_home_store.inc"\n#include "hd_clan_vault_store.inc"')
    replace("hd_player_store.c", "        || !strcmp(claim, HD_CLAN_DEED_ID)",
            "        || !strcmp(claim, HD_CLAN_DEED_ID)\n        || !strcmp(claim, HD_CLAN_VAULT_ID)")
    staff = (extensions / "hollowdeep_staff.c").read_text()
    limit_code = staff[staff.index("static unsigned long data_limit("):staff.index("int hd_staff_open_data(")]
    staff_source = snapshot["hollowdeep_staff.c"].decode("latin-1")
    prefix, body = staff_source.split("int hd_staff_open_data(", 1)
    body = party.replace(body, "st.st_size > HD_STAFF_BYTES",
                         "st.st_size < 0 || (unsigned long)st.st_size > data_limit(name)")
    snapshot["hollowdeep_staff.c"] = (prefix + limit_code + "int hd_staff_open_data(" + body).encode("latin-1")
    replace("hollowdeep_staff.c", "if (existing == -2 || size > HD_STAFF_BYTES)",
            "if (existing == -2 || size > data_limit(name))")
    sync_code = staff[staff.index("int hd_staff_sync_data("):staff.index("int hd_staff_write_data(")]
    replace("hollowdeep_staff.c", "int hd_staff_write_data(", sync_code + "int hd_staff_write_data(")

    source = output / "src_3.00"
    output.mkdir(mode=0o700)
    source.mkdir(mode=0o700)
    (output / "help").mkdir(mode=0o700)
    (output / "rooms").mkdir(mode=0o700)
    for name, value in room_inputs.items():
        data = party.support.regular(world / name)
        if identify.homes.digest(data) != value:
            raise RuntimeError(f"Checkpoint changed while copying: {name}")
        (output / name).write_bytes(data)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    (output / "help/help.240").write_bytes(party.support.regular(extensions / "help.240"))
    compiler = ["make", "-s", "-j2", "-C", str(source),
                *(flag + "=1" for flag in party.FLAGS), "frp.new"]
    with (output / "build.log").open("wb") as log:
        subprocess.run(compiler, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)
    artifact = party.support.regular(output / BINARY)
    if (not artifact.startswith(b"\x7fELF\x01\x01\x01") or artifact[18:20] != b"\x03\x00" or
            any(marker in artifact for marker in identify.homes.reader.FORBIDDEN_MARKERS) or
            party.symbols(output / BINARY) != party.symbols(world / BINARY) | SYMBOLS):
        raise RuntimeError("Unexpected symbols or format in the expedition executable.")
    verify_live(world, sources, binary)
    if fingerprint(world) != before or any(party.hash_at(world, path) != value for path, value in room_inputs.items()):
        raise RuntimeError("Live inputs changed during the build.")
    data = (json.dumps({"baseline": before, "candidate": fingerprint(output), "rooms": room_inputs,
                        "candidate_source_inputs": previous.source_hashes(snapshot)},
                       indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(data)
    print("PRIVATE CLAN EXPEDITIONS CANDIDATE", identify.homes.digest(data), flush=True)


def activate(output, receipt, helpers, baseline):
    raw = party.support.regular(output / "manifest.json")
    manifest = json.loads(raw)
    sources, binary = baseline
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    checksum = identify.homes.digest(raw)
    if (replay.get("status") != "passed" or replay.get("manifest") != checksum or
            replay.get("binary") != manifest["candidate"][BINARY] or
            set(replay.get("checks", ())) != REPLAY_CHECKS or len(replay["checks"]) != len(REPLAY_CHECKS) or
            previous.source_hashes(previous.snapshot_source(output)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("The candidate or compiled inputs differ from the tested build.")

    def guard(world):
        verify_live(world, sources, binary)
        if any(party.hash_at(world, path) != value for path, value in manifest["rooms"].items()):
            raise RuntimeError("An Oceancrest checkpoint has changed since testing.")

    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=binary,
                   journal="clan-expeditions", allow_existing_clans=True, verify_world=guard)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("oceancrest_manifest", type=Path)
    parser.add_argument("identify_manifest", type=Path)
    parser.add_argument("--apply", nargs=2, metavar=("REPLAY_RECEIPT", "REVIEWED_HELPERS"))
    args = parser.parse_args()
    baseline = verified_sources(args.oceancrest_manifest, args.identify_manifest)
    if args.apply:
        receipt, helpers = args.apply
        activate(args.output.resolve(strict=True), Path(receipt).resolve(strict=True), Path(helpers), baseline)
    else:
        stage(args.world.resolve(strict=True), args.output.resolve(), baseline)
