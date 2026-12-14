"""Require a matching native bestiary replay before an empty-realm update."""
import argparse
import json
from pathlib import Path

from oceancrest_tiers import MANIFEST
from stage_bestiary import BASE, BINARY, TARGETS, WORLD, manifest, party, support
from test_oceancrest_bestiary import check


def verify(args, world):
    support.protected_dir(args.engine)
    support.protected_dir(args.replay)
    raw = support.regular(args.engine / "manifest.json")
    if support.digest(raw) != args.digest or json.loads(raw) != manifest(world, args.parent, args.engine):
        raise ValueError("Unexpected build manifest")
    binary = json.loads(raw)["candidate"][BINARY]
    receipt = support.regular(args.replay / "result.json")
    if json.loads(receipt) != dict(binary=binary, manifest=MANIFEST, status="passed", test="oceancrest-bestiary"):
        raise ValueError("Bestiary replay differs from candidate")
    return support.digest(receipt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("parent", "engine", "replay", "helpers"):
        parser.add_argument(name, type=Path)
    parser.add_argument("digest")
    parser.add_argument("--apply", metavar="REPLAY_SHA256")
    args = parser.parse_args()
    proof = verify(args, WORLD)
    print(check(args.engine / "src_3.00", ["-m32"]))
    if not args.apply:
        print(proof)
    else:
        def confirm(world):
            if verify(args, world) != args.apply:
                raise ValueError("Replay changed")
        confirm(WORLD)
        party.activate(args.engine, args.digest, args.helpers, targets=TARGETS, baseline_binary=BASE,
                       journal="oceancrest-bestiary", allow_existing_clans=True, verify_world=confirm)
