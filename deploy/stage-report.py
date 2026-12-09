#!/usr/bin/env python3
"""Stage the report command on the live admin-workshop baseline."""
import argparse
import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "88d22c4ac141059e7361bd50a41b3c8dfd94eaef78c0cfb24864426ca260dfdc"
MODULES = ("hollowdeep.c", "hollowdeep.h")
HELP = "help.242"
TARGETS = {f"src_3.00/{name}" for name in (*MODULES, "global.c", "frp.new")} | {f"help/{HELP}"}

spec = importlib.util.spec_from_file_location("party_release", ROOT / "deploy/stage-party-clans.py")
party = importlib.util.module_from_spec(spec)
spec.loader.exec_module(party)


def stage(world, output):
    if world in output.resolve().parents or output.exists():
        raise RuntimeError("Expected a new staging directory outside the live world.")
    baseline = {name: party.hash_at(world, name) for name in sorted(TARGETS)}
    if baseline["src_3.00/frp.new"] != BASELINE or baseline[f"help/{HELP}"] is not None:
        raise RuntimeError("The live executable or report help path differs from the reviewed baseline.")

    source = output / "src_3.00"
    output.mkdir(mode=0o700)
    source.mkdir(mode=0o700)
    live = world / "src_3.00"
    for path in live.iterdir():
        if path.name == "Makefile" or path.suffix in (".c", ".h", ".inc", ".S"):
            (source / path.name).write_bytes(party.support.regular(path))
    # The live training view also handles remorts. Keep its implementation
    # and install only the new command, including its native threshold lookup.
    shared = (party.EXTENSIONS / "hollowdeep.c").read_text()
    start = shared.index("/* Use the same table and high-level rule as native train(). */")
    anchor = "static int training_progress(creature *player)"
    end = shared.index(anchor, start)
    module = source / "hollowdeep.c"
    module.write_text(party.replace(module.read_text(encoding="latin-1"), anchor,
                                    shared[start:end] + anchor), encoding="latin-1")
    header = source / "hollowdeep.h"
    anchor = "int spells(creature *player, cmd *command);"
    header.write_text(party.replace(header.read_text(encoding="latin-1"), anchor,
                                    anchor + "\nint hd_report(creature *player, cmd *command);"),
                      encoding="latin-1")
    commands = source / "global.c"
    table = commands.read_text(encoding="latin-1")
    if re.search(r'\{\s*"repo[^"]*"\s*,|\{\s*"[^"]+"\s*,\s*242\s*,', table):
        raise RuntimeError("The report command, its shorthand, or command number is already in use.")
    anchor = '\t{ "hparty", 241, hparty },'
    commands.write_text(party.replace(table, anchor, anchor + '\n\t{ "report", 242, hd_report },'),
                        encoding="latin-1")
    (output / "help").mkdir(mode=0o700)
    shutil.copyfile(party.EXTENSIONS / HELP, output / "help" / HELP)

    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(name + "=1" for name in party.FLAGS), "frp.new"],
                       check=True, stdout=log, stderr=subprocess.STDOUT, timeout=180)
    candidate = source / "frp.new"
    if (not candidate.read_bytes().startswith(b"\x7fELF\x01") or
            party.symbols(candidate) != party.symbols(live / "frp.new") | {"hd_report"}):
        raise RuntimeError("The native executable differs outside the new report symbol.")
    if any(party.hash_at(world, key) != digest for key, digest in baseline.items()):
        raise RuntimeError("Live files changed while staging.")

    manifest = {"baseline": baseline, "candidate": {key: party.hash_at(output, key) for key in sorted(TARGETS)}}
    data = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(data)
    print("PRIVATE REPORT CANDIDATE", party.support.digest(data), flush=True)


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
                   journal="report", allow_existing_clans=True)


if __name__ == "__main__":
    main()
