#!/usr/bin/env python3
"""Review targeted Mirror Images proofs or explicitly activate that exact build.

Default mode is read-only. --apply delegates to the existing root-only,
locked, empty-realm installer. Never substitute the portable package for a
private native predecessor.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def verify_release(candidate, predecessor, replay_dir, manifest_sha, predecessor_sha,
                   receipt_sha, *, replay, native):
    support = native.party.support
    if not all(isinstance(pin, str) and re.fullmatch(r"[0-9a-f]{64}", pin)
               for pin in (manifest_sha, predecessor_sha, receipt_sha)):
        raise RuntimeError("Supply all three independently reviewed SHA-256 pins")
    support.protected_dir(replay_dir)
    receipt_path = replay_dir / "mirror-target-replay.json"
    raw = support.regular(receipt_path)
    if support.digest(raw) != receipt_sha:
        raise RuntimeError("Replay receipt differs from its reviewed checksum")
    manifest = replay.verify(candidate, predecessor, manifest_sha, predecessor_sha)
    expected = {
        "status": "passed", "manifest": manifest_sha,
        "binary": manifest["candidate"][native.BINARY],
        "checks": sorted(replay.CHECKS), "activation": "separate review required",
    }
    if json.loads(raw) != expected:
        raise RuntimeError("Replay receipt must prove every required check on the exact candidate")
    old = support.regular(predecessor / "manifest.json")
    if support.digest(old) != predecessor_sha or support.regular(receipt_path) != raw:
        raise RuntimeError("Reviewed release proof changed during verification")
    baseline = json.loads(old)
    if manifest["baseline"][native.BINARY] != baseline["candidate"][native.BINARY]:
        raise RuntimeError("The verified predecessor binary does not match the successor")
    return manifest, baseline


def activate(candidate, predecessor, replay_dir, helpers, manifest_sha,
             predecessor_sha, receipt_sha, *, replay, native):
    def verify():
        return verify_release(candidate, predecessor, replay_dir, manifest_sha,
                              predecessor_sha, receipt_sha, replay=replay, native=native)

    manifest, baseline = verify()
    targets = {native.BINARY, "src_3.00/magic1.c", replay.HELP}
    if set(manifest["baseline"]) != targets or set(manifest["candidate"]) != targets:
        raise RuntimeError("Unexpected activation target inventory")

    def verify_world(world):
        # The existing installer calls this under its update lock, and again
        # immediately before installation. Require the full source inventory.
        if verify() != (manifest, baseline):
            raise RuntimeError("Release inputs changed since review")
        if native.sources.source_hashes(native.sources.snapshot_source(world)) != baseline["candidate_source_inputs"]:
            raise RuntimeError("Live source inventory differs from reviewed predecessor")
        bindings = {**baseline.get("replay_world", {}), **baseline["candidate"], **manifest["baseline"]}
        if any(native.party.hash_at(world, name) != sha for name, sha in bindings.items()):
            raise RuntimeError("Live executable or reviewed world files differ from predecessor")

    native.party.activate(candidate, manifest_sha, helpers, targets=targets,
                          baseline_binary=manifest["baseline"][native.BINARY],
                          journal="mirror-target", allow_existing_clans=True,
                          verify_world=verify_world)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("predecessor", type=Path)
    parser.add_argument("replay_directory", type=Path)
    parser.add_argument("reviewed_helpers", type=Path)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--predecessor-sha256", required=True)
    parser.add_argument("--receipt-sha256", required=True)
    parser.add_argument("--apply", action="store_true", help="Install only after independent release approval")
    args = parser.parse_args()
    replay = load("mirror_replay", "replay-mirror-target.py")
    native = load("mirror_native", "stage-item-marks.py")
    paths = (args.candidate.absolute(), args.predecessor.absolute(), args.replay_directory.absolute())
    pins = (args.manifest_sha256, args.predecessor_sha256, args.receipt_sha256)
    try:
        if args.apply:
            activate(*paths, args.reviewed_helpers.absolute(), *pins, replay=replay, native=native)
        else:
            verify_release(*paths, *pins, replay=replay, native=native)
            print("Mirror Images release proofs verified. No activation performed.", flush=True)
    except (RuntimeError, OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
