#!/usr/bin/env python3
"""Stage and activate Oceancrest Wardens on the verified Lantern Watch build."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("expeditions", ROOT / "deploy/stage-clan-expeditions.py")
expeditions = importlib.util.module_from_spec(spec)
spec.loader.exec_module(expeditions)
party, source_tools = expeditions.party, expeditions.previous
BINARY = expeditions.BINARY
LANTERN_MANIFEST = "e32a21777111f185bbb86d0169841c95aa0e39d20542ae5df78568f316414324"
CHANGED_SOURCES = ("hollowdeep_social.c", "hollowdeep_social.h")
HELP = "help/help.240"
TARGETS = {BINARY, HELP, *(f"src_3.00/{name}" for name in CHANGED_SOURCES)}


def fingerprint(world, paths):
    return {path: party.hash_at(world, path) for path in sorted(paths)}


def baseline_manifest(path):
    raw = party.support.regular(path)
    if party.support.digest(raw) != LANTERN_MANIFEST:
        raise RuntimeError("Supply the verified live Lantern Watch manifest.")
    return json.loads(raw)


def verify_live(world, baseline):
    snapshot = source_tools.snapshot_source(world)
    if (source_tools.source_hashes(snapshot) != baseline["candidate_source_inputs"] or
            fingerprint(world, TARGETS) != {path: baseline["candidate"][path] for path in TARGETS} or
            fingerprint(world, baseline["rooms"]) != baseline["rooms"]):
        raise RuntimeError("The live world differs from the verified Lantern Watch baseline.")
    return snapshot


def stage(world, output, baseline):
    if output.exists() or world in output.parents:
        raise RuntimeError("Use a fresh candidate directory outside the live world.")
    snapshot = verify_live(world, baseline)
    source = output / "src_3.00"
    output.mkdir(mode=0o700)
    for directory in (source, output / "help", output / "rooms"):
        directory.mkdir(mode=0o700)
    for path, expected in baseline["rooms"].items():
        data = party.support.regular(world / path)
        if party.support.digest(data) != expected:
            raise RuntimeError(f"Expedition room changed while staging: {path}")
        (output / path).write_bytes(data)
    extensions = ROOT / "engine/extensions"
    for name in CHANGED_SOURCES:
        snapshot[name] = party.support.regular(extensions / name)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    (output / HELP).write_bytes(party.support.regular(extensions / "help.240"))
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)
    binary = party.support.regular(output / BINARY)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in expeditions.identify.homes.reader.FORBIDDEN_MARKERS) or
            party.symbols(output / BINARY) != party.symbols(world / BINARY)):
        raise RuntimeError("Unexpected symbols or format in the Wardens executable.")
    verify_live(world, baseline)
    data = (json.dumps({"baseline": {path: baseline["candidate"][path] for path in TARGETS},
                        "candidate": fingerprint(output, TARGETS), "rooms": baseline["rooms"],
                        "candidate_source_inputs": source_tools.source_hashes(snapshot),
                        "wardens": True}, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(data)
    print("PRIVATE OCEANCREST WARDENS CANDIDATE", party.support.digest(data), flush=True)


def activate(output, receipt, helpers, baseline):
    raw = party.support.regular(output / "manifest.json")
    checksum = party.support.digest(raw)
    manifest = json.loads(raw)
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    checks = expeditions.REPLAY_CHECKS | expeditions.WARDENS_CHECKS
    if (manifest.get("wardens") is not True or manifest["rooms"] != baseline["rooms"] or
            replay.get("status") != "passed" or replay.get("manifest") != checksum or
            replay.get("binary") != manifest["candidate"][BINARY] or
            len(replay["checks"]) != len(checks) or set(replay["checks"]) != checks or
            source_tools.source_hashes(source_tools.snapshot_source(output)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("The candidate differs from the verified Wardens replay.")
    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=baseline["candidate"][BINARY],
                   journal="oceancrest-wardens", allow_existing_clans=True,
                   verify_world=lambda world: verify_live(world, baseline))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("lantern_manifest", type=Path)
    parser.add_argument("--apply", nargs=2, metavar=("REPLAY_RECEIPT", "REVIEWED_HELPERS"))
    args = parser.parse_args()
    baseline = baseline_manifest(args.lantern_manifest)
    if args.apply:
        receipt, helpers = map(Path, args.apply)
        activate(args.output.resolve(strict=True), receipt.resolve(strict=True), helpers, baseline)
    else:
        stage(args.world.resolve(strict=True), args.output.resolve(), baseline)
