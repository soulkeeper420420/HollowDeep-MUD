#!/usr/bin/env python3
"""Build an Oceancrest candidate outside the live world for isolated replay."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PARENT = "588ab43fa6857de5d7c187622e3f013ba753c04f"
sys.path.insert(0, str(ROOT / "engine"))
from clan_hall_rooms import APPROACH, REGISTRY, END, plan_world_update

BASELINE_MANIFEST = "6c126f521a7a915df34dde4991abda1865fdab0b2b73544a5d6d31cc5d061dcf"
GAME_COMMANDS_MANIFEST = "daeb980bf72924852d678aceebcc64abdfe92c7bce7c5de758232c3142e599e3"
BINARY = "src_3.00/frp.new"
MODULES = ("hollowdeep_home.c", "hollowdeep_social.c", "hollowdeep_social.h")
NEW_SYMBOLS = {"hd_clan_hall_room", "hd_clan_hall_member", "hd_clan_hall_plot_ready",
               "hd_clan_hall_move", "hd_clan_hall_recheck"}


def home_stage():
    spec = importlib.util.spec_from_file_location("home_stage", ROOT / "deploy/stage-home-ownership.py")
    homes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(homes)
    return homes


def reviewed_baseline(path, homes):
    raw = homes.party.support.regular(path)
    fingerprint = homes.digest(raw)
    manifest = json.loads(raw)
    if fingerprint == BASELINE_MANIFEST:
        sources = manifest["candidate_source_inputs"]
    elif fingerprint == GAME_COMMANDS_MANIFEST:
        sources = dict(manifest["source_inputs"])
        sources.update({name: sha for name, sha in manifest["candidate"].items()
                        if name.startswith("src_3.00/") and name != BINARY})
    else:
        raise RuntimeError("Supply a verified native baseline manifest.")
    return fingerprint, manifest["candidate"][BINARY], sources


def stage(world, output, baseline_manifest):
    homes = home_stage()
    party, previous = homes.party, homes.previous
    baseline_id, baseline_binary, baseline_sources = reviewed_baseline(baseline_manifest, homes)
    world = world.resolve(strict=True)
    output = output.resolve()
    if output == world or world in output.parents or output.exists():
        raise RuntimeError("Use a new candidate directory outside the world.")
    if party.hash_at(world, BINARY) != baseline_binary:
        raise RuntimeError("The native housing binary differs from the reviewed release.")
    snapshot = previous.snapshot_source(world)
    if previous.source_hashes(snapshot) != baseline_sources:
        raise RuntimeError("Native source differs from the reviewed housing release.")
    # Preserve local native-only transformations. Never replace a module that
    # has diverged from the public version used when player homes shipped.
    for name in MODULES:
        content = subprocess.check_output(["git", "-C", str(ROOT), "show",
                                           f"{PARENT}:engine/extensions/{name}"])
        if snapshot[name] != content:
            raise RuntimeError(f"Native {name} needs an explicit reviewed transformation.")
        snapshot[name] = (ROOT / "engine/extensions" / name).read_bytes()
    snapshot["Makefile"] += b"\nCFLAGS += -DHD_CLAN_HALLS\n"
    updates, inputs = plan_world_update(world)
    prior_help = subprocess.check_output(["git", "-C", str(ROOT), "show",
                                          f"{PARENT}:engine/extensions/help.240"])
    help_path = "help/help.240"
    if party.hash_at(world, help_path) != homes.digest(prior_help):
        raise RuntimeError("Native clan help differs from the reviewed release.")
    updates[help_path] = (ROOT / "engine/extensions/help.240").read_bytes()
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    for name, data in updates.items():
        target = output / name
        target.parent.mkdir(mode=0o700, exist_ok=True)
        target.write_bytes(data)
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(name + "=1" for name in party.FLAGS), "frp.new"],
                       stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)
    data = party.support.regular(output / BINARY)
    if (data[:7] != b"\x7fELF\x01\x01\x01" or data[18:20] != b"\x03\x00" or
            any(marker in data for marker in homes.reader.FORBIDDEN_MARKERS) or
            party.symbols(output / BINARY) != party.symbols(world / BINARY) | NEW_SYMBOLS):
        raise RuntimeError("Unexpected symbols or format in the Oceancrest ELF32 executable.")
    if (previous.source_hashes(previous.snapshot_source(world)) != baseline_sources or
            plan_world_update(world)[1] != inputs or
            party.hash_at(world, help_path) != homes.digest(prior_help) or
            party.hash_at(world, BINARY) != baseline_binary):
        raise RuntimeError("The native world changed while the Oceancrest candidate was built.")
    targets = {*updates, BINARY, *(f"src_3.00/{n}" for n in (*MODULES, "Makefile"))}
    receipt = {"format": "hollowdeep-oceancrest-halls-candidate",
               "previous_release": baseline_id,
               "world_inputs": inputs,
               "candidate_source_inputs": previous.source_hashes(snapshot),
               "baseline": {name: party.hash_at(world, name) for name in sorted(targets)},
               "candidate": {name: party.hash_at(output, name) for name in sorted(targets)}}
    (output / "manifest.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(f"Oceancrest candidate built with {len(targets)} targets. Isolated replay pending.")


REPLAY_CHECKS = {
    "native public entrance", "outsider access and nonleader claims denied",
    "one plot, no gold deducted, legacy ledger migrated", "leader and member reach verified saved entry",
    "navigation stays inside the owned plot", "notice editing follows clan leadership",
    "leadership transfer retains the same plot", "claim, notice and private room survive restart",
    "offline revocation redirects and persists", "online revocation ejects and persists",
    "disband clears plot and returns the leader",
}


def activate(output, baseline_manifest, replay_receipt, helpers):
    homes = home_stage()
    party, previous = homes.party, homes.previous
    output = output.resolve(strict=True)
    party.support.protected_dir(output)
    party.support.protected_dir(replay_receipt.parent)
    baseline_id, baseline_binary, baseline_sources = reviewed_baseline(baseline_manifest, homes)
    raw = party.support.regular(output / "manifest.json")
    checksum = homes.digest(raw)
    manifest = json.loads(raw)
    replay = json.loads(party.support.regular(replay_receipt))
    expected = {BINARY, "help/help.240", *(f"src_3.00/{n}" for n in (*MODULES, "Makefile")),
                f"rooms/r{APPROACH:05d}", *(f"rooms/r{n:05d}" for n in range(REGISTRY, END))}
    if (manifest["format"] != "hollowdeep-oceancrest-halls-candidate" or
            manifest["previous_release"] != baseline_id or set(manifest["candidate"]) != expected or
            replay["status"] != "passed" or replay["candidate_manifest_sha256"] != checksum or
            replay["candidate_binary_sha256"] != manifest["candidate"][BINARY] or
            len(replay["checks"]) != len(REPLAY_CHECKS) or set(replay["checks"]) != REPLAY_CHECKS or
            previous.source_hashes(previous.snapshot_source(output)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("The exact Oceancrest candidate and replay receipt must agree.")

    def verify_world(world):
        journal = json.loads(party.support.regular(Path("/etc/hollowdeep/home-ownership.json")))
        if journal["status"] != "complete" or journal["payload_sha256"] != BASELINE_MANIFEST:
            raise RuntimeError("The native player-homes release is not verified.")
        if baseline_id == GAME_COMMANDS_MANIFEST:
            commands = json.loads(party.support.regular(Path("/etc/hollowdeep/game-commands.json")))
            if commands["status"] != "complete" or commands["payload_sha256"] != baseline_id:
                raise RuntimeError("The native game-command release is not verified.")
        if previous.source_hashes(previous.snapshot_source(world)) != baseline_sources:
            raise RuntimeError("Live native source changed after Oceancrest staging.")
        rooms, inputs = plan_world_update(world)
        if inputs != manifest["world_inputs"] or any(
                party.support.regular(output / path) != data for path, data in rooms.items()):
            raise RuntimeError("The staged Oceancrest rooms no longer match the reviewed world.")

    party.activate(output, checksum, helpers, targets=expected,
                   baseline_binary=baseline_binary, journal="oceancrest-guild-halls",
                   allow_existing_clans=True, verify_world=verify_world)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("baseline_manifest", type=Path)
    parser.add_argument("--apply", nargs=2, type=Path, metavar=("REPLAY_RECEIPT", "REVIEWED_HELPERS"))
    args = parser.parse_args()
    if args.apply:
        if args.world.resolve() != Path("/srv/hollowdeep/world"):
            parser.error("Activation uses the official HollowDeep world.")
        activate(args.output, args.baseline_manifest, *args.apply)
    else:
        stage(args.world, args.output, args.baseline_manifest)
