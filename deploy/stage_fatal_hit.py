"""Build and verify the native-only fatal-hit correction against Item Marks."""
import argparse
import json
from pathlib import Path
import subprocess

import fatal_hit
import test_oceancrest_beginner_hunts as trail

items = trail.load("fatal_hit_items", trail.HERE / "stage-item-marks.py")
party = items.party
support = party.support
SOURCE = "src_3.00/combat.c"
BINARY = items.BINARY
TARGETS = {SOURCE, BINARY}
PARENT = "c61baaf3ec48582bdc066fe67397c7a98d0f6afe9b9fbc52029b3ee2f2dd7723"
BASE = "af6d8568430c44997d38449cec88e6fdfd77359ebaa473d1de0b61d834fb9568"
WORLD = Path("/srv/hollowdeep/world")


def inputs(world, parent):
    raw = support.regular(parent)
    if support.digest(raw) != PARENT:
        raise ValueError("Unexpected predecessor")
    snap = items.verify_world(world, json.loads(raw))
    original = snap["combat.c"].decode("latin1")
    snap["combat.c"] = fatal_hit.transform(original).encode("latin1")
    return snap


def fingerprint(root):
    return {k: party.hash_at(root, k) for k in sorted(TARGETS)}


def verify(world, parent, candidate):
    snap = inputs(world, parent)
    actual = items.sources.snapshot_source(candidate)
    if actual != snap:
        raise RuntimeError("Unexpected staged sources")
    items.validate_binary(candidate / BINARY, world / BINARY)
    return {"baseline": fingerprint(world), "candidate": fingerprint(candidate),
            "candidate_source_inputs": items.sources.source_hashes(snap), "parent": PARENT}


def stage(parent, output):
    if output.exists() or output.is_symlink() or WORLD in output.parents:
        raise ValueError("Use a new private directory")
    snapshot = inputs(WORLD, parent)
    fatal_hit.regression(support.regular(WORLD / SOURCE).decode("latin1"), flags=("-m32",))
    output.mkdir(mode=0o700)
    src = output / "src_3.00"
    src.mkdir(mode=0o700)
    for name, data in snapshot.items():
        (src / name).write_bytes(data)
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(src), *(f+"=1" for f in party.FLAGS),
                        "frp.new"], check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    manifest = verify(WORLD, parent, output)
    raw = (json.dumps(manifest, sort_keys=True, indent=2)+"\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print(support.digest(raw), manifest["candidate"][BINARY])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    stage(args.parent, args.output.resolve())
