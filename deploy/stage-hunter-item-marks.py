#!/usr/bin/env python3
"""Stage item marks after the exact verified Hunter Services release. No activation."""
import argparse
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HUNTER_MANIFEST = "6bf751c08ba889ae22602c4e52d5afc2d7f66437e9979fad18455730de72e800"
HUNTER_BINARY = "cac84895260424651407ae219a760316aae985085f199c6d27f21bb84e72a7ca"


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / "deploy" / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def predecessor(hunter, directory):
    raw = hunter.party.support.regular(directory / "manifest.json")
    if hunter.party.support.digest(raw) != HUNTER_MANIFEST:
        raise RuntimeError("Supply the exact reviewed Hunter Services candidate directory")
    manifest = json.loads(raw)
    if manifest.get("candidate", {}).get(hunter.BINARY) != HUNTER_BINARY:
        raise RuntimeError("Unexpected Hunter Services executable")
    verified = hunter.verify_candidate(directory, manifest)
    inherited = verified.bindings()["candidate"]
    return manifest, {**inherited, **manifest["candidate"]}


def verify_live(items, world, baseline, targets):
    if (items.sources.source_hashes(items.sources.snapshot_source(world)) != baseline["candidate_source_inputs"] or
            any(items.party.hash_at(world, path) != sha for path, sha in targets.items())):
        raise RuntimeError("Live realm does not match the reviewed Hunter Services release")


def verify_successor(items, output, baseline, before):
    manifest = json.loads(items.party.support.regular(output / "manifest.json"))
    old = baseline["candidate_source_inputs"]
    new = items.sources.source_hashes(items.sources.snapshot_source(output))
    allowed = items.TARGETS - items.HELP - {items.BINARY}
    if (manifest.get("item_marks") is not True or manifest.get("rooms") != {} or
            set(old) != set(new) or {name for name in old if old[name] != new[name]} != allowed or
            manifest.get("candidate_source_inputs") != new or manifest.get("baseline") != before or
            set(before) != items.TARGETS or manifest.get("candidate") != items.fingerprint(output) or
            set(manifest["candidate"]) != items.TARGETS or any(value is None for value in manifest["candidate"].values()) or
            new.get("src_3.00/hollowdeep_bounty.c") != old.get("src_3.00/hollowdeep_bounty.c") or
            any(manifest["candidate"][name] != new[name] for name in allowed)):
        raise RuntimeError("Item marks candidate changes files outside the reviewed successor scope")
    return manifest


def stage(world, output, hunter_directory, *, hunter, items):
    if output.is_symlink():
        raise RuntimeError("Refusing a linked output directory")
    world = world.resolve(strict=True)
    hunter_directory = hunter_directory.resolve(strict=True)
    output = output.resolve()
    if (output.exists() or output == world or world in output.parents or
            output == hunter_directory or hunter_directory in output.parents):
        raise RuntimeError("Use a fresh private output directory outside the live realm")
    if items.BINARY != hunter.BINARY:
        raise RuntimeError("Native adapters disagree on the executable path")
    baseline, targets = predecessor(hunter, hunter_directory)
    verify_live(items, world, baseline, targets)
    hunter.previous.previous.verify_catalog(world)
    before = items.fingerprint(world)
    if set(before) != items.TARGETS or any(value is None for value in before.values()):
        raise RuntimeError("A required item marks target is missing")
    items.stage(world, output, baseline)
    verify_successor(items, output, baseline, before)
    verify_live(items, world, baseline, targets)
    if items.fingerprint(world) != before:
        raise RuntimeError("Live item targets changed during staging")
    proof = {"hunter_manifest": HUNTER_MANIFEST, "hunter_binary": HUNTER_BINARY,
             "item_manifest": items.party.support.digest(items.party.support.regular(output / "manifest.json")),
             "status": "staged; combined replay and activation review required"}
    with (output / "hunter-item-stage.json").open("x") as handle:
        json.dump(proof, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return proof


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("hunter_candidate", type=Path)
    args = parser.parse_args()
    try:
        stage(args.world.resolve(strict=True), args.output.absolute(),
              args.hunter_candidate.resolve(strict=True),
              hunter=load("hunter_services", "stage-hunter-services.py"),
              items=load("item_marks", "stage-item-marks.py"))
    except RuntimeError as error:
        parser.error(str(error))
