#!/usr/bin/env python3
"""Stage administrator-only native room tools on the current live build."""
import argparse
import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("party_release", ROOT / "deploy/stage-party-clans.py")
party = importlib.util.module_from_spec(spec)
spec.loader.exec_module(party)

BASELINE = "c30efe0eee7d38ec16b88174e3a704335605bcd309fe1ce01611e8ba15441417"
PREVIOUS = "649dcb95513072ffccf065be2c5784866581314b"
MODULES = ("hollowdeep_build.c", "hollowdeep_ranges.c", "hollowdeep_help.c")
HELP = ("help.92", "help.93")
TARGETS = {f"src_3.00/{name}" for name in (*MODULES, "frp.new")} | {f"help/{name}" for name in HELP}


def stage(world, output):
    if world in output.resolve().parents or output.exists():
        raise RuntimeError("Expected a new staging directory outside the live world.")
    baseline = {name: party.hash_at(world, name) for name in sorted(TARGETS)}
    if baseline["src_3.00/frp.new"] != BASELINE:
        raise RuntimeError("Live executable differs from the reviewed predecessor.")
    source = output / "src_3.00"
    output.mkdir(mode=0o700)
    source.mkdir(mode=0o700)
    live = world / "src_3.00"
    for path in live.iterdir():
        if path.name == "Makefile" or path.suffix in (".c", ".h", ".inc", ".S"):
            (source / path.name).write_bytes(party.support.regular(path))

    # Apply only the reviewed role checks. Keep live-only commands and features.
    patch = subprocess.check_output(["git", "-C", str(ROOT), "diff", "-U1", PREVIOUS,
                                    "--", *(f"engine/extensions/{name}" for name in MODULES)])
    if not patch:
        raise RuntimeError("The reviewed role changes are missing.")
    subprocess.run(["patch", "--batch", "--forward", "--fuzz=0", "-p3",
                    "-d", str(source)], input=patch, check=True)
    (output / "help").mkdir(mode=0o700)
    for name in HELP:
        shutil.copyfile(party.EXTENSIONS / name, output / "help" / name)
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(name + "=1" for name in party.FLAGS), "frp.new"],
                       check=True, stdout=log, stderr=subprocess.STDOUT, timeout=180)
    candidate = source / "frp.new"
    if not candidate.read_bytes().startswith(b"\x7fELF\x01") or party.symbols(candidate) != party.symbols(live / "frp.new"):
        raise RuntimeError("Existing native feature set differs.")
    if any(party.hash_at(world, key) != digest for key, digest in baseline.items()):
        raise RuntimeError("Live files changed while staging.")
    manifest = {"baseline": baseline, "candidate": {key: party.hash_at(output, key) for key in sorted(TARGETS)}}
    data = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(data)
    print("PRIVATE ADMIN BUILD CANDIDATE", party.support.digest(data), flush=True)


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
        parser.error("Supply the verified native candidate checksum.")
    party.activate(args.output, checksum, Path(helpers), targets=TARGETS, baseline_binary=BASELINE,
                   journal="admin-build", allow_existing_clans=True)


if __name__ == "__main__":
    main()
