#!/usr/bin/env python3
"""Stage the report display update against the verified native report release."""
import argparse
import importlib.util
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREVIOUS = "2778c2ba058347801f81b030646605ea82af3255"
BASELINE = {
    "src_3.00/frp.new": "846304a0bba50b23b336f143e2cd700183132642d4ada5a4ff5d1f4624b1e40e",
    "src_3.00/hollowdeep.c": "d64090456cf74ba1e4e98e5435307a4bd27a481c2b91694e6854ad979b77394c",
}
spec = importlib.util.spec_from_file_location("party_release", ROOT / "deploy/stage-party-clans.py")
party = importlib.util.module_from_spec(spec)
spec.loader.exec_module(party)


def stage(world, output):
    if world in output.resolve().parents or output.exists():
        raise RuntimeError("Expected a new staging directory outside the live world.")
    if any(party.hash_at(world, name) != digest for name, digest in BASELINE.items()):
        raise RuntimeError("The live executable or report source differs from the reviewed baseline.")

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
        raise RuntimeError("The reviewed report formatting patch is missing.")
    subprocess.run(["patch", "--batch", "--forward", "--fuzz=0", "-p3", "-d", str(source)],
                   input=patch, check=True)
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(name + "=1" for name in party.FLAGS), "frp.new"],
                       check=True, stdout=log, stderr=subprocess.STDOUT, timeout=180)
    candidate = source / "frp.new"
    if (not candidate.read_bytes().startswith(b"\x7fELF\x01") or
            party.symbols(candidate) != party.symbols(live / "frp.new")):
        raise RuntimeError("The candidate format or native public symbols differ.")
    if any(party.hash_at(world, name) != digest for name, digest in BASELINE.items()):
        raise RuntimeError("Live files changed while staging.")
    manifest = {"baseline": BASELINE, "candidate": {name: party.hash_at(output, name) for name in BASELINE}}
    data = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(data)
    print("PRIVATE REPORT FORMATTING CANDIDATE", party.support.digest(data), flush=True)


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
    party.activate(args.output, checksum, Path(helpers), targets=set(BASELINE),
                   baseline_binary=BASELINE["src_3.00/frp.new"],
                   journal="report-format", allow_existing_clans=True)


if __name__ == "__main__":
    main()
