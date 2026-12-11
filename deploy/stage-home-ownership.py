#!/usr/bin/env python3
"""Stage player homes on the verified home-aware native reader.

The full source tree, world reservations and reviewed public implementation are
pinned before building. Activation repeats those checks under the existing
native update lock, idle gate and private rollback/backup workflow.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
PARENT = "16dbcf012beecf1b34507e7768e948d2ee0cc3d1"
BASELINE_BINARY = "f4c00ed577205968aa29215e2969c03256bc5d795acf39e98af0638c1095d184"
BASELINE_SOURCE_DIGEST = "7cd4466347e12d44b86ff68ea7fc4969adedeef12c41dde07c713b83a849b544"
STORE_PIN = "77138c8d6cc787f918b1a09d4d159ce949173c807e7011b829af5bc945d8bfa0"
BINARY = "src_3.00/frp.new"
FORMAT = "hollowdeep-home-ownership-v1"
PREVIOUS_JOURNAL = Path("/etc/hollowdeep/home-compatibility.json")
PREVIOUS_PAYLOAD = "2f516da3c544b2fe44b7bcc391948d250492773ae5e51f8cd72a629876833f58"
NATIVE_PATH = "engine/home_native.py"
ROOMS_PATH = "engine/home_rooms.py"
APPROACH_INPUT = "baseline-world/rooms/r02034"
NEW_MODULES = ("hollowdeep_home.c", "hollowdeep_home.h", "hd_home_store.h", "hd_home_store.inc")
HELP_NAMES = ("help.244",)


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


reader = module("home_ownership_reader", ROOT / "deploy/stage-home-compatibility.py")
previous, party = reader.previous, reader.party
native = module("home_ownership_native", ROOT / NATIVE_PATH)
rooms = module("home_ownership_rooms", ROOT / ROOMS_PATH)
PATCHED_MODULES = (*native.PINS, "hd_player_store.c")
LIVE_SOURCE_PINS = {**native.PINS, "hd_player_store.c": STORE_PIN}
ROOM_PATHS = rooms.ROOM_PATHS
TARGETS = {BINARY, *(f"src_3.00/{name}" for name in PATCHED_MODULES + NEW_MODULES),
           *(f"help/{name}" for name in HELP_NAMES), *ROOM_PATHS}
NEW_TARGETS = {*(f"src_3.00/{name}" for name in NEW_MODULES),
               *(f"help/{name}" for name in HELP_NAMES),
               *(f"rooms/r{number:05d}" for number in range(8500, 8565))}
REVIEWED_PATHS = {NATIVE_PATH, ROOMS_PATH,
                  *(f"engine/extensions/{name}" for name in NEW_MODULES + HELP_NAMES)}
ADDED_SYMBOLS = {
    "hd_home", "hd_home_is_room", "hd_home_build_reserved", "hd_home_exit_reserved",
    "hd_home_enter_allowed", "hd_home_resolve_entry", "hd_home_view_allowed",
    "hd_home_native_route", "hd_home_precommit_allowed", "hd_home_prepare_login",
    "hd_home_travel_failure", "hd_home_command_guard", "hd_home_pending_reload",
    "hd_home_blocks_save", "hd_home_forget", "hd_home_read", "hd_home_owner",
    "hd_home_directory", "hd_home_vault_list", "hd_home_travel_ready", "hd_home_purchase",
    "hd_home_guest_change", "hd_home_deposit", "hd_home_withdraw",
}
MANIFEST_FIELDS = {"format", "parent_commit", "source_commit", "reader_manifest_sha256",
                   "baseline_source_digest", "reviewed_files", "source_inputs",
                   "native_source_pins", "candidate_source_inputs", "world_inputs",
                   "baseline", "candidate"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inventory_digest(inventory):
    return digest(json.dumps(inventory, sort_keys=True, separators=(",", ":")).encode())


def git(*arguments):
    return subprocess.check_output(["git", "-C", str(ROOT), *arguments])


def patch_store(data):
    anchor = b'#include "hd_remort_store.inc"\n'
    if digest(data) != STORE_PIN or data.count(anchor) != 1 or b'"hd_home_store.inc"' in data:
        raise RuntimeError("The native player-store boundary differs from the reviewed reader.")
    return data.replace(anchor, anchor + b'#ifdef HD_HOME_NATIVE\n#include "hd_home_store.inc"\n#endif\n', 1)


def transformations(snapshot):
    if set(LIVE_SOURCE_PINS) != set(PATCHED_MODULES):
        raise RuntimeError("The ownership source pins are incomplete.")
    for name, expected in LIVE_SOURCE_PINS.items():
        if name not in snapshot or digest(snapshot[name]) != expected:
            raise RuntimeError(f"The complete native source changed: {name}")
    result = {name: native.transform(name, snapshot[name]) for name in native.PINS}
    result["hd_player_store.c"] = patch_store(snapshot["hd_player_store.c"])
    return result


def reviewed_inputs(parent):
    if parent != PARENT or git("rev-parse", "--verify", parent + "^{commit}").decode().strip() != parent:
        raise RuntimeError("Supply the exact reviewed home-reader parent commit.")
    if git("status", "--porcelain", "--untracked-files=normal").strip():
        raise RuntimeError("Use a clean checkout of the reviewed ownership release.")
    commit = git("rev-parse", "HEAD").decode().strip()
    subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor", parent, commit], check=True)
    for name in ("deploy/stage-class-progression.py", "deploy/stage-party-clans.py",
                 "deploy/kista-entrance.py", "deploy/stage-home-compatibility.py"):
        if git("show", f"{commit}:{name}") != git("show", f"{parent}:{name}"):
            raise RuntimeError("A historical activation dependency changed.")
    files = {name: git("show", f"{commit}:{name}") for name in REVIEWED_PATHS}
    if any(not data or party.support.regular(ROOT / name) != data for name, data in files.items()):
        raise RuntimeError("An ownership input differs from its committed source.")
    return commit, files


def check_source_inventory(snapshot):
    values = previous.source_hashes(snapshot)
    if inventory_digest(values) != BASELINE_SOURCE_DIGEST:
        raise RuntimeError("The complete native source differs from the verified home reader.")
    return values


def validate_binary(candidate, baseline):
    data = party.support.regular(candidate)
    if (len(data) < 20 or data[:7] != b"\x7fELF\x01\x01\x01" or data[18:20] != b"\x03\x00" or
            any(marker in data for marker in reader.FORBIDDEN_MARKERS)):
        raise RuntimeError("The ownership candidate is not the expected fixture-free ELF32 game.")
    if party.symbols(candidate) != party.symbols(baseline) | ADDED_SYMBOLS:
        raise RuntimeError("The ownership candidate adds symbols outside the reviewed home API.")


def validate_linkage(source):
    checks = {
        "hollowdeep_home.o": {"hd_home_read", "hd_home_owner", "hd_home_directory", "hd_home_vault_list",
                              "hd_home_travel_ready", "hd_home_purchase", "hd_home_guest_change",
                              "hd_home_deposit", "hd_home_withdraw", "hd_store_save_live_player"},
        "atomic_player_snapshot.o": {"hd_home_blocks_save"},
        "room.o": {"hd_home_resolve_entry", "hd_home_view_allowed", "hd_home_pending_reload"},
        "player.o": {"hd_home_prepare_login", "hd_home_pending_reload"},
        "command1.o": {"hd_home_command_guard", "hd_home_pending_reload"},
        "io.o": {"hd_home_forget", "hd_home_pending_reload", "hd_home_is_room"},
        "hd79_breath_travel_runtime.o": {"hd_home_precommit_allowed"},
        "hd_necro_skeleton.o": {"hd_home_pending_reload"},
        "hd_conjure_runtime.o": {"hd_home_pending_reload"},
    }
    for name, required in checks.items():
        found = previous.undefined_symbols(source / name)
        if not required <= found:
            raise RuntimeError(f"A required native ownership boundary did not compile: {name}")
        if name == "hollowdeep_home.o" and "save_ply" in found:
            raise RuntimeError("The home handler linked the nontransactional save path.")


def verify_rooms(output):
    original = party.support.regular(output / APPROACH_INPUT)
    if digest(original) != rooms.APPROACH_SHA256:
        raise RuntimeError("The staged public approach input changed.")
    expected = {"rooms/r02034": rooms.patch_approach(original)}
    expected.update({f"rooms/r{number:05d}": rooms.fresh_room(number) for number in range(8500, 8565)})
    if set(expected) != ROOM_PATHS:
        raise RuntimeError("The ownership room inventory changed.")
    for name, data in expected.items():
        if party.support.regular(output / name) != data:
            raise RuntimeError("A housing room differs from its reviewed deterministic template.")


def stage(world, output, parent):
    world = world.resolve(strict=True)
    if output.exists() or output.is_symlink() or world == output.resolve() or world in output.resolve().parents:
        raise RuntimeError("Use a new protected candidate directory outside the live world.")
    commit, reviewed = reviewed_inputs(parent)
    baseline = {name: party.hash_at(world, name) for name in sorted(TARGETS)}
    if baseline[BINARY] != BASELINE_BINARY:
        raise RuntimeError("The current release file differs from the verified home-reader binary.")
    if any(baseline[name] is not None for name in NEW_TARGETS):
        raise RuntimeError("An ownership module, help file or reserved home room already exists.")
    if any(baseline[name] is None for name in TARGETS - NEW_TARGETS):
        raise RuntimeError("A required ownership baseline file is missing.")
    snapshot = previous.snapshot_source(world)
    inputs = check_source_inventory(snapshot)
    edited = transformations(snapshot)
    world_updates, world_inputs = rooms.plan_world_update(world)
    if set(world_updates) != ROOM_PATHS or world_inputs != {"rooms/r02034": rooms.APPROACH_SHA256}:
        raise RuntimeError("Unexpected ownership world plan.")
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    for name, data in edited.items():
        (source / name).write_bytes(data)
    for name in NEW_MODULES:
        (source / name).write_bytes(reviewed[f"engine/extensions/{name}"])
    for name, data in {**world_updates, **{f"help/{name}": reviewed[f"engine/extensions/{name}"]
                                         for name in HELP_NAMES}}.items():
        destination = output / name
        destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        destination.write_bytes(data)
    original = output / APPROACH_INPUT
    original.parent.mkdir(mode=0o700, parents=True)
    original.write_bytes(party.support.regular(world / "rooms/r02034"))
    verify_rooms(output)
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(name + "=1" for name in party.FLAGS), "frp.new"],
                       stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)
    validate_binary(output / BINARY, world / BINARY)
    validate_linkage(source)
    manifest = {
        "format": FORMAT, "parent_commit": parent, "source_commit": commit,
        "reader_manifest_sha256": PREVIOUS_PAYLOAD,
        "baseline_source_digest": BASELINE_SOURCE_DIGEST,
        "reviewed_files": {name: digest(data) for name, data in reviewed.items()},
        "source_inputs": inputs, "native_source_pins": LIVE_SOURCE_PINS,
        "candidate_source_inputs": previous.source_hashes(previous.snapshot_source(output)),
        "world_inputs": world_inputs, "baseline": baseline,
        "candidate": {name: party.hash_at(output, name) for name in sorted(TARGETS)},
    }
    if previous.source_hashes(previous.snapshot_source(world)) != inputs:
        raise RuntimeError("The live native source changed during the ownership build.")
    if rooms.plan_world_update(world) != (world_updates, world_inputs):
        raise RuntimeError("The world changed during the ownership build.")
    if any(party.hash_at(world, name) != value for name, value in baseline.items()):
        raise RuntimeError("An ownership baseline target changed during the build.")
    serialized = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    (output / "manifest.json").write_bytes(serialized)
    print("PRIVATE HOME OWNERSHIP CANDIDATE", digest(serialized), flush=True)
    return manifest


def tested_manifest(output, checksum):
    if not re.fullmatch(r"[0-9a-f]{64}", checksum or ""):
        raise RuntimeError("Supply the privately replayed ownership manifest checksum.")
    raw = party.support.regular(output / "manifest.json")
    if digest(raw) != checksum:
        raise RuntimeError("The ownership manifest differs from its tested checksum.")
    manifest = json.loads(raw)
    if (not isinstance(manifest, dict) or set(manifest) != MANIFEST_FIELDS or
            manifest.get("format") != FORMAT or manifest.get("parent_commit") != PARENT or
            manifest.get("reader_manifest_sha256") != PREVIOUS_PAYLOAD or
            manifest.get("baseline_source_digest") != BASELINE_SOURCE_DIGEST or
            manifest.get("native_source_pins") != LIVE_SOURCE_PINS or
            manifest.get("world_inputs") != {"rooms/r02034": rooms.APPROACH_SHA256} or
            not re.fullmatch(r"[0-9a-f]{40}", manifest.get("source_commit", ""))):
        raise RuntimeError("The ownership manifest provenance differs from this adapter.")
    baseline, candidate = manifest.get("baseline", {}), manifest.get("candidate", {})
    reviewed, inputs = manifest.get("reviewed_files", {}), manifest.get("source_inputs", {})
    if (not all(isinstance(value, dict) for value in (baseline, candidate, reviewed, inputs)) or
            set(baseline) != TARGETS or set(candidate) != TARGETS or set(reviewed) != REVIEWED_PATHS or
            baseline[BINARY] != BASELINE_BINARY or baseline["rooms/r02034"] != rooms.APPROACH_SHA256 or
            inventory_digest(inputs) != BASELINE_SOURCE_DIGEST):
        raise RuntimeError("The ownership manifest inventories changed.")
    for name in TARGETS:
        before = baseline[name]
        if ((name in NEW_TARGETS and before is not None) or
                (name not in NEW_TARGETS and (not isinstance(before, str) or
                                             not re.fullmatch(r"[0-9a-f]{64}", before))) or
                not isinstance(candidate[name], str) or not re.fullmatch(r"[0-9a-f]{64}", candidate[name]) or
                party.hash_at(output, name) != candidate[name]):
            raise RuntimeError("An ownership target differs from the tested inventory.")
    for name, expected in LIVE_SOURCE_PINS.items():
        if baseline[f"src_3.00/{name}"] != expected or inputs[f"src_3.00/{name}"] != expected:
            raise RuntimeError("The native ownership pins differ from its baseline inventory.")
    for name, expected in reviewed.items():
        if not isinstance(expected, str) or digest(party.support.regular(ROOT / name)) != expected:
            raise RuntimeError("The reviewed ownership implementation changed after replay.")
    for name in NEW_MODULES + HELP_NAMES:
        relative = f"help/{name}" if name in HELP_NAMES else f"src_3.00/{name}"
        if candidate[relative] != reviewed[f"engine/extensions/{name}"]:
            raise RuntimeError("A staged ownership module differs from its reviewed public source.")
    staged = previous.source_hashes(previous.snapshot_source(output))
    expected = dict(inputs)
    expected.update({f"src_3.00/{name}": candidate[f"src_3.00/{name}"]
                     for name in PATCHED_MODULES + NEW_MODULES})
    if staged != manifest.get("candidate_source_inputs") or staged != expected:
        raise RuntimeError("The complete candidate source changed after replay.")
    verify_rooms(output)
    return manifest


def check_previous_release():
    party.support.protected_dir(PREVIOUS_JOURNAL.parent)
    record = json.loads(party.support.regular(PREVIOUS_JOURNAL))
    if record.get("status") != "complete" or record.get("payload_sha256") != PREVIOUS_PAYLOAD:
        raise RuntimeError("The previous home-reader activation is not the reviewed complete release.")


def activate(output, checksum, helpers):
    manifest = tested_manifest(output, checksum)

    def verify_world(world):
        check_previous_release()
        snapshot = previous.snapshot_source(world)
        if check_source_inventory(snapshot) != manifest["source_inputs"]:
            raise RuntimeError("The native source changed after ownership was staged.")
        for name, data in transformations(snapshot).items():
            if party.support.regular(output / "src_3.00" / name) != data:
                raise RuntimeError("An ownership transformation differs from the reviewed input.")
        updates, inputs = rooms.plan_world_update(world)
        if inputs != manifest["world_inputs"] or set(updates) != ROOM_PATHS:
            raise RuntimeError("The ownership world baseline changed.")
        if any(party.support.regular(output / name) != data for name, data in updates.items()):
            raise RuntimeError("A staged housing room differs from the current reviewed plan.")

    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=BASELINE_BINARY,
                   journal="home-ownership", allow_existing_clans=True, verify_world=verify_world)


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
