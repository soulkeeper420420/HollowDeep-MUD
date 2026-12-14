"""Stage the native Oceancrest reward table against the starter-kit build."""
import argparse
import json
from pathlib import Path
import subprocess

from stage_fatal_hit import BINARY, WORLD, items, party, support

PARENT = "05c9efdb0da1b2dba2f0f27e8fd79d0d8f91b2b08b00d7899335f35c5ca2d444"
BASE = "b835a57a2e5f9143a0ffb10cfc9f9853d06cf5cfb7b568c53a814399031257fa"
TARGETS = {BINARY, "src_3.00/creature.c"}


def transform(data):
    header = b'#include "hd_elemental_loot.inc"'
    death = b'hd_artifact_boss_defeated(crt_ptr, att_ptr);'
    if data.count(header) != 1 or data.count(death) != 1 or b"coast_drop" in data:
        raise ValueError("Unexpected monster death hooks")
    extra = Path(__file__).with_name("oceancrest_loot.inc").read_bytes()
    return data.replace(header, header+b"\n"+extra).replace(
        death, death+b"\n        coast_drop(crt_ptr, att_ptr);")


def inputs(world, parent):
    raw = support.regular(parent)
    if support.digest(raw) != PARENT:
        raise ValueError("Wrong parent manifest")
    snap = items.verify_world(world, json.loads(raw))
    snap["creature.c"] = transform(snap["creature.c"])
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
