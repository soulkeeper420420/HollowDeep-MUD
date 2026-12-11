#!/usr/bin/env python3
"""Build the identify display against the verified Oceancrest native release."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("oceancrest", ROOT / "deploy/stage-oceancrest-halls.py")
oceancrest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(oceancrest)
homes = oceancrest.home_stage()
party, previous = homes.party, homes.previous
BINARY = "src_3.00/frp.new"
SOURCE = "src_3.00/hollowdeep_game.c"
HELP = "help/help.245"
OCEANCREST_MANIFEST = "77469973a07cdc8eb71d88f42cdb40ab250fcf3ad580e277dbc1d5d82d5d5907"
BASELINE_BINARY = "628f42ac7aa00935d4ddf588668582a4e0566a8d563bca3544c4d710d60c013b"
BASELINE = {
    BINARY: BASELINE_BINARY,
    SOURCE: "823995aa73b301c3cf0ea32952908f79aabc55c189fec5c5981588dceea506fd",
    HELP: "5c7673c4035f1f20c62dd25ec774664a86f3402aa318dede5064c6fe59aa1f13",
}


def baseline_sources(manifest):
    raw = party.support.regular(manifest)
    if homes.digest(raw) != OCEANCREST_MANIFEST:
        raise RuntimeError("Supply the verified Oceancrest candidate manifest.")
    return json.loads(raw)["candidate_source_inputs"]


def verify(world, sources):
    for path, fingerprint in BASELINE.items():
        if party.hash_at(world, path) != fingerprint:
            raise RuntimeError(f"The reviewed Oceancrest baseline differs: {path}")
    if previous.source_hashes(previous.snapshot_source(world)) != sources:
        raise RuntimeError("The live sources differ from the verified Oceancrest build.")


def stage(world, output, oceancrest_manifest):
    if output.exists() or world in output.parents:
        raise RuntimeError("Use a new staging directory outside the live world.")
    sources = baseline_sources(oceancrest_manifest)
    verify(world, sources)
    snapshot = previous.snapshot_source(world)
    source = output / "src_3.00"
    output.mkdir(mode=0o700)
    source.mkdir(mode=0o700)
    (output / "help").mkdir(mode=0o700)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    for path in (SOURCE, HELP):
        (output / path).write_bytes(party.support.regular(ROOT / "engine/extensions" / Path(path).name))
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)
    binary = party.support.regular(output / BINARY)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or
            binary[18:20] != b"\x03\x00" or any(marker in binary for marker in homes.reader.FORBIDDEN_MARKERS) or
            party.symbols(output / BINARY) != party.symbols(world / BINARY)):
        raise RuntimeError("Candidate does not match the native ELF32 feature set.")
    verify(world, sources)
    data = (json.dumps({"baseline": BASELINE, "candidate": {
        path: party.hash_at(output, path) for path in BASELINE
    }}, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(data)
    print("PRIVATE IDENTIFY DISPLAY CANDIDATE", homes.digest(data), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("oceancrest_manifest", type=Path)
    parser.add_argument("--apply", nargs=2, metavar=("TESTED_SHA256", "REVIEWED_HELPERS"))
    args = parser.parse_args()
    if args.apply:
        checksum, helpers = args.apply
        if not re.fullmatch("[0-9a-f]{64}", checksum):
            parser.error("Supply the verified candidate checksum.")
        sources = baseline_sources(args.oceancrest_manifest)
        party.activate(args.output.resolve(strict=True), checksum, Path(helpers),
                       targets=set(BASELINE), baseline_binary=BASELINE_BINARY,
                       journal="identify-display", allow_existing_clans=True,
                       verify_world=lambda world: verify(world, sources))
    else:
        stage(args.world.resolve(strict=True), args.output.resolve(), args.oceancrest_manifest)
