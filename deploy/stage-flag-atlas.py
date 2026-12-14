#!/usr/bin/env python3
"""Stage flag banks, reference commands and bounded escape checks."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("expeditions", ROOT / "deploy/stage-clan-expeditions.py")
expeditions = importlib.util.module_from_spec(spec)
spec.loader.exec_module(expeditions)
party, sources, BINARY = expeditions.party, expeditions.previous, expeditions.BINARY
BASELINE = "680aa83bb5d7b642cfe6443364934a04406841c9b183f009b191804b3104aee9"
MODULES = ("global.c", "command7.c", "hollowdeep_help.c", "hollowdeep_bonus.c")
HELP = {"help/help.94", "help/help.95"}
TARGETS = {BINARY, *HELP, *(f"src_3.00/{name}" for name in MODULES)}


def fingerprint(world):
    return {path: party.hash_at(world, path) for path in sorted(TARGETS)}


def verify_world(world, baseline):
    snapshot = sources.snapshot_source(world)
    if (sources.source_hashes(snapshot) != baseline["candidate_source_inputs"] or
            party.hash_at(world, BINARY) != baseline["candidate"][BINARY]):
        raise RuntimeError("The live sources differ from the verified bonus release.")
    return snapshot


def stage(world, output, baseline):
    if output.exists() or world in output.parents:
        raise RuntimeError("Use a fresh candidate directory outside the live world.")
    snapshot = verify_world(world, baseline)
    before = fingerprint(world)
    if any(value is None for value in before.values()):
        raise RuntimeError("A native staff update target is missing.")
    extensions = ROOT / "engine/extensions"
    # Inline private extension headers to preserve the native source file set.
    header = (extensions / "hd_flags.h").read_text()
    def inline(data):
        return party.replace(data, '#include "hd_flags.h"', header)
    snapshot["hollowdeep_bonus.c"] = inline((extensions / "hollowdeep_bonus.c").read_text()).encode("latin-1")
    native = snapshot["hollowdeep_help.c"].decode("latin-1")
    catalog = inline((extensions / "hd_flag_catalog.inc").read_text())
    anchor = "int dmcommands(creature *player, cmd *command)"
    native = party.replace(native, anchor, catalog + "\n" + anchor)
    anchor = '    if (count == 1 && !strcmp(token[0], "*dmcommands"))'
    dispatch = next(line for line in (extensions / "hollowdeep_help.c").read_text().splitlines()
                    if "return hd_flags(player," in line)
    snapshot["hollowdeep_help.c"] = party.replace(native, anchor, dispatch + "\n" + anchor).encode("latin-1")
    anchor = '{ "*dmcommands", 95, dmcommands },'
    additions = "".join('\n    { "*' + name + 'flags", 95, dmcommands },' for name in ("", "o", "m", "p", "r", "x"))
    snapshot["global.c"] = party.replace(snapshot["global.c"].decode("latin-1"), anchor,
                                          anchor + additions).encode("latin-1")
    escape = snapshot["command7.c"].decode("latin-1")
    bad = "if(xp && F_ISSET(xp->ext,52) && mrand(1,5) < 2 && !F_ISSET(ply_ptr, PFEARS))\n\t\txp = 0;"
    snapshot["command7.c"] = party.replace(escape, bad,
        "/* Escape uses only the declared exit restrictions above. */").encode("latin-1")
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    for directory in (source, output / "help"):
        directory.mkdir(mode=0o700)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    for path in HELP:
        (output / path).write_bytes(party.support.regular(extensions / Path(path).name))
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    binary = party.support.regular(output / BINARY)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in expeditions.identify.homes.reader.FORBIDDEN_MARKERS) or
            party.symbols(output / BINARY) != party.symbols(world / BINARY)):
        raise RuntimeError("Unexpected executable format or symbols in the staff update.")
    verify_world(world, baseline)
    if before != fingerprint(world):
        raise RuntimeError("Live inputs changed during staging.")
    manifest = {"baseline": before, "candidate": fingerprint(output), "rooms": {},
                "candidate_source_inputs": sources.source_hashes(snapshot), "staff_events": True, "flag_atlas": True}
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print("PRIVATE FLAG ATLAS CANDIDATE", party.support.digest(raw), flush=True)


def activate(output, receipt, helpers, baseline):
    raw = party.support.regular(output / "manifest.json")
    manifest = json.loads(raw)
    checksum = party.support.digest(raw)
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    checks = expeditions.STAFF_EVENT_CHECKS | {"flag lookup and alert preference survive restart"}
    if (manifest.get("flag_atlas") is not True or replay.get("status") != "passed" or
            replay.get("manifest") != checksum or replay.get("binary") != manifest["candidate"][BINARY] or
            len(replay["checks"]) != len(checks) or set(replay["checks"]) != checks or
            sources.source_hashes(sources.snapshot_source(output)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("The candidate differs from the tested staff event replay.")
    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=baseline["candidate"][BINARY],
                   journal="flag-atlas", allow_existing_clans=True,
                   verify_world=lambda world: verify_world(world, baseline))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("bonus_manifest", type=Path)
    parser.add_argument("--apply", nargs=2, type=Path, metavar=("REPLAY_RECEIPT", "REVIEWED_HELPERS"))
    args = parser.parse_args()
    raw = party.support.regular(args.bonus_manifest)
    if party.support.digest(raw) != BASELINE:
        parser.error("Supply the verified live bonus manifest.")
    baseline = json.loads(raw)
    if args.apply:
        receipt, helpers = args.apply
        activate(args.output.resolve(strict=True), receipt.resolve(strict=True), helpers, baseline)
    else:
        stage(args.world.resolve(strict=True), args.output.resolve(), baseline)
