#!/usr/bin/env python3
"""Stage the personal Quest Journal over the reviewed hunter progression realm."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("journal_predecessor", ROOT / "deploy/stage-bounties.py")
previous = importlib.util.module_from_spec(spec)
spec.loader.exec_module(previous)
party, sources, BINARY = previous.party, previous.sources, previous.BINARY
BASELINE = "67f565cacb3fe98e4cf19b4c73be8c136daf09d940e7cfa2119579437017df6d"
INCLUDE = "hollowdeep_journal.inc"
PATCHED = ("hollowdeep.c", "hollowdeep.h", "hollowdeep_home.c", "global.c", "Makefile")
HELP = previous.HELP | {"help/help.250"}
TARGETS = {BINARY, *HELP, *(f"src_3.00/{name}" for name in (*PATCHED, INCLUDE))}
CHECKS = previous.CHECKS | {
    "quest journal, town boards, charter and weekly trophy",
    "personal journal commands and native help",
    "journal objectives hints and completion history",
    "journal preserves authoritative state through reconnect and restart",
}


def verify_world(world, predecessor):
    if predecessor.get("hunters") is not True:
        raise RuntimeError("The reviewed hunter progression predecessor is required")
    snapshot = sources.snapshot_source(world)
    if (sources.source_hashes(snapshot) != predecessor["candidate_source_inputs"] or
            any(party.hash_at(world, name) != value for name, value in predecessor["candidate"].items())):
        raise RuntimeError("Live files differ from the reviewed hunter progression release")
    previous.verify_catalog(world)
    return snapshot


def transform(snapshot):
    if INCLUDE in snapshot or b"hd_journal" in snapshot["global.c"]:
        raise RuntimeError("Quest Journal is already present in the native source")
    if re.search(rb'\{\s*"(?:journal|hjournal)"|,\s*250\s*,', snapshot["global.c"]):
        raise RuntimeError("Quest Journal command name or help number is occupied")
    snapshot[INCLUDE] = party.support.regular(ROOT / "engine/extensions" / INCLUDE)
    global_text = snapshot["global.c"].decode("latin-1")
    global_text = party.replace(global_text, '{ "bounties", 249, hd_bounty },',
                                '{ "bounties", 249, hd_bounty },\n'
                                '    { "journal", 250, hd_journal },\n'
                                '    { "hjournal", 250, hd_journal },')
    global_text = party.replace(global_text, '#include "hollowdeep_bounty.h"',
                                '#include "hollowdeep_bounty.h"\nextern int hd_journal();')
    snapshot["global.c"] = global_text.encode("latin-1")
    declaration = "int hd_journal(creature *player, cmd *command);"
    snapshot["hollowdeep.h"] = party.replace(
        snapshot["hollowdeep.h"].decode("latin-1"),
        "int hquest(creature *player, cmd *command);",
        "int hquest(creature *player, cmd *command);\n" + declaration).encode("latin-1")
    text = snapshot["hollowdeep.c"].decode("latin-1")
    start = text.index("int hcommands(")
    end = text.index("\n}\n", start) + 3
    command = text[start:end]
    for anchor, addition in (
        ('        print(player->fd, "Training: hclass progress | Next goal: hquest next\\n");',
         '        print(player->fd, "Quest journal: journal | journal hint <id>\\n");'),
        ('    print(player->fd, "Chronicles: hquest, hquest accept <id>, hquest survey, hquest claim <id>, hprofile\\n");',
         '    print(player->fd, "Quest journal: journal | journal available | journal completed | journal hint <id>\\n");'),
    ):
        command = party.replace(command, anchor, anchor + "\n" + addition)
    text = text[:start] + command + text[end:]
    snapshot["hollowdeep.c"] = (text + '\n/* Personal, read-only Quest Journal. */\n'
                                '#include "hollowdeep_journal.inc"\n').encode("latin-1")
    snapshot["hollowdeep_home.c"] = party.replace(
        snapshot["hollowdeep_home.c"].decode("latin-1"),
        "case 242: case 244: case 247: case 249:",
        "case 242: case 244: case 247: case 249: case 250:").encode("latin-1")
    snapshot["Makefile"] += (b"\nhollowdeep.o: hollowdeep_journal.inc\n"
                             b"hollowdeep.o: CFLAGS += -DHD_JOURNAL_BOUNTIES\n")


def fingerprint(world):
    return {name: party.hash_at(world, name) for name in sorted(TARGETS)}


def stage(world, output, predecessor):
    if output.exists() or world == output or world in output.parents:
        raise RuntimeError("Use a fresh private candidate directory outside the live world")
    snapshot = verify_world(world, predecessor)
    before = fingerprint(world)
    if {name for name, value in before.items() if value is None} != {
            "src_3.00/" + INCLUDE, "help/help.250"}:
        raise RuntimeError("New journal targets exist or predecessor files are missing")
    transform(snapshot)
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    (output / "help").mkdir(mode=0o700)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    for name in HELP - {"help/help.250"}:
        (output / name).write_bytes(party.support.regular(world / name))
    (output / "help/help.250").write_bytes(party.support.regular(ROOT / "engine/extensions/help.250"))
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    binary = party.support.regular(output / BINARY)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in sources.FORBIDDEN_MARKERS) or
            party.symbols(output / BINARY) != party.symbols(world / BINARY) | {"hd_journal"}):
        raise RuntimeError("Unexpected journal ELF32 executable or public symbols")
    verify_world(world, predecessor)
    if before != fingerprint(world):
        raise RuntimeError("Live inputs changed during journal staging")
    manifest = {"baseline": before, "candidate": fingerprint(output), "rooms": {},
                "candidate_source_inputs": sources.source_hashes(snapshot),
                "voidrealm": True, "staff_titles": True, "void2": True, "voidwards": True,
                "mirror5": True, "sheet": True, "regional": True, "bounties": True,
                "hunters": True, "quest_journal": True}
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print("PRIVATE QUEST JOURNAL CANDIDATE", party.support.digest(raw), flush=True)


def activate(output, receipt, helpers, predecessor):
    raw = party.support.regular(output / "manifest.json")
    manifest = json.loads(raw)
    checksum = party.support.digest(raw)
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    if (manifest.get("quest_journal") is not True or manifest.get("hunters") is not True or
            replay.get("status") != "passed" or
            replay.get("manifest") != checksum or replay.get("binary") != manifest["candidate"][BINARY] or
            len(replay["checks"]) != len(CHECKS) or set(replay["checks"]) != CHECKS or
            sources.source_hashes(sources.snapshot_source(output)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("Journal replay does not match the exact candidate")
    party.activate(output, checksum, helpers, targets=TARGETS,
                   baseline_binary=predecessor["candidate"][BINARY], journal="quest-journal",
                   allow_existing_clans=True, verify_world=lambda world: verify_world(world, predecessor))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("hunter_manifest", type=Path)
    parser.add_argument("--apply", nargs=2, type=Path)
    args = parser.parse_args()
    raw = party.support.regular(args.hunter_manifest)
    if party.support.digest(raw) != BASELINE:
        parser.error("Supply the reviewed hunter progression manifest")
    if args.apply:
        activate(args.output.resolve(strict=True), args.apply[0].resolve(strict=True),
                 args.apply[1], json.loads(raw))
    else:
        stage(args.world.resolve(strict=True), args.output.resolve(), json.loads(raw))
