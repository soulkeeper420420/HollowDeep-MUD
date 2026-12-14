"""Verify a pinned private replay. Only --apply invokes the locked native installer."""
import argparse
import json
from pathlib import Path
import tempfile

from test_oceancrest_beginner_hunts import HERE, load, stage

party = load("trail_party", HERE / "stage-party-clans.py")
support = party.support
BINARY = "src_3.00/frp.new"


def check_receipt(raw, digest, manifest, binary):
    if support.digest(raw) != digest or json.loads(raw) != {
        "status": "passed", "manifest": manifest, "binary": binary
    }:
        raise ValueError("Expected the reviewed private replay for this world and executable")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("candidate", "receipt", "helpers"):
        p.add_argument(name, type=Path)
    for name in ("manifest", "receipt", "binary"):
        p.add_argument("--" + name + "-sha256", required=True)
    p.add_argument("--apply", action="store_true")
    a = p.parse_args()
    world = Path("/srv/hollowdeep/world")
    for directory in (a.receipt.parent, a.candidate, a.helpers):
        support.protected_dir(directory)

    def verify(root):
        check_receipt(support.regular(a.receipt), a.receipt_sha256, a.manifest_sha256, a.binary_sha256)
        if support.digest(support.regular(root / BINARY)) != a.binary_sha256:
            raise ValueError("Native executable changed since replay")
        return stage.verify_candidate(root, root / "src_3.00", a.candidate, a.manifest_sha256)

    manifest = verify(world)
    if not a.apply:
        print("World and private receipt verified. No activation.")
        return

    # The standard installer also verifies and restores the server executable.
    # Include its exact, unchanged bytes on both sides of the transaction.
    with tempfile.TemporaryDirectory(dir=a.candidate.parent, prefix="trail-install-") as temp:
        bundle = Path(temp)
        for name in stage.TARGETS | {BINARY}:
            dest = bundle / name
            dest.parent.mkdir(exist_ok=True)
            dest.write_bytes(support.regular((world if name == BINARY else a.candidate) / name))
        augmented = {k: {**manifest[k], BINARY: a.binary_sha256} for k in ("baseline", "candidate")}
        raw = json.dumps(augmented, sort_keys=True).encode()
        (bundle / "manifest.json").write_bytes(raw)
        party.activate(bundle, support.digest(raw), a.helpers, targets=stage.TARGETS | {BINARY},
                       baseline_binary=a.binary_sha256, journal="oceancrest-beginners",
                       allow_existing_clans=True, verify_world=verify)


if __name__ == "__main__":
    main()
