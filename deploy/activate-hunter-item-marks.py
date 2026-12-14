#!/usr/bin/env python3
"""Guarded activation of the separately replayed Hunter -> Item Marks successor.

Requires explicit review of the exact manifest and combined replay receipt.
Uses the existing root-only, locked, empty-realm native installer.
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


def verify_release(candidate, predecessor, replay_dir, manifest_sha, receipt_sha, *,
                   staging, replay, hunter, items):
    support = items.party.support
    if not all(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)
               for value in (manifest_sha, receipt_sha)):
        raise RuntimeError("Supply the exact reviewed manifest and combined receipt SHA-256")
    for directory in (candidate, candidate / "src_3.00", candidate / "help",
                      predecessor, predecessor / "src_3.00", predecessor / "help",
                      predecessor / "predecessors", replay_dir, replay_dir / "items",
                      replay_dir / "hunter"):
        support.protected_dir(directory)
    manifest_raw = support.regular(candidate / "manifest.json")
    receipt_raw = support.regular(replay_dir / "combined-replay.json")
    if support.digest(manifest_raw) != manifest_sha or support.digest(receipt_raw) != receipt_sha:
        raise RuntimeError("Candidate or combined receipt differs from the reviewed checksum")
    manifest, baseline, world = staging.verify_replay_candidate(
        candidate, predecessor, hunter=hunter, items=items)
    if json.loads(manifest_raw) != manifest:
        raise RuntimeError("Candidate manifest changed during verification")
    expected = replay.combined_receipt(
        json.loads(support.regular(replay_dir / "items/replay.json")),
        json.loads(support.regular(replay_dir / "hunter/replay.json")),
        manifest_sha, manifest["candidate"][items.BINARY], hunter.CHECKS)
    if json.loads(receipt_raw) != expected:
        raise RuntimeError("Combined receipt must match both complete native replay receipts")
    if (support.regular(candidate / "manifest.json") != manifest_raw or
            support.regular(replay_dir / "combined-replay.json") != receipt_raw):
        raise RuntimeError("Release proof changed during verification")
    return manifest, baseline, world


def activate(candidate, predecessor, replay_dir, helpers, manifest_sha, receipt_sha, *,
             staging, replay, hunter, items):
    def verify():
        return verify_release(candidate, predecessor, replay_dir, manifest_sha, receipt_sha,
                              staging=staging, replay=replay, hunter=hunter, items=items)

    manifest, baseline, world_inputs = verify()

    def verify_world(world):
        # The existing installer invokes this guard under its native update
        # lock and again immediately before writing. No substitute baseline.
        if verify() != (manifest, baseline, world_inputs):
            raise RuntimeError("Release inputs changed after approval")
        current, targets = staging.predecessor(hunter, predecessor)
        if current != baseline:
            raise RuntimeError("Hunter predecessor changed after approval")
        staging.verify_live(items, world, baseline, targets)
        hunter.previous.previous.verify_catalog(world)
        if items.fingerprint(world) != manifest["baseline"]:
            raise RuntimeError("Live item targets differ from the staged baseline")

    items.party.activate(candidate, manifest_sha, helpers, targets=items.TARGETS,
                         baseline_binary=staging.HUNTER_BINARY, journal="hunter-item-marks",
                         allow_existing_clans=True, verify_world=verify_world)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("hunter_candidate", type=Path)
    parser.add_argument("replay_directory", type=Path)
    parser.add_argument("reviewed_helpers", type=Path)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--receipt-sha256", required=True)
    parser.add_argument("--apply", action="store_true",
                        help="Explicitly activate after independent review; omit to verify only")
    args = parser.parse_args()
    staging = load("successor_stage", "stage-hunter-item-marks.py")
    replay = load("combined_replay", "replay-hunter-item-marks.py")
    items = load("item_stage", "stage-item-marks.py")
    hunter = load("hunter_stage", "stage-hunter-services.py")
    paths = (args.candidate.absolute(), args.hunter_candidate.absolute(),
             args.replay_directory.absolute())
    pins = (args.manifest_sha256, args.receipt_sha256)
    dependencies = dict(staging=staging, replay=replay, hunter=hunter, items=items)
    try:
        if args.apply:
            activate(*paths, args.reviewed_helpers.absolute(), *pins, **dependencies)
        else:
            verify_release(*paths, *pins, **dependencies)
            print("Verified release proofs only. No activation performed.", flush=True)
    except (RuntimeError, OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
