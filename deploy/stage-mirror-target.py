#!/usr/bin/env python3
"""Build targeted Mirror Images from an explicitly reviewed private predecessor.

Staging only. Does not alter the live realm, original native records, or the
historical ward installers. A matching private replay and activation review
are required before installation.
"""
import argparse
import importlib.util
import json
import re
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def stage(predecessor, output, manifest_sha, spell_help_sha):
    patch = load("mirror_target", "mirror-target.py")
    native = load("item_stage", "stage-item-marks.py")
    support, sources, binary = native.party.support, native.sources, native.BINARY
    help_path = "help/spell.63"
    targets = {binary, "src_3.00/magic1.c", help_path}

    if not all(re.fullmatch(r"[0-9a-f]{64}", value) for value in (manifest_sha, spell_help_sha)):
        raise RuntimeError("Exact reviewed predecessor manifest and spell help SHA-256 are required")
    if output.is_symlink():
        raise RuntimeError("Use a fresh non-linked private candidate directory")
    predecessor = predecessor.resolve(strict=True)
    output = output.resolve()
    if output.exists() or output == predecessor or predecessor in output.parents:
        raise RuntimeError("Use a fresh candidate directory outside the predecessor")
    for directory in (predecessor, predecessor / "src_3.00", predecessor / "help"):
        support.protected_dir(directory)

    def verify_predecessor():
        raw = support.regular(predecessor / "manifest.json")
        if support.digest(raw) != manifest_sha:
            raise RuntimeError("Native predecessor manifest differs from the reviewed checksum")
        manifest = json.loads(raw)
        snapshot = sources.snapshot_source(predecessor)
        if (sources.source_hashes(snapshot) != manifest["candidate_source_inputs"] or
                native.party.hash_at(predecessor, binary) != manifest["candidate"][binary] or
                native.party.hash_at(predecessor, help_path) != spell_help_sha):
            raise RuntimeError("Predecessor source, executable or Mirror Images help differs")
        for inventory in (manifest.get("candidate", {}), manifest.get("replay_world", {})):
            if help_path in inventory and inventory[help_path] != spell_help_sha:
                raise RuntimeError("Mirror Images help disagrees with the predecessor proof")
        return snapshot, {name: native.party.hash_at(predecessor, name) for name in sorted(targets)}

    snapshot, before = verify_predecessor()
    if any(value is None for value in before.values()):
        raise RuntimeError("Missing reviewed predecessor target")
    updated = patch.transform(snapshot)
    if set(updated) != set(snapshot) or {name for name in updated if updated[name] != snapshot[name]} != {"magic1.c"}:
        raise RuntimeError("Unexpected Mirror Images native source scope")
    help_page = patch.transform_help(support.regular(predecessor / help_path).decode("latin-1"))
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    (output / "help").mkdir(mode=0o700)
    for name, data in updated.items():
        (source / name).write_bytes(data)
    (output / help_path).write_text(help_page, encoding="latin-1")
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in native.party.FLAGS), "frp.new"],
                       check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
        native.validate_binary(output / binary, predecessor / binary)
        subprocess.run([sys.executable, "-B", str(HERE / "test-mirror-target.py"),
                        "--candidate", str(predecessor)],
                       check=True, timeout=60, stdout=log, stderr=subprocess.STDOUT)
        subprocess.run([sys.executable, "-B", str(HERE / "test-voidwards.py"),
                        str(output), "--mirror5"],
                       check=True, timeout=60, stdout=log, stderr=subprocess.STDOUT)
    if verify_predecessor() != (snapshot, before):
        raise RuntimeError("Reviewed predecessor changed during staging")
    if sources.source_hashes(sources.snapshot_source(output)) != sources.source_hashes(updated):
        raise RuntimeError("Native build modified reviewed source inputs")
    manifest = {
        "baseline": before,
        "candidate": {name: native.party.hash_at(output, name) for name in sorted(targets)},
        "candidate_source_inputs": sources.source_hashes(updated),
        "predecessor_manifest": manifest_sha,
        "rooms": {}, "mirror_target": True, "mirror5": True,
        "status": "staged; isolated multiplayer replay and activation review required",
    }
    if any(value is None for value in manifest["candidate"].values()):
        raise RuntimeError("Missing staged Mirror Images target")
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    with (output / "manifest.json").open("xb") as handle:
        handle.write(raw)
    print("PRIVATE MIRROR IMAGES TARGET CANDIDATE", support.digest(raw), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("predecessor", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--predecessor-sha256", required=True)
    parser.add_argument("--spell-help-sha256", required=True)
    args = parser.parse_args()
    stage(args.predecessor, args.output, args.predecessor_sha256, args.spell_help_sha256)
