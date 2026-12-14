"""Run Oceancrest combat in a disposable jail using a pinned private executable."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from types import SimpleNamespace

import test_oceancrest_beginner_hunts as trail

home = trail.load("isolated_home", trail.HERE / "replay-home-ownership.py")
iso = home.isolation
BINARY = "src_3.00/frp.new"


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("manifest")
    parser.add_argument("binary")
    args = parser.parse_args()
    if os.getuid() or os.getpid() != 1:
        raise RuntimeError("Launch with unshare --mount --net --pid --fork --kill-child=KILL --mount-proc")
    subprocess.run(["mount", "--make-rprivate", "/"], check=True)
    iso.loopback()
    if {n for _, n in socket.if_nameindex()} != {"lo"}:
        raise RuntimeError("Expected isolated loopback")
    world = Path("/srv/hollowdeep/world")
    source = world / "src_3.00"
    output = args.output.resolve()
    candidate = args.candidate.resolve(strict=True)
    iso.safe_output(output, candidate)
    if iso.digest(iso.regular(world / BINARY)) != args.binary:
        raise RuntimeError("Unexpected native build")
    manifest = trail.stage.verify_candidate(world, source, candidate, args.manifest)
    output.mkdir(mode=0o700, exist_ok=False)
    reader = output / "reader"
    subprocess.run(["gcc", "-m32", "-std=gnu99", "-DTRAIL_REPLAY", "-I", str(source),
                    str(trail.HERE / "oceancrest-native-records.c"), str(source / "compress.o"),
                    "-o", str(reader)], check=True)
    # No player, clan or staff records enter the disposable server.
    root = home.prepare_rootfs(world, reader, output, SimpleNamespace(BINARY=BINARY),
                               ["rooms/r00001", "rooms/r00757", "objmon/m00", "objmon/o00"])
    for path, sha in manifest["candidate"].items():
        target = root / path
        target.write_bytes(iso.regular(candidate / path).read_bytes())
        os.chown(target, 65534, 65534)
        if iso.digest(target) != sha:
            raise RuntimeError("Candidate copy mismatch")
    if iso.digest(root / "bin/hollowdeep") != args.binary:
        raise RuntimeError("Jailed executable mismatch")
    trail.smoke(root, manifest, reader, output / "game.log", isolation=iso)
    trail.stage.verify_candidate(world, source, candidate, args.manifest)
    if iso.digest(root / "bin/hollowdeep") != args.binary:
        raise RuntimeError("Executable changed during replay")
    (output / "receipt.json").write_text(json.dumps(dict(status="passed",
        manifest=args.manifest, binary=args.binary), sort_keys=True) + "\n")
    print("PASS: exact private executable and reverified world candidate")


if __name__ == "__main__":
    run()
