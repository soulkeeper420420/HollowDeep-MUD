"""Validate the staged native combat fix and delegate to the locked installer."""
import argparse
import json
from pathlib import Path

from oceancrest_balance_report import validate
from stage_fatal_hit import BINARY, BASE, TARGETS, WORLD, party, support, verify

TRAIL = "a7cb8b665a9f9d5944dd99fa974520f59ded609dc46746399e7165af637b6cf7"


def proofs(args, world):
    for path in (args.candidate, args.results, args.replay):
        support.protected_dir(path)
    raw = support.regular(args.candidate / "manifest.json")
    if support.digest(raw) != args.manifest_sha256:
        raise ValueError("Candidate pin mismatch")
    actual = verify(world, args.parent, args.candidate)
    if actual != json.loads(raw):
        raise ValueError("Unexpected changes in the staged release")
    binary = actual["candidate"][BINARY]
    records = []
    for path in sorted(args.results.glob("*/result.json")):
        support.protected_dir(path.parent)
        records.append(json.loads(support.regular(path)))
    validate(records, binary, TRAIL)
    replay = json.loads(support.regular(args.replay / "result.json"))
    if replay != dict(binary=binary, manifest=TRAIL, status="passed", test="oceancrest-restart"):
        raise ValueError("Restart test does not match the native build")
    return support.digest(json.dumps([records, replay], sort_keys=True).encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("parent", "candidate", "results", "replay", "helpers"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--apply", metavar="REVIEWED_PROOF_SHA256")
    args = parser.parse_args()
    if args.apply is None:
        print("Verified only. Proof SHA256:", proofs(args, WORLD))
        return

    def check(world):
        if proofs(args, world) != args.apply:
            raise ValueError("Trial or replay proof changed")

    check(WORLD)
    party.activate(args.candidate, args.manifest_sha256, args.helpers, targets=TARGETS,
                   baseline_binary=BASE, journal="fatal-hit", allow_existing_clans=True,
                   verify_world=check)


if __name__ == "__main__":
    main()
