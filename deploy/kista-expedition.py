#!/usr/bin/env python3
"""Package and activate the approved Kista Expedition revision."""
import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("party_release", HERE / "stage-party-clans.py")
party = importlib.util.module_from_spec(spec)
spec.loader.exec_module(party)
support = party.support

PACKAGE = "d5ead1be222b8c7e860167b03cc81dba486cb3683eb3764b8102b4be03e0c6d5"
ENTRANCE = 2002
ROOMS = tuple(range(8940, 8947))
BINARY = "src_3.00/frp.new"


def room_path(room):
    return f"rooms/r{room:05d}"


BASELINE = {
    BINARY: "0ea9ed4972788c60a51972d5ecba7e5f24b6c3de746e7185afcee321de48000b",
    room_path(ENTRANCE): "7fa48153f6b93ada17e4d471eaca3962f4f0ffdf2544c73ee7cbc3ce48336cf3",
    **{room_path(room): None for room in ROOMS},
}


def check_rooms(world):
    directory = world / "rooms"
    if directory.is_symlink() or not directory.is_dir():
        raise RuntimeError("Unexpected native rooms directory.")
    support.check_builder_ranges(world, (ENTRANCE, *ROOMS))


def check_baseline(world):
    check_rooms(world)
    if any(party.hash_at(world, name) != digest for name, digest in BASELINE.items()):
        raise RuntimeError("The native engine, Kista stable or expedition room IDs changed.")


def add_passage(data, direction, destination, area):
    parser = area.r51
    records, _ = parser.original_exits(data)
    if any(parser.fields(record)["direction"] == direction for record in records):
        raise RuntimeError(f"The {direction} exit is already in use.")
    return support.replace_exits(data, [*records, area.make_exit(direction, destination)], parser)


def stage(world, builder, package, output):
    if output.exists() or world in output.resolve().parents:
        raise RuntimeError("Use a new private staging directory outside the live world.")
    raw = support.regular(package)
    if support.digest(raw) != PACKAGE:
        raise RuntimeError("The approved Kista package checksum does not match.")
    release = json.loads(raw)
    plan = release["native"]["plan"]
    if (release["format"] != "hollowdeep-area-staff-review" or plan["selected"] != ROOMS[0]
            or release["native"].get("doorWork")
            or len(release["browserPlaytest"]["visitedRooms"]) != len(ROOMS)):
        raise RuntimeError("The review package is not the approved seven-room expedition.")
    check_baseline(world)
    sys.path.insert(0, str(builder))
    import app

    rooms = app.clean(plan["plan"])
    if set(rooms) != set(ROOMS):
        raise RuntimeError("The expedition room IDs differ from the approved package.")
    files = {BINARY: support.regular(world / BINARY)}
    for room_id, room in sorted(rooms.items()):
        data, checks = app.build(room_id, room)
        if not checks or not all(checks.values()):
            raise RuntimeError(f"Native room validation failed for {room_id}.")
        if room_id == ROOMS[0]:
            data = add_passage(data, "up", ENTRANCE, app.area)
        files[room_path(room_id)] = data
    files[room_path(ENTRANCE)] = add_passage(
        support.regular(world / room_path(ENTRANCE)), "down", ROOMS[0], app.area)
    for room_id in (ENTRANCE, *ROOMS):
        if app.area.parse(files[room_path(room_id)])["id"] != room_id:
            raise RuntimeError(f"Native room ID readback failed for {room_id}.")
    check_baseline(world)
    output.mkdir(mode=0o700)
    for folder in ("rooms", "src_3.00"):
        (output / folder).mkdir(mode=0o700)
    for name, data in files.items():
        (output / name).write_bytes(data)
    (output / BINARY).chmod(0o700)
    manifest = {"baseline": BASELINE, "candidate": {name: support.digest(data) for name, data in files.items()}}
    serialized = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    (output / "manifest.json").write_bytes(serialized)
    print("PRIVATE KISTA EXPEDITION CANDIDATE", support.digest(serialized), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("stage")
    for name in ("world", "builder", "package", "output"):
        prepare.add_argument(name, type=Path)
    publish = commands.add_parser("apply")
    publish.add_argument("output", type=Path)
    publish.add_argument("checksum")
    publish.add_argument("helpers", type=Path)
    args = parser.parse_args()
    if args.command == "stage":
        stage(args.world.resolve(strict=True), args.builder.resolve(strict=True), args.package, args.output)
        return
    if not re.fullmatch("[0-9a-f]{64}", args.checksum):
        parser.error("Supply the checksum verified in the private native replay.")
    party.activate(args.output, args.checksum, args.helpers, targets=set(BASELINE),
                   baseline_binary=BASELINE[BINARY], journal="kista-expedition",
                   allow_existing_clans=True, verify_world=check_rooms)


if __name__ == "__main__":
    main()
