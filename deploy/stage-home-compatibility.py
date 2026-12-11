#!/usr/bin/env python3
"""Stage the home-aware reader before enabling player property transactions.

No home command or purchase is added by this release. Every native object is
rebuilt from the exact current private source, with backward-compatible receipt
framing and matching bounded serialization/compression capacities. The existing
activation helpers retain their idle gate, private backup, and rollback checks.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[1]
PARENT = "fe22d3be8655dd8481b03391624a532f5a831f52"
BASELINE_BINARY = "6c55f1cfc1f6a8692003b722396dbed2334a025f5710b5dac76b455e3ed8c68d"
BASELINE_SOURCE_DIGEST = "8b9700a2052a2aedb0170edab7ac5bb79c7f2e1b77b23ecaf55ce91d673ba9be"
BINARY = "src_3.00/frp.new"
FORMAT = "hollowdeep-home-reader-v1"
NEW_MODULES = ("hd_home_record.c", "hd_home_record.h")
PATCHED_MODULES = ("Makefile", "treasure_receipt.c", "treasure_receipt.h",
                   "hd_player_store.c", "atomic_player_snapshot.h", "compress.c")
TARGETS = {BINARY, *(f"src_3.00/{name}" for name in NEW_MODULES + PATCHED_MODULES)}
NEW_TARGETS = {f"src_3.00/{name}" for name in NEW_MODULES}
HELP_NAMES = ()
ROOM_PATHS = frozenset()
CODEC_PATH = "engine/home_codec.py"
REVIEWED_PATHS = {CODEC_PATH, *(f"engine/extensions/{name}" for name in NEW_MODULES)}
PREVIOUS_JOURNAL = Path("/etc/hollowdeep/remort-progression.json")
PREVIOUS_PAYLOAD = "e8f0b86ca616b172ecd09b744b8968053e5fbf06aabeb01ee259011e8d28467a"
LIVE_SOURCE_PINS = {
    "Makefile": "8feda29fb77fedc9d0143f000835dea23b5a94817517a57e6116d3d178bb2303",
    "treasure_receipt.c": "05ff115318358d648625e1a581e95aeb723b4c149d2736aec325505485c5ee83",
    "treasure_receipt.h": "d082573d0ff68f74ee5eea097ed0d234af881743c5e8b99a3168bcfd99cae7f9",
    "hd_player_store.c": "5b74f2256a897e5d33d20b03668f18023cdbe86edcfeab186127aec8380716ff",
    "atomic_player_snapshot.h": "6762d2f547d11e427defa2fb170fab147019448d65fae549db2b1432bb5201e2",
    "compress.c": "b906eb9ae5e4319fde4693142d0189c4b8e47985eb7357d3042774dfe12dd9b9",
}
ADDED_SYMBOLS = {"hd_home_record_valid", "hd_home_record_wire_valid",
                 "hd_home_record_encode", "hd_home_record_decode"}
FORBIDDEN_MARKERS = (b"adfixture", b"hd79_ad_four_store_test_award", b"HD79_AD_SPAWN_FAIL",
                     b"HOLLOWDEEP_SYNTHETIC_REMORT_REPLAY", b"HOLLOWDEEP_SYNTHETIC_HOME_REPLAY",
                     b"HOLLOWDEEP_SYNTHETIC_HOME_COMPATIBILITY",
                     b"HOLLOWDEEP_SYNTHETIC_HOME_OWNERSHIP")


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


previous = module("home_reader_previous", ROOT / "deploy/stage-class-progression.py")
party = previous.party


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inventory_digest(inventory):
    return digest(json.dumps(inventory, sort_keys=True, separators=(",", ":")).encode())


def git(*arguments):
    return subprocess.check_output(["git", "-C", str(ROOT), *arguments])


def patch_makefile(data):
    if digest(data) != LIVE_SOURCE_PINS["Makefile"]:
        raise RuntimeError("The complete native Makefile differs from its reviewed pin.")
    anchor = b"frp.new: $(OBJECTS)"
    if data.count(anchor) != 1 or b"hd_home_record.o" in data or b"HD_HOME_NATIVE" in data:
        raise RuntimeError("The native reader object boundary changed.")
    return data.replace(anchor, b"OBJECTS += hd_home_record.o\n\n" + anchor, 1)


def transformations(snapshot, codec):
    if set(LIVE_SOURCE_PINS) != set(PATCHED_MODULES):
        raise RuntimeError("The reader source pins are incomplete.")
    for name, expected in LIVE_SOURCE_PINS.items():
        if name not in snapshot or digest(snapshot[name]) != expected:
            raise RuntimeError(f"The complete native source changed: {name}")
    return {
        "Makefile": patch_makefile(snapshot["Makefile"]),
        "treasure_receipt.c": codec.patch_codec(snapshot["treasure_receipt.c"]),
        "treasure_receipt.h": codec.patch_header(snapshot["treasure_receipt.h"]),
        "hd_player_store.c": codec.patch_player_capacity(snapshot["hd_player_store.c"]),
        "atomic_player_snapshot.h": codec.patch_snapshot_capacity(snapshot["atomic_player_snapshot.h"]),
        "compress.c": codec.patch_compressor_capacity(snapshot["compress.c"]),
    }


def reviewed_inputs(parent):
    if parent != PARENT or git("rev-parse", "--verify", parent + "^{commit}").decode().strip() != parent:
        raise RuntimeError("Supply the exact reviewed parent commit for the home reader.")
    if git("status", "--porcelain", "--untracked-files=normal").strip():
        raise RuntimeError("Use a clean checkout of the reviewed reader release.")
    commit = git("rev-parse", "HEAD").decode().strip()
    subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor", parent, commit], check=True)
    for name in ("deploy/stage-class-progression.py", "deploy/stage-party-clans.py", "deploy/kista-entrance.py"):
        if git("show", f"{commit}:{name}") != git("show", f"{parent}:{name}"):
            raise RuntimeError("A historical activation dependency changed.")
    files = {name: git("show", f"{commit}:{name}") for name in REVIEWED_PATHS}
    if any(not data or party.support.regular(ROOT / name) != data for name, data in files.items()):
        raise RuntimeError("A reader input differs from its committed source.")
    return commit, files


def validate_binary(candidate, baseline):
    data = party.support.regular(candidate)
    if (len(data) < 20 or data[:7] != b"\x7fELF\x01\x01\x01" or data[18:20] != b"\x03\x00" or
            any(marker in data for marker in FORBIDDEN_MARKERS)):
        raise RuntimeError("The reader candidate is not the expected ELF32 game or contains a fixture.")
    if party.symbols(candidate) != party.symbols(baseline) | ADDED_SYMBOLS:
        raise RuntimeError("The reader candidate adds symbols outside the reviewed codec.")


def check_source_inventory(snapshot):
    values = previous.source_hashes(snapshot)
    if inventory_digest(values) != BASELINE_SOURCE_DIGEST:
        raise RuntimeError("The complete native source differs from the verified remort release.")
    return values


def stage(world, output, parent):
    world = world.resolve(strict=True)
    if output.exists() or output.is_symlink() or world == output.resolve() or world in output.resolve().parents:
        raise RuntimeError("Use a new protected candidate directory outside the live world.")
    commit, reviewed = reviewed_inputs(parent)
    baseline = {name: party.hash_at(world, name) for name in sorted(TARGETS)}
    if baseline[BINARY] != BASELINE_BINARY:
        raise RuntimeError("The running release file differs from the reviewed remort binary.")
    if any(baseline[name] is not None for name in NEW_TARGETS):
        raise RuntimeError("A home reader module already exists.")
    if any(baseline[name] is None for name in TARGETS - NEW_TARGETS):
        raise RuntimeError("A required native reader input is missing.")
    snapshot = previous.snapshot_source(world)
    inputs = check_source_inventory(snapshot)
    codec = module("home_reader_codec", ROOT / CODEC_PATH)
    edited = transformations(snapshot, codec)
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    # Never copy old object files: hd_receipt_set is larger in the new reader.
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    for name, data in edited.items():
        (source / name).write_bytes(data)
    for name in NEW_MODULES:
        (source / name).write_bytes(reviewed[f"engine/extensions/{name}"])
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(name + "=1" for name in party.FLAGS), "frp.new"],
                       stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)
    validate_binary(output / BINARY, world / BINARY)
    if "hd_home_record_wire_valid" not in previous.undefined_symbols(source / "treasure_receipt.o"):
        raise RuntimeError("The native receipt reader did not link the home validator.")
    manifest = {
        "format": FORMAT, "parent_commit": parent, "source_commit": commit,
        "baseline_source_digest": BASELINE_SOURCE_DIGEST,
        "reviewed_files": {name: digest(data) for name, data in reviewed.items()},
        "source_inputs": inputs, "native_source_pins": LIVE_SOURCE_PINS,
        "candidate_source_inputs": previous.source_hashes(previous.snapshot_source(output)),
        "baseline": baseline,
        "candidate": {name: party.hash_at(output, name) for name in sorted(TARGETS)},
    }
    if previous.source_hashes(previous.snapshot_source(world)) != inputs:
        raise RuntimeError("The live native source changed during the reader build.")
    serialized = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    (output / "manifest.json").write_bytes(serialized)
    print("PRIVATE HOME READER CANDIDATE", digest(serialized), flush=True)
    return manifest


def tested_manifest(output, checksum):
    if not re.fullmatch(r"[0-9a-f]{64}", checksum or ""):
        raise RuntimeError("Supply the privately replayed reader manifest checksum.")
    raw = party.support.regular(output / "manifest.json")
    if digest(raw) != checksum:
        raise RuntimeError("The reader manifest differs from its tested checksum.")
    manifest = json.loads(raw)
    if (manifest.get("format") != FORMAT or manifest.get("parent_commit") != PARENT or
            manifest.get("baseline_source_digest") != BASELINE_SOURCE_DIGEST or
            manifest.get("native_source_pins") != LIVE_SOURCE_PINS or
            not re.fullmatch(r"[0-9a-f]{40}", manifest.get("source_commit", ""))):
        raise RuntimeError("The reader manifest provenance differs from this adapter.")
    baseline, candidate = manifest.get("baseline", {}), manifest.get("candidate", {})
    reviewed, inputs = manifest.get("reviewed_files", {}), manifest.get("source_inputs", {})
    if (not all(isinstance(value, dict) for value in (baseline, candidate, reviewed, inputs)) or
            set(baseline) != TARGETS or set(candidate) != TARGETS or set(reviewed) != REVIEWED_PATHS or
            baseline[BINARY] != BASELINE_BINARY or inventory_digest(inputs) != BASELINE_SOURCE_DIGEST):
        raise RuntimeError("The reader manifest inventories changed.")
    for name in TARGETS:
        before = baseline[name]
        if ((name in NEW_TARGETS and before is not None) or
                (name not in NEW_TARGETS and (not isinstance(before, str) or
                                             not re.fullmatch(r"[0-9a-f]{64}", before))) or
                not isinstance(candidate[name], str) or
                not re.fullmatch(r"[0-9a-f]{64}", candidate[name]) or
                party.hash_at(output, name) != candidate[name]):
            raise RuntimeError("A reader target differs from the tested inventory.")
    for name, expected in LIVE_SOURCE_PINS.items():
        if baseline[f"src_3.00/{name}"] != expected or inputs[f"src_3.00/{name}"] != expected:
            raise RuntimeError("The native reader pins differ from its baseline inventory.")
    for name, expected in reviewed.items():
        if not isinstance(expected, str) or digest(party.support.regular(ROOT / name)) != expected:
            raise RuntimeError("The reviewed reader implementation changed after replay.")
    for name in NEW_MODULES:
        if candidate[f"src_3.00/{name}"] != reviewed[f"engine/extensions/{name}"]:
            raise RuntimeError("A staged reader module differs from its reviewed public source.")
    staged = previous.source_hashes(previous.snapshot_source(output))
    expected = dict(inputs)
    expected.update({f"src_3.00/{name}": candidate[f"src_3.00/{name}"]
                     for name in PATCHED_MODULES + NEW_MODULES})
    if staged != manifest.get("candidate_source_inputs") or staged != expected:
        raise RuntimeError("The complete candidate source changed after replay.")
    return manifest


def check_previous_release():
    party.support.protected_dir(PREVIOUS_JOURNAL.parent)
    record = json.loads(party.support.regular(PREVIOUS_JOURNAL))
    if record.get("status") != "complete" or record.get("payload_sha256") != PREVIOUS_PAYLOAD:
        raise RuntimeError("The previous remort activation is not the reviewed complete release.")


def activate(output, checksum, helpers):
    manifest = tested_manifest(output, checksum)
    codec = module("home_reader_activation_codec", ROOT / CODEC_PATH)

    def verify_world(world):
        check_previous_release()
        snapshot = previous.snapshot_source(world)
        if check_source_inventory(snapshot) != manifest["source_inputs"]:
            raise RuntimeError("The native source changed after the reader was staged.")
        for name, data in transformations(snapshot, codec).items():
            if party.support.regular(output / "src_3.00" / name) != data:
                raise RuntimeError("A reader transformation differs from the reviewed input.")

    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=BASELINE_BINARY,
                   journal="home-compatibility", allow_existing_clans=True, verify_world=verify_world)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("stage")
    prepare.add_argument("world", type=Path)
    prepare.add_argument("output", type=Path)
    prepare.add_argument("--parent", required=True)
    apply = commands.add_parser("apply")
    apply.add_argument("output", type=Path)
    apply.add_argument("checksum")
    apply.add_argument("helpers", type=Path)
    args = parser.parse_args()
    if args.command == "stage":
        stage(args.world, args.output, args.parent)
    else:
        activate(args.output, args.checksum, args.helpers)


if __name__ == "__main__":
    main()
