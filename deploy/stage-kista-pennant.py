#!/usr/bin/env python3
"""Package the Kista pennant quest for the live expedition engine."""
import argparse
import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREVIOUS = "0f32106f6338eca77464ae2d11208bac1af971cf"
BINARY = "src_3.00/frp.new"
BASELINE_BINARY = "0ea9ed4972788c60a51972d5ecba7e5f24b6c3de746e7185afcee321de48000b"
TARGETS = {BINARY, "src_3.00/hollowdeep.c", "help/help.86"}
spec = importlib.util.spec_from_file_location("party_release", ROOT / "deploy/stage-party-clans.py")
party = importlib.util.module_from_spec(spec)
spec.loader.exec_module(party)


def check_world(world):
    rooms = world / "rooms"
    if rooms.is_symlink() or not rooms.is_dir():
        raise RuntimeError("The native rooms directory is not available.")
    for room in (2002, *range(8940, 8947)):
        party.support.regular(rooms / f"r{room:05d}")


def stage(world, output):
    if output.exists() or world in output.resolve().parents:
        raise RuntimeError("Use a new private staging directory outside the live world.")
    check_world(world)
    baseline = {path: party.hash_at(world, path) for path in sorted(TARGETS)}
    if baseline[BINARY] != BASELINE_BINARY or not all(baseline.values()):
        raise RuntimeError("The native engine or quest files differ from the expected release.")

    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    live = world / "src_3.00"
    for path in live.iterdir():
        if path.name == "Makefile" or path.suffix in (".c", ".h", ".inc", ".S"):
            (source / path.name).write_bytes(party.support.regular(path))
    patch = subprocess.check_output(["git", "-C", str(ROOT), "diff", "-U1", PREVIOUS,
                                     "--", "engine/extensions/hollowdeep.c"])
    if not patch:
        raise RuntimeError("The reviewed quest source patch is missing.")
    subprocess.run(["patch", "--batch", "--forward", "--fuzz=0", "-p3", "-d", str(source)],
                   input=patch, check=True)
    (output / "help").mkdir(mode=0o700)
    shutil.copyfile(party.EXTENSIONS / "help.86", output / "help/help.86")

    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(name + "=1" for name in party.FLAGS), "frp.new"],
                       check=True, stdout=log, stderr=subprocess.STDOUT, timeout=180)
    candidate = output / BINARY
    if (not candidate.read_bytes().startswith(b"\x7fELF\x01") or
            party.symbols(candidate) != party.symbols(live / "frp.new")):
        raise RuntimeError("The candidate format or public symbols differ.")
    if any(party.hash_at(world, name) != digest for name, digest in baseline.items()):
        raise RuntimeError("Live inputs changed during staging.")
    manifest = {"baseline": baseline, "candidate": {name: party.hash_at(output, name) for name in sorted(TARGETS)}}
    data = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(data)
    print("PRIVATE KISTA PENNANT CANDIDATE", party.support.digest(data), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--apply", nargs=2, metavar=("TESTED_SHA256", "REVIEWED_HELPERS"))
    args = parser.parse_args()
    if not args.apply:
        stage(args.world.resolve(strict=True), args.output)
        return
    checksum, helpers = args.apply
    if not re.fullmatch("[a-f0-9]{64}", checksum):
        parser.error("Supply the checksum verified in the private native replay.")
    party.activate(args.output, checksum, Path(helpers), targets=TARGETS,
                   baseline_binary=BASELINE_BINARY, journal="kista-pennant",
                   allow_existing_clans=True, verify_world=check_world)


if __name__ == "__main__":
    main()
