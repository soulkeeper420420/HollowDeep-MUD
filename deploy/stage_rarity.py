"""Stage the native Oceancrest rarity update against the hunting loot build."""
import argparse
import json
from pathlib import Path
import subprocess

from stage_fatal_hit import BINARY, WORLD, items, party, support

from rarity_hooks import MODULES, patch

PARENT = "0658118efccbe2220b43759887f4aac4e05e44e6aa3f9aa230384c06052fc439"
BASE = "b06120f992c0eb636687ac309021cb3e27be1f00234da518c418c0a8a410da89"
TARGETS = {BINARY, *("src_3.00/" + name for name in MODULES)}


def inputs(world, parent):
    raw = support.regular(parent)
    if support.digest(raw) != PARENT:
        raise ValueError("Wrong parent manifest")
    snap = items.verify_world(world, json.loads(raw))
    for name in MODULES:
        snap[name] = patch(name, snap[name].decode("latin1")).encode("latin1")
    return snap


def manifest(world, parent, output):
    snapshot = inputs(world, parent)
    if items.sources.snapshot_source(output) != snapshot:
        raise ValueError("Source mismatch")
    items.validate_binary(output / BINARY, world / BINARY)
    def hashes(root):
        return {k: party.hash_at(root, k) for k in TARGETS}
    return dict(baseline=hashes(world), candidate=hashes(output), parent=PARENT,
                candidate_source_inputs=items.sources.source_hashes(snapshot))


def stage(parent, output):
    if output.exists() or WORLD in output.parents:
        raise ValueError("Use a new private directory")
    snapshot = inputs(WORLD, parent)
    output.mkdir(mode=0o700)
    src = output / "src_3.00"
    src.mkdir(mode=0o700)
    for name, data in snapshot.items():
        (src / name).write_bytes(data)
    with (output / "build.log").open("xb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(src), *(f+"=1" for f in party.FLAGS),
                        "frp.new"], check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    result = manifest(WORLD, parent, output)
    raw = (json.dumps(result, sort_keys=True, indent=2)+"\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print(support.digest(raw), result["candidate"][BINARY])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    stage(args.parent, args.output.resolve())
