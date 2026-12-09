#!/usr/bin/env python3
"""Build the HollowDeep login screen on the current native baseline."""
import argparse
import importlib.util
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = {
    "src_3.00/frp.new": "feb8e9296cd607d12aeab4b97b40b671752f89d38f4a5c7d626a4f3f3e3f5687",
    "src_3.00/io.c": "f77364aee39a111e3a486b0b34af5a72d8e2dfa5c0db77ae1b201af816408a8f",
}


def load_module(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


party = load_module("party_release", "deploy/stage-party-clans.py")
manage = load_module("engine_manager", "engine/manage.py")


def stage(world, output):
    if world in output.resolve().parents or output.exists():
        raise RuntimeError("Expected a new staging directory outside the live world.")
    if any(party.hash_at(world, name) != digest for name, digest in BASELINE.items()):
        raise RuntimeError("The native executable or greeting source differs from the reviewed baseline.")

    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    live = world / "src_3.00"
    for path in live.iterdir():
        if path.name == "Makefile" or path.suffix in (".c", ".h", ".inc", ".S"):
            (source / path.name).write_bytes(party.support.regular(path))
    io_file = source / "io.c"
    io_file.write_text(manage.apply_login_screen(io_file.read_text(encoding="latin-1")), encoding="latin-1")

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
    print("PRIVATE LOGIN SCREEN CANDIDATE", party.support.digest(data), flush=True)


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
                   journal="login-screen", allow_existing_clans=True)


if __name__ == "__main__":
    main()
