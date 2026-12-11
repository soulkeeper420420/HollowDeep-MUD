#!/usr/bin/env python3
"""Build and activate the game commands against the verified housing release."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tools = load("game_commands_staging", "deploy/stage-class-progression.py")
manage = load("game_commands_manage", "engine/manage.py")
party = tools.party
BINARY = "src_3.00/frp.new"
PINS = {
    BINARY: "826767c5ea6531850cc6b508e002df92e74573857ef2ac4748dbdeac16329219",
    "src_3.00/Makefile": "d3f25518d9944da409afb018f2bcdd90d35c837fa4327cbd9d5abd6453b3d56f",
    "src_3.00/global.c": "eddd28e071b3ce73b95e2588b9045d359712b4e7372a8061744c6395966043ac",
    "src_3.00/command1.c": "39587d4ab71f506a29dce8f34bb1760a2e94ae1a0c1b13178b7d9928d19df7e1",
    "src_3.00/io.c": "9f14f778457c09d0ac7a49c3918be7460678df8440cfec2612fd727fda976b79",
    "src_3.00/creature.c": "05dabc4d9e9343ce97cb1459deefe862282d45e8b843b63a028fcd075529c2d8",
    "src_3.00/hollowdeep_staff.c": "3d01a7e02a9c6090854d2f1a02434cda9327bc82d92fe78f0870fe6645c9f00b",
    "src_3.00/hollowdeep_staff.h": "925a2c31a35e9c8823ecf32956441c3d232ca6b35e008c45673bf3a924b7578b",
    "src_3.00/hollowdeep_help.c": "9bccc499a6d5ea7f543092046fbbffc9159d896e32a8f5c041b587dbcabec5ad",
}
NEW_FILES = ("src_3.00/hollowdeep_game.c", "src_3.00/hollowdeep_game.h", "help/help.245", "help/help.246")
BASELINE = {**PINS, **dict.fromkeys(NEW_FILES)}
ADDED_SYMBOLS = {"hd_identify", "hd_game_log", "hd_game_log_event", "hd_staff_can_read_game_log"}


def transform(name, text):
    replace = party.replace
    if name in ("command1.c", "io.c", "creature.c"):
        text = manage.apply_game_event_hooks(name, text)
        if name == "io.c":
            anchor = "hd_game_log_event(Ply[fd].ply, HD_GAME_LEAVE);"
            text = replace(text, anchor, "if (!hd_home_pending_reload(Ply[fd].ply)) " + anchor)
        return text
    if name == "Makefile":
        anchor = "OBJECTS += hollowdeep_home.o\n"
        return replace(text, anchor, anchor + "OBJECTS += hollowdeep_game.o\n")
    if name == "global.c":
        text = replace(text, '#include "hollowdeep_home.h"', '#include "hollowdeep_home.h"\n#include "hollowdeep_game.h"')
        commands = []
        for number, command, handler in manage.GAME_COMMANDS:
            row = re.search(r'\{\s*"' + re.escape(command) + r'"\s*,\s*(-?\d+)\s*,\s*(\w+)\s*}', text)
            if row and (int(row[1]), row[2]) != (number, handler):
                raise RuntimeError(f"Live command collision: {command}")
            if not row:
                commands.append(f'\t{{ "{command}", {number}, {handler} }},\n')
        anchor = '\t{ "touch", 83, touch_of_death},'
        return replace(text, anchor, "".join(commands) + anchor)
    extensions = ROOT / "engine/extensions"
    if name == "hollowdeep_staff.h":
        return (extensions / name).read_text()
    if name == "hollowdeep_staff.c":
        role = (extensions / name).read_text().split("int hd_staff_can_read_game_log", 1)[1].split("/* Staff clan", 1)[0]
        text = replace(text, "/* Staff clan membership", "int hd_staff_can_read_game_log" + role + "/* Staff clan membership")
        anchor = 'strcmp(name, "clans.db")'
        if text.count(anchor) != 2:
            raise RuntimeError("Live staff data allowlist changed")
        return text.replace(anchor, anchor + ' && strcmp(name, "game-log.db")')
    if name == "hollowdeep_help.c":
        text = replace(text, '#include "hollowdeep_help.h"', '#include "hollowdeep_help.h"\n#include "hollowdeep_game.h"')
        for anchor in (
            "        if (native && !hd_native_command_allowed(player, cmdlist[i].cmdno)) continue;",
            "        if (cmdlist[i].cmdstr[0] == '*' && !hd_native_command_allowed(player, cmdlist[i].cmdno)) continue;",
        ):
            text = replace(text, anchor, "        if (cmdlist[i].cmdno == HD_LOG_COMMAND && !hd_staff_can_read_game_log(player)) continue;\n" + anchor)
        anchor = '    if (rank >= 2) print(player->fd, "hstaff audit'
        return replace(text, anchor, '    if (hd_staff_can_read_game_log(player)) print(player->fd, "log [sessions|deaths] [1-30]\\n");\n' + anchor)
    raise RuntimeError(f"Unexpected native source: {name}")


def verify_baseline(world):
    if {path: party.hash_at(world, path) for path in BASELINE} != BASELINE:
        raise RuntimeError("Live files differ from the verified housing release.")


def stage(world, output):
    if output.exists() or world in output.resolve().parents:
        raise RuntimeError("Use a fresh staging directory outside the live world.")
    verify_baseline(world)
    snapshot = tools.snapshot_source(world)
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    (output / "help").mkdir(mode=0o700)
    changed = {Path(path).name for path in PINS if path != BINARY}
    for name, data in snapshot.items():
        if name in changed:
            data = transform(name, data.decode("latin-1")).encode("latin-1")
        (source / name).write_bytes(data)
    for path in NEW_FILES:
        (output / path).write_bytes(party.support.regular(ROOT / "engine/extensions" / Path(path).name))
    build = ["make", "-s", "-j2", "-C", str(source), *(flag + "=1" for flag in party.FLAGS), "frp.new"]
    with (output / "build.log").open("wb") as log:
        subprocess.run(build, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)
    if (not party.support.regular(output / BINARY).startswith(b"\x7fELF\x01") or
        party.symbols(output / BINARY) != party.symbols(world / BINARY) | ADDED_SYMBOLS):
        raise RuntimeError("The candidate format or native feature symbols differ.")
    verify_baseline(world)
    if tools.snapshot_source(world) != snapshot:
        raise RuntimeError("The native source changed during staging.")
    manifest = {"baseline": BASELINE, "candidate": {path: party.hash_at(output, path) for path in BASELINE},
                "source_inputs": tools.source_hashes(snapshot)}
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print("PRIVATE GAME COMMANDS CANDIDATE", party.support.digest(raw), flush=True)


def apply(output, checksum, helpers):
    if not re.fullmatch("[0-9a-f]{64}", checksum):
        raise ValueError("Supply the privately tested SHA-256 manifest.")
    raw = party.support.regular(output / "manifest.json")
    if party.support.digest(raw) != checksum:
        raise ValueError("Manifest differs from the tested build.")
    source_inputs = json.loads(raw)["source_inputs"]

    def verify_world(world):
        verify_baseline(world)
        if tools.source_hashes(tools.snapshot_source(world)) != source_inputs:
            raise RuntimeError("The native source changed after staging.")

    party.activate(output, checksum, helpers, targets=set(BASELINE), baseline_binary=BASELINE[BINARY],
                   journal="game-commands", allow_existing_clans=True, verify_world=verify_world)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    staged = sub.add_parser("stage")
    staged.add_argument("world", type=Path)
    staged.add_argument("output", type=Path)
    live = sub.add_parser("apply")
    live.add_argument("output", type=Path)
    live.add_argument("checksum")
    live.add_argument("helpers", type=Path)
    args = parser.parse_args()
    if args.mode == "stage":
        stage(args.world.resolve(strict=True), args.output.resolve())
    else:
        apply(args.output.resolve(strict=True), args.checksum, args.helpers)
