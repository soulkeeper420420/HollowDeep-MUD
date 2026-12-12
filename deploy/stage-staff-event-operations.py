#!/usr/bin/env python3
"""Stage the staff review tools and event presets on the live guild release."""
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
BASELINE = "a533c28abf1f22c2b97207514f37944a6a98c6369f3eb331a890d6a33edc927b"
MODULES = ("hollowdeep_staff.c", "hollowdeep_help.c", "hollowdeep_bonus.c")
TARGETS = {BINARY, *expeditions.STAFF_EVENT_HELP, *(f"src_3.00/{name}" for name in MODULES)}


def fingerprint(world):
    return {path: party.hash_at(world, path) for path in sorted(TARGETS)}


def verify_world(world, baseline):
    snapshot = sources.snapshot_source(world)
    if (sources.source_hashes(snapshot) != baseline["candidate_source_inputs"] or
            party.hash_at(world, BINARY) != baseline["candidate"][BINARY]):
        raise RuntimeError("The live sources differ from the verified guild amenities release.")
    return snapshot


def stage(world, output, baseline):
    if output.exists() or world in output.parents:
        raise RuntimeError("Use a fresh candidate directory outside the live world.")
    snapshot = verify_world(world, baseline)
    before = fingerprint(world)
    if any(value is None for value in before.values()):
        raise RuntimeError("A native staff update target is missing.")
    extensions = ROOT / "engine/extensions"
    staff = (extensions / "hollowdeep_staff.c").read_text()
    audit = staff[staff.index("static void audit_recent("):staff.index("int hd_staff_saved_name(")]
    native = snapshot["hollowdeep_staff.c"].decode("latin-1")
    native = party.replace(native, "int hd_staff_saved_name(", audit + "int hd_staff_saved_name(")
    entry = "int hstaff("
    snapshot["hollowdeep_staff.c"] = (native[:native.index(entry)] + staff[staff.index(entry):]).encode("latin-1")
    help_source = snapshot["hollowdeep_help.c"].decode("latin-1")
    for old, new in (
            ("hmoderate announce | mute | unmute | kick", "hmoderate review <name> | announce | mute | unmute | kick"),
            ("hbonus start <xp|gold|both>", "hbonus presets | start <preset> | start <xp|gold|both>"),
            ("hstaff audit | grant <name>", "hstaff audit [name] | grant <name>")):
        help_source = party.replace(help_source, old, new)
    snapshot["hollowdeep_help.c"] = help_source.encode("latin-1")
    snapshot["hollowdeep_bonus.c"] = party.support.regular(extensions / "hollowdeep_bonus.c")
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    for directory in (source, output / "help"):
        directory.mkdir(mode=0o700)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    for path in expeditions.STAFF_EVENT_HELP:
        (output / path).write_bytes(party.support.regular(extensions / Path(path).name))
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    binary = party.support.regular(output / BINARY)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in expeditions.identify.homes.reader.FORBIDDEN_MARKERS) or
            party.symbols(output / BINARY) != party.symbols(world / BINARY)):
        raise RuntimeError("Unexpected executable format or symbols in the staff update.")
    verify_world(world, baseline)
    if before != fingerprint(world):
        raise RuntimeError("Live inputs changed during staging.")
    manifest = {"baseline": before, "candidate": fingerprint(output), "rooms": {},
                "candidate_source_inputs": sources.source_hashes(snapshot), "staff_events": True}
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print("PRIVATE STAFF EVENT OPERATIONS CANDIDATE", party.support.digest(raw), flush=True)


def activate(output, receipt, helpers, baseline):
    raw = party.support.regular(output / "manifest.json")
    manifest = json.loads(raw)
    checksum = party.support.digest(raw)
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    checks = expeditions.STAFF_EVENT_CHECKS
    if (manifest.get("staff_events") is not True or replay.get("status") != "passed" or
            replay.get("manifest") != checksum or replay.get("binary") != manifest["candidate"][BINARY] or
            len(replay["checks"]) != len(checks) or set(replay["checks"]) != checks or
            sources.source_hashes(sources.snapshot_source(output)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("The candidate differs from the tested staff event replay.")
    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=baseline["candidate"][BINARY],
                   journal="staff-event-operations", allow_existing_clans=True,
                   verify_world=lambda world: verify_world(world, baseline))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("amenities_manifest", type=Path)
    parser.add_argument("--apply", nargs=2, type=Path, metavar=("REPLAY_RECEIPT", "REVIEWED_HELPERS"))
    args = parser.parse_args()
    raw = party.support.regular(args.amenities_manifest)
    if party.support.digest(raw) != BASELINE:
        parser.error("Supply the verified live amenities manifest.")
    baseline = json.loads(raw)
    if args.apply:
        receipt, helpers = args.apply
        activate(args.output.resolve(strict=True), receipt.resolve(strict=True), helpers, baseline)
    else:
        stage(args.world.resolve(strict=True), args.output.resolve(), baseline)
