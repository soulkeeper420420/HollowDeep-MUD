"""Verify the exact outskirts candidate and private replay before activation.

Default mode is read-only. The existing native installer owns the lock,
empty-realm check, backups and rollback. The executable is unchanged.
"""
import argparse
import json
from pathlib import Path
import re
import tempfile

import outskirts as coast

party, support = coast.party, coast.support


def receipt_for(digest, manifest):
    return dict(status="passed",manifest=digest,binary=coast.ENGINE,
                test="outskirts",routes=sorted(manifest["access"]),
                rooms=len(manifest["rows"]),
                checks=["natural-pack","melee-rewards","permanent-death-timer","single-respawn"])


def verify(world, candidate, receipt, manifest_pin, receipt_pin):
    for pin in (manifest_pin,receipt_pin):
        if not isinstance(pin,str) or not re.fullmatch(r"[0-9a-f]{64}",pin):
            raise ValueError("Expected independently reviewed SHA-256")
    support.protected_dir(candidate)
    support.protected_dir(receipt.parent)
    raw=support.regular(receipt)
    manifest=coast.verify(world,candidate,manifest_pin)
    if "streets" in manifest:
        raise ValueError("City population requires the combined private replay")
    if support.digest(raw)!=receipt_pin or json.loads(raw)!=receipt_for(manifest_pin,manifest):
        raise ValueError("Private replay does not prove the exact four-district candidate")
    if support.regular(receipt)!=raw:
        raise ValueError("Replay receipt changed")
    return manifest


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("candidate","receipt","helpers"):
        p.add_argument(name,type=Path)
    p.add_argument("--manifest-sha256",required=True)
    p.add_argument("--receipt-sha256",required=True)
    p.add_argument("--apply",action="store_true")
    a=p.parse_args()
    candidate,receipt,helpers=(path.absolute() for path in (a.candidate,a.receipt,a.helpers))
    def confirm(world):
        return verify(world,candidate,receipt,a.manifest_sha256,a.receipt_sha256)

    manifest=confirm(coast.WORLD)
    if not a.apply:
        print("Exact outskirts candidate and private replay verified. No installation.")
        return
    support.protected_dir(helpers)
    targets=set(manifest["candidate"])|{coast.BINARY}
    with tempfile.TemporaryDirectory(prefix="outskirts-install-",dir=candidate.parent) as tmp:
        bundle=Path(tmp)
        for name in sorted(targets):
            source=(coast.WORLD if name==coast.BINARY else candidate)/name
            dest=bundle/name
            dest.parent.mkdir(exist_ok=True)
            dest.write_bytes(support.regular(source))
        augmented={key:{**manifest[key],coast.BINARY:coast.ENGINE} for key in ("baseline","candidate")}
        raw=json.dumps(augmented,sort_keys=True).encode()
        (bundle/"manifest.json").write_bytes(raw)
        def verify_world(world):
            if confirm(world)!=manifest:
                raise ValueError("Reviewed world changed")
        party.activate(bundle,support.digest(raw),helpers,targets=targets,
                       baseline_binary=coast.ENGINE,journal="oceancrest-outskirts",
                       allow_existing_clans=True,verify_world=verify_world)


if __name__=="__main__":
    main()
