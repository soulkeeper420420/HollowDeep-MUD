#!/usr/bin/env python3
"""Stage Guild desk services over the exact reviewed Quest Journal release."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("hunter_services_predecessor", ROOT / "deploy/stage-journal.py")
previous = importlib.util.module_from_spec(spec)
spec.loader.exec_module(previous)
party, sources, BINARY = previous.party, previous.sources, previous.BINARY

# Exact Journal candidate built by the release operator. Its full native
# replay and activation are pending; this pin is not a claim that they passed.
# The live-source comparison still requires that exact predecessor in place.
# Leave unset if the candidate is replaced or its review is withdrawn.
BASELINE = "74402875707ae0b121d2178581201a31c9845ae5d4896602bab1c7d978530e95"
SOURCE = "hollowdeep_bounty.c"
GUIDE = "help/help.249"
HELP = frozenset(previous.HELP)
TARGETS = {BINARY, "src_3.00/" + SOURCE, GUIDE}
DISCOVERY_CHECK = "hunter service discovery and earned rank gates"
DOSSIER_CHECK = "hunter dossiers at all three desks and remote denial"
PERSISTENCE_CHECK = "hunter reads preserve bounty, journal and player assets through restart"
CHECKS = previous.CHECKS | {DISCOVERY_CHECK, DOSSIER_CHECK, PERSISTENCE_CHECK}


def require_baseline():
    if not isinstance(BASELINE, str) or not re.fullmatch(r"[0-9a-f]{64}", BASELINE):
        raise RuntimeError("Hunter services are unpinned: review the completed Quest Journal manifest first")


def load_predecessor(path):
    require_baseline()
    raw = party.support.regular(path)
    if party.support.digest(raw) != BASELINE:
        raise RuntimeError("Supply the exact reviewed Quest Journal manifest")
    return json.loads(raw)


def verify_world(world, predecessor):
    require_baseline()
    if (predecessor.get("quest_journal") is not True or predecessor.get("hunters") is not True or
            predecessor.get("bounties") is not True):
        raise RuntimeError("The reviewed Quest Journal predecessor is required")
    snapshot = sources.snapshot_source(world)
    if (sources.source_hashes(snapshot) != predecessor["candidate_source_inputs"] or
            any(party.hash_at(world, name) != value for name, value in predecessor["candidate"].items())):
        raise RuntimeError("Live files differ from the reviewed Quest Journal release")
    previous.previous.verify_catalog(world)
    return snapshot


def transform(snapshot):
    if SOURCE not in snapshot:
        raise RuntimeError("The predecessor bounty runtime is missing")
    if b"show_guild_services(" in snapshot[SOURCE] or b"show_guild_dossier(" in snapshot[SOURCE]:
        raise RuntimeError("Hunter services are already present in the native source")
    replacement = party.support.regular(ROOT / "engine/extensions" / SOURCE)
    if b"show_guild_services(" not in replacement or b"show_guild_dossier(" not in replacement:
        raise RuntimeError("The reviewed Guild service runtime is unavailable")
    # Every other public and private native source file remains byte-identical.
    snapshot[SOURCE] = replacement


def fingerprint(world):
    return {name: party.hash_at(world, name) for name in sorted(TARGETS)}


def replay_world(world):
    # Inherited help is copied for the complete isolated replay, but is not
    # added to the activation target set or rewritten in the live realm.
    return {name: party.hash_at(world, name) for name in sorted(HELP)}


def validate_binary(candidate, baseline):
    binary = party.support.regular(candidate)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in sources.FORBIDDEN_MARKERS) or
            party.symbols(candidate) != party.symbols(baseline)):
        raise RuntimeError("Unexpected hunter-services ELF32 executable or public symbols")


def verify_candidate(output, manifest):
    require_baseline()
    try:
        metadata_ok = (
            manifest.get("hunter_services") is True and manifest.get("quest_journal") is True and
            manifest.get("hunters") is True and manifest.get("bounties") is True and
            manifest.get("predecessor_manifest") == BASELINE and
            set(manifest["baseline"]) == TARGETS and set(manifest["candidate"]) == TARGETS and
            set(manifest["replay_world"]) == HELP and
            all(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)
                for group in ("baseline", "candidate", "replay_world") for value in manifest[group].values())
        )
        files_ok = (
            metadata_ok and fingerprint(output) == manifest["candidate"] and
            replay_world(output) == manifest["replay_world"] and
            sources.source_hashes(sources.snapshot_source(output)) == manifest["candidate_source_inputs"]
        )
    except (KeyError, TypeError, AttributeError):
        files_ok = False
    if not files_ok:
        raise RuntimeError("The hunter-services candidate differs from its exact manifest")


def stage(world, output, predecessor):
    require_baseline()
    if output.exists() or output.is_symlink() or world == output or world in output.parents:
        raise RuntimeError("Use a fresh private candidate directory outside the live world")
    snapshot = verify_world(world, predecessor)
    before, inherited_help = fingerprint(world), replay_world(world)
    if any(value is None for value in (*before.values(), *inherited_help.values())):
        raise RuntimeError("A required Journal predecessor file is missing")
    transform(snapshot)
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    (output / "help").mkdir(mode=0o700)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    for name in HELP:
        origin = ROOT / "engine/extensions/help.249" if name == GUIDE else world / name
        (output / name).write_bytes(party.support.regular(origin))
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    validate_binary(output / BINARY, world / BINARY)
    verify_world(world, predecessor)
    if before != fingerprint(world) or inherited_help != replay_world(world):
        raise RuntimeError("Live inputs changed during hunter-services staging")
    manifest = {
        "predecessor_manifest": BASELINE, "baseline": before, "candidate": fingerprint(output),
        "candidate_source_inputs": sources.source_hashes(snapshot), "replay_world": replay_world(output),
        "rooms": {}, "voidrealm": True, "staff_titles": True, "void2": True, "voidwards": True,
        "mirror5": True, "sheet": True, "regional": True, "bounties": True,
        "hunters": True, "quest_journal": True, "hunter_services": True,
    }
    verify_candidate(output, manifest)
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print("PRIVATE HUNTER SERVICES CANDIDATE", party.support.digest(raw), flush=True)


def activate(output, receipt, helpers, predecessor):
    require_baseline()
    raw = party.support.regular(output / "manifest.json")
    manifest = json.loads(raw)
    verify_candidate(output, manifest)
    checksum = party.support.digest(raw)
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    if (replay.get("status") != "passed" or replay.get("manifest") != checksum or
            replay.get("binary") != manifest["candidate"][BINARY] or
            not isinstance(replay.get("checks"), list) or
            not all(isinstance(check, str) for check in replay["checks"]) or
            len(replay["checks"]) != len(CHECKS) or set(replay["checks"]) != CHECKS or
            manifest["baseline"][BINARY] != predecessor["candidate"][BINARY]):
        raise RuntimeError("Hunter-services replay does not match the exact candidate")
    party.activate(output, checksum, helpers, targets=TARGETS,
                   baseline_binary=predecessor["candidate"][BINARY], journal="hunter-services",
                   allow_existing_clans=True, verify_world=lambda world: verify_world(world, predecessor))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("journal_manifest", type=Path)
    parser.add_argument("--apply", nargs=2, type=Path)
    args = parser.parse_args()
    try:
        predecessor = load_predecessor(args.journal_manifest)
        if args.apply:
            activate(args.output.resolve(strict=True), args.apply[0].resolve(strict=True),
                     args.apply[1], predecessor)
        else:
            stage(args.world.resolve(strict=True), args.output.resolve(), predecessor)
    except RuntimeError as error:
        parser.error(str(error))
