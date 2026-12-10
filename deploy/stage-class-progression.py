#!/usr/bin/env python3
"""Stage class guidance and transactional scroll learning on the reviewed live engine.

Staging only writes a fresh private candidate directory. Activate only after the
candidate identified by its manifest checksum passes the private native replay.
The existing native activation helper owns the empty-server, backup and rollback
checks; this adapter never installs a different helper or changes its hash pins.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[1]
PARENT = "9e18be381d1cb95ee579f8a49ad32e15bd43dde7"
BASELINE_BINARY = "d55adba2de7e5678d371db246b9c79db2d3e28cb3ae8e668cc5f40646a5b8764"
BINARY = "src_3.00/frp.new"
NEW_MODULES = ("hollowdeep_learning.c", "hollowdeep_learning.h")
PATCHED_MODULES = ("Makefile", "magic1.c", "hollowdeep.c")
HELP_NAMES = ("help.39", "help.46", "help.85", "help.91")
ADDED_SYMBOLS = {"hd_study", "hd_scrolls"}
TARGETS = {BINARY, *(f"src_3.00/{name}" for name in NEW_MODULES + PATCHED_MODULES),
           *(f"help/{name}" for name in HELP_NAMES)}
NEW_TARGETS = {f"src_3.00/{name}" for name in NEW_MODULES}
REVIEWED_PATHS = {f"engine/extensions/{name}" for name in (*NEW_MODULES, "hollowdeep.c", *HELP_NAMES)}
FORMAT = "hollowdeep-class-progression-v1"
FORBIDDEN_MARKERS = (b"adfixture", b"hd79_ad_four_store_test_award", b"HD79_AD_SPAWN_FAIL")

# The complete 2,171-byte study() function read from the verified live source.
# Match its exact signature, length and SHA-256, not a regex-selected function
# body. Any host-local modification therefore stops staging before compilation.
STUDY_START = b"int study(ply_ptr, cmnd)\ncreature    *ply_ptr;\ncmd     *cmnd;\n{\n"
STUDY_LENGTH = 2171
STUDY_SHA256 = "35e6d803d2528a78185c35a20cf01d1ea59d57f3402ab76a1ef99fb4db7a5c90"
STUDY_WRAPPER = (STUDY_START + b"    return hd_study(ply_ptr, cmnd);\n}\n\n")

spec = importlib.util.spec_from_file_location("class_progression_party_release", ROOT / "deploy/stage-party-clans.py")
party = importlib.util.module_from_spec(spec)
spec.loader.exec_module(party)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def source_name(name):
    path = Path(name)
    return (path.name == name and name not in (".", "..") and
            (name == "Makefile" or path.suffix in (".c", ".h", ".inc", ".S")))


def git(*arguments):
    return subprocess.check_output(["git", "-C", str(ROOT), *arguments])


def reviewed_inputs(parent):
    if not re.fullmatch(r"[0-9a-f]{40}", parent or "") or parent != PARENT:
        raise RuntimeError("Supply the exact reviewed parent commit for this release.")
    if git("rev-parse", "--verify", parent + "^{commit}").decode().strip() != parent:
        raise RuntimeError("The reviewed parent commit is not available in this checkout.")
    if git("status", "--porcelain", "--untracked-files=normal").strip():
        raise RuntimeError("Use a clean checkout of the reviewed release commit.")
    commit = git("rev-parse", "HEAD").decode().strip()
    subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor", parent, commit], check=True)
    changed = set(git("diff", "--no-renames", "--name-only", parent, commit,
                      "--", "engine/extensions/").decode().splitlines())
    if not changed or not changed <= REVIEWED_PATHS:
        raise RuntimeError("The release changes unexpected native extension paths.")
    patch = git("diff", "--no-ext-diff", "--no-textconv", "--no-renames", "-U1", parent,
                commit, "--", "engine/extensions/hollowdeep.c")
    if not patch:
        raise RuntimeError("The reviewed class-guidance source patch is missing.")
    files = {name: git("show", f"{commit}:engine/extensions/{name}")
             for name in (*NEW_MODULES, *HELP_NAMES)}
    if any(not data for data in files.values()):
        raise RuntimeError("A reviewed native module or help file is empty.")
    return commit, patch, files


def patch_study(data):
    if data.count(STUDY_START) != 1:
        raise RuntimeError("The native study function signature differs from the reviewed source.")
    offset = data.index(STUDY_START)
    if digest(data[offset:offset + STUDY_LENGTH]) != STUDY_SHA256:
        raise RuntimeError("The complete native study function differs from the reviewed checksum.")
    anchor = b'#include "mextern.h"\n'
    if data.count(anchor) != 1 or b'"hollowdeep_learning.h"' in data:
        raise RuntimeError("The native magic include boundary changed.")
    patched = data[:offset] + STUDY_WRAPPER + data[offset + STUDY_LENGTH:]
    return patched.replace(anchor, anchor + b'#include "hollowdeep_learning.h"\n', 1)


def patch_makefile(data):
    anchor = b"frp.new: $(OBJECTS)"
    if data.count(anchor) != 1 or b"hollowdeep_learning.o" in data:
        raise RuntimeError("The native object-list boundary changed.")
    return data.replace(anchor, b"OBJECTS += hollowdeep_learning.o\n\n" + anchor, 1)


def check_aliases(data):
    expected = ((b"study", b"39", b"study"), (b"learn", b"39", b"study"),
                (b"train", b"46", b"train"), (b"hclass", b"85", b"hclass"),
                (b"spells", b"91", b"spells"), (b"spell", b"91", b"spells"))
    for name, number, handler in expected:
        entries = re.findall(rb'\{\s*"' + name + rb'"\s*,\s*' + number + rb'\s*,\s*' + handler + rb'\s*\}', data)
        if len(entries) != 1:
            raise RuntimeError("An existing class, training or spell command registration changed.")


def snapshot_source(world):
    source = world / "src_3.00"
    if source.is_symlink() or not source.is_dir():
        raise RuntimeError("The native source directory is not available.")
    return {path.name: party.support.regular(path) for path in sorted(source.iterdir())
            if source_name(path.name)}


def source_hashes(snapshot):
    return {f"src_3.00/{name}": digest(data) for name, data in snapshot.items()}


def validate_binary(candidate, baseline):
    data = party.support.regular(candidate)
    if (len(data) < 20 or data[:7] != b"\x7fELF\x01\x01\x01" or data[18:20] != b"\x03\x00"
            or any(marker in data for marker in FORBIDDEN_MARKERS)):
        raise RuntimeError("The candidate is not the expected ELF32 engine or contains test fixtures.")
    if party.symbols(candidate) != party.symbols(baseline) | ADDED_SYMBOLS:
        raise RuntimeError("Native public symbols differ outside the two reviewed learning handlers.")


def undefined_symbols(path):
    party.support.regular(path)
    data = subprocess.check_output(["nm", "-u", str(path)], text=True)
    return {row.split()[-1] for row in data.splitlines() if row.split()}


def validate_native_learning(source):
    references = undefined_symbols(source / "hollowdeep_learning.o")
    if "hd_store_save_live_player" not in references or "save_ply" in references:
        raise RuntimeError("The learning object did not compile against the native transactional player store.")


def check_live_source(world, expected):
    if source_hashes(snapshot_source(world)) != expected:
        raise RuntimeError("Live native source changed after the candidate was staged.")


def stage(world, output, parent):
    world = world.resolve(strict=True)
    if output.exists() or output.is_symlink() or world == output.resolve() or world in output.resolve().parents:
        raise RuntimeError("Use a new private staging directory outside the live world.")
    commit, patch, reviewed = reviewed_inputs(parent)
    baseline = {name: party.hash_at(world, name) for name in sorted(TARGETS)}
    if baseline[BINARY] != BASELINE_BINARY:
        raise RuntimeError("The native engine differs from the reviewed current release.")
    if any(baseline[name] is not None for name in NEW_TARGETS):
        raise RuntimeError("A new learning module already exists in the live source.")
    if any(baseline[name] is None for name in TARGETS - NEW_TARGETS):
        raise RuntimeError("An expected native source or existing help file is missing.")
    snapshot = snapshot_source(world)
    check_aliases(snapshot.get("global.c", b""))
    if "hd_player_store.h" not in snapshot:
        raise RuntimeError("The current native transactional player-store header is missing.")
    # Validate both replacements before creating any candidate files.
    magic = patch_study(snapshot["magic1.c"])
    makefile = patch_makefile(snapshot["Makefile"])
    inputs = source_hashes(snapshot)

    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    subprocess.run(["patch", "--batch", "--forward", "--fuzz=0", "-p3", "-d", str(source)],
                   input=patch, check=True, timeout=30)
    (source / "magic1.c").write_bytes(magic)
    (source / "Makefile").write_bytes(makefile)
    for name in NEW_MODULES:
        (source / name).write_bytes(reviewed[name])
    (output / "help").mkdir(mode=0o700)
    for name in HELP_NAMES:
        (output / "help" / name).write_bytes(reviewed[name])
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(name + "=1" for name in party.FLAGS), "frp.new"],
                       check=True, stdout=log, stderr=subprocess.STDOUT, timeout=180)
    validate_binary(output / BINARY, world / BINARY)
    validate_native_learning(source)
    check_live_source(world, inputs)
    if any(party.hash_at(world, name) != checksum for name, checksum in baseline.items()):
        raise RuntimeError("Live release inputs changed during staging.")
    manifest = {"format": FORMAT, "parent_commit": parent, "source_commit": commit,
                "source_patch_sha256": digest(patch), "source_inputs": inputs,
                "baseline": baseline,
                "candidate": {name: party.hash_at(output, name) for name in sorted(TARGETS)}}
    serialized = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(serialized)
    print("PRIVATE CLASS PROGRESSION CANDIDATE", digest(serialized), flush=True)
    return manifest


def tested_manifest(output, checksum):
    if not re.fullmatch(r"[0-9a-f]{64}", checksum or ""):
        raise RuntimeError("Supply the manifest checksum verified in the private native replay.")
    raw = party.support.regular(output / "manifest.json")
    if digest(raw) != checksum:
        raise RuntimeError("The candidate manifest differs from the privately tested checksum.")
    manifest = json.loads(raw)
    if (manifest.get("format") != FORMAT or manifest.get("parent_commit") != PARENT or
            not re.fullmatch(r"[0-9a-f]{40}", manifest.get("source_commit", "")) or
            not re.fullmatch(r"[0-9a-f]{64}", manifest.get("source_patch_sha256", ""))):
        raise RuntimeError("The candidate release provenance differs from this adapter.")
    baseline, candidate, inputs = (manifest.get(name, {}) for name in ("baseline", "candidate", "source_inputs"))
    if not all(isinstance(value, dict) for value in (baseline, candidate, inputs)):
        raise RuntimeError("The candidate manifest has invalid file inventories.")
    if set(baseline) != TARGETS or set(candidate) != TARGETS or baseline[BINARY] != BASELINE_BINARY:
        raise RuntimeError("The candidate release file list or native baseline changed.")
    for name, value in baseline.items():
        if ((name in NEW_TARGETS and value is not None) or
                (name not in NEW_TARGETS and not isinstance(value, str)) or
                (value is not None and not re.fullmatch(r"[0-9a-f]{64}", value))):
            raise RuntimeError("The baseline inventory contains an unexpected file or hash.")
    if not inputs or any(Path(name).parent != Path("src_3.00") or not source_name(Path(name).name)
                         or not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)
                         for name, value in inputs.items()):
        raise RuntimeError("The native source inventory contains an unexpected path or hash.")
    for name in PATCHED_MODULES:
        if inputs.get(f"src_3.00/{name}") != baseline[f"src_3.00/{name}"]:
            raise RuntimeError("The native source inventory does not match the release baseline.")
    if any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)
           or party.hash_at(output, name) != value for name, value in candidate.items()):
        raise RuntimeError("Candidate files differ from the privately tested manifest.")
    return manifest


def activate(output, checksum, helpers):
    manifest = tested_manifest(output, checksum)
    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=BASELINE_BINARY,
                   journal="class-progression", allow_existing_clans=True,
                   verify_world=lambda world: check_live_source(world, manifest["source_inputs"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("stage")
    prepare.add_argument("world", type=Path)
    prepare.add_argument("output", type=Path)
    prepare.add_argument("--parent", required=True, help="Exact reviewed parent Git commit")
    publish = commands.add_parser("apply")
    publish.add_argument("output", type=Path)
    publish.add_argument("checksum", help="Manifest SHA-256 verified by the private native replay")
    publish.add_argument("helpers", type=Path)
    args = parser.parse_args()
    if args.command == "stage":
        stage(args.world, args.output, args.parent)
    else:
        activate(args.output, args.checksum, args.helpers)


if __name__ == "__main__":
    main()
