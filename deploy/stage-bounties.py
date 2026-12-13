#!/usr/bin/env python3
"""Stage regional Bounty Boards on the verified Bounty Boards release."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("sheet_stage", ROOT / "deploy/stage-sheet.py")
sheet = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sheet)
party, sources, BINARY = sheet.party, sheet.sources, sheet.BINARY
HUNTERS = "3d074a17f369d96e173c41472bda1a9a7920fa4311c40f2410acb2044781174c"
BASELINE = "915a98fc13ebe40a8f0790b331c57bcb56d1a12931d3e57219cbaf10840df009"
REGIONAL = ("hd_bounty_regional.h", "hd_bounty_regional_wire.h", "hd_bounty_regional_prepare.inc")
NEW = ("hollowdeep_bounty.c", "hollowdeep_bounty.h", "hd_bounty_store.inc", *REGIONAL)
PATCHED = ("Makefile", "hd_player_store.c")
HELP = sheet.HELP | {"help/help.248", "help/help.249"}
TARGETS = {BINARY, *HELP, *(f"src_3.00/{name}" for name in (*NEW, *PATCHED))}
CHECKS = sheet.CHECKS | {
    "outfitter delivery and legacy save rollback",
    "regional boards and native help", "contract acceptance and natural target credit",
    "contract progress survives reconnect and restart", "contract claim pays once and preserves assets",
    "weekly elite contract and private history", "native bounty store failures and corruption",
    "regional bounty command and rotation boundaries",
}
# Stable catalogue identities, independently checked against the installed world.
CATALOG = (
    (17, "giant rat", 200, 239), (40, "sewer rat", 240, 267),
    (322, "goblin", 3010, 3065), (502, "goblin guard", 3024, 3065),
    (218, "alligator", 2053, 2059), (219, "crocodile", 2053, 2059),
    (154, "the crypt keeper", 1392, 1392), (319, "pirate captain", 967, 967),
    (331, "paranoid wizard", 3088, 3088),
)


def verify_catalog(world):
    placements = []
    for number in (2, 1000, 2002):
        data = party.support.regular(world / f"rooms/r{number:05}")
        if len(data) < 484 or struct.unpack_from("<h", data)[0] != number:
            raise RuntimeError(f"Bounty board room {number} is missing or malformed")
    for template, name, first, last in CATALOG:
        data = party.support.regular(world / f"objmon/m{template // 100:02}")
        offset = template % 100 * 1184
        if len(data) < offset + 1184 or data[offset:offset + 80].split(b"\0", 1)[0] != name.encode():
            raise RuntimeError(f"Bounty monster template {template} no longer matches {name}")
        found = []
        for number in range(first, last + 1):
            path = world / f"rooms/r{number:05}"
            if not path.exists():
                continue
            room = party.support.regular(path)
            if len(room) < 484 or struct.unpack_from("<h", room)[0] != number:
                raise RuntimeError(f"Invalid bounty region room {number}")
            random = struct.unpack_from("<10h", room, 192)
            permanent = tuple(struct.unpack_from("<h", room, 224 + i * 12)[0] for i in range(10))
            if template in permanent or (first != last and template in random):
                found.append(number)
        if not found:
            raise RuntimeError(f"No natural spawn for bounty template {template} in its region")
        placements.append({"template": template, "name": name, "rooms": found})
    return placements


def verify_world(world, predecessor):
    snapshot = sources.snapshot_source(world)
    if (sources.source_hashes(snapshot) != predecessor["candidate_source_inputs"] or
            any(party.hash_at(world, name) != digest for name, digest in predecessor["candidate"].items())):
        raise RuntimeError("Live source or release targets differ from the verified Bounty Boards release")
    verify_catalog(world)
    return snapshot


def transform(snapshot):
    for name in NEW:
        snapshot[name] = party.support.regular(ROOT / "engine/extensions" / name)
    anchor = b"|| !strcmp(claim, HD_BOUNTY_RECEIPT_3)"
    if snapshot["hd_player_store.c"].count(anchor) != 1:
        raise RuntimeError("Unknown reserved claim registry")
    snapshot["hd_player_store.c"] = snapshot["hd_player_store.c"].replace(
        anchor, anchor + b"\n        || !strcmp(claim, HD_REGIONAL_ID)")
    snapshot["Makefile"] += b"\nhd_player_store.o hollowdeep_bounty.o: " + " ".join(REGIONAL).encode() + b"\n"


def fingerprint(world):
    return {name: party.hash_at(world, name) for name in sorted(TARGETS)}


def hunter_patch(snapshot):
    # Preserve production-only commands and progression changes in hollowdeep.c.
    source = party.support.regular(ROOT / "engine/extensions/hollowdeep.c")
    live = snapshot["hollowdeep.c"]
    for start, end in [(b"/* Project the two saved journals", b"int hquest(creature"),
                       (b'    if (!strcmp(action, "journal"))', b'    if (!strcmp(action, "next"))')]:
        if live.count(end) != 1 or start in live:
            raise RuntimeError("Unexpected live quest implementation")
        live = live.replace(end, source[source.index(start):source.index(end, source.index(start))] + end)
    snapshot["hollowdeep.c"] = live.replace(b'Kista Expedition: hquest ', b'hquest journal [active|ready|completed|available]\\nKista Expedition: hquest ')
    snapshot["hollowdeep_bounty.c"] = party.support.regular(ROOT / "engine/extensions/hollowdeep_bounty.c")


def stage(world, output, predecessor):
    if output.exists() or world == output or world in output.parents:
        raise RuntimeError("Use a fresh private output directory outside the live world")
    snapshot = verify_world(world, predecessor)
    before = fingerprint(world)
    expected_new = {f"src_3.00/{name}" for name in REGIONAL}
    if predecessor.get("regional"): expected_new = set()
    if {name for name, value in before.items() if value is None} != expected_new:
        raise RuntimeError("New bounty targets already exist or old release targets are missing")
    placements = verify_catalog(world)
    if predecessor.get("regional"): hunter_patch(snapshot)
    else: transform(snapshot)
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    (output / "help").mkdir(mode=0o700)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    for name in HELP - {"help/help.249"}:
        (output / name).write_bytes(party.support.regular(world / name))
    (output / "help/help.249").write_bytes(party.support.regular(ROOT / "engine/extensions/help.249"))
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    binary = party.support.regular(output / BINARY)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in sources.FORBIDDEN_MARKERS) or
            party.symbols(output / BINARY) != party.symbols(world / BINARY)):
        raise RuntimeError("Unexpected native bounty binary or public symbols")
    verify_world(world, predecessor)
    if before != fingerprint(world):
        raise RuntimeError("Live inputs changed while the bounty candidate was built")
    manifest = {"baseline": before, "candidate": fingerprint(output), "rooms": {},
                "candidate_source_inputs": sources.source_hashes(snapshot), "bounty_catalog": placements,
                "voidrealm": True, "staff_titles": True, "void2": True, "voidwards": True,
                "mirror5": True, "sheet": True, "regional": True, "bounties": True}
    if predecessor.get("regional"): manifest["hunters"] = True
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print("PRIVATE BOUNTY CANDIDATE", party.support.digest(raw), flush=True)


def activate(output, receipt, helpers, predecessor):
    raw = party.support.regular(output / "manifest.json")
    manifest = json.loads(raw)
    checksum = party.support.digest(raw)
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    if (manifest.get("regional") is not True or manifest.get("bounties") is not True or replay.get("status") != "passed" or
            replay.get("manifest") != checksum or replay.get("binary") != manifest["candidate"][BINARY] or
            len(replay["checks"]) != len(CHECKS) or set(replay["checks"]) != CHECKS or
            sources.source_hashes(sources.snapshot_source(output)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("Bounty replay does not match the exact candidate")
    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=predecessor["candidate"][BINARY],
                   journal="hunters" if predecessor.get("regional") else "regional", allow_existing_clans=True,
                   verify_world=lambda world: verify_world(world, predecessor))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("sheet_manifest", type=Path)
    parser.add_argument("--apply", nargs=2, type=Path)
    args = parser.parse_args()
    raw = party.support.regular(args.sheet_manifest)
    if party.support.digest(raw) == HUNTERS:
        TARGETS.add("src_3.00/hollowdeep.c")
        CHECKS.add("quest journal, town boards, charter and weekly trophy")
    elif party.support.digest(raw) != BASELINE:
        parser.error("Supply the verified live Bounty Boards manifest")
    if args.apply:
        activate(args.output.resolve(strict=True), args.apply[0].resolve(strict=True), args.apply[1], json.loads(raw))
    else:
        stage(args.world.resolve(strict=True), args.output.resolve(), json.loads(raw))
