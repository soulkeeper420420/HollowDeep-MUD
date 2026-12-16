#!/usr/bin/env python3
"""Stage a world-only beginner trail. Never write to the source world.

New native records are produced by a small ELF32 serializer using the
reviewed engine headers. A live installation needs a new collision scan
under the existing maintenance lock and separate native replay.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "engine"))
import home_rooms as native

PLAN = ROOT / "content/oceancrest-beginner-hunts.json"
ENTRY = 1000
FIRST = 8920
END = 8930
MONSTER_FILE = "objmon/m08"
FIRST_TEMPLATE = 801
COUNT = 15
FOUNTAIN_SHA = "7544bb824c0d71d620a99f742d5105dcbbbd7baeba7079c0e24b31cd42f1209d"
FOUNTAIN_EXITS = [("north", 1001), ("east", 1002), ("south", 1003), ("west", 1004)]
TARGETS = {f"rooms/r{n:05d}" for n in (ENTRY, *range(FIRST, END))} | {MONSTER_FILE}


def compile_writer(source, output, cc="gcc"):
    subprocess.run([cc, "-m32", "-std=gnu99", "-Wall", "-Wextra", "-Werror", "-I", str(source),
                    str(HERE / "oceancrest-native-records.c"), "-o", str(output)],
                   check=True, timeout=30)


def emit(writer, *args):
    return subprocess.check_output([str(writer), *map(str, args)], timeout=5)


def layout(writer):
    sizes = json.loads(emit(writer, "layout"))
    if (sizes["room_bytes"], sizes["monster_bytes"], sizes["file_slots"],
            sizes["timer_bytes"], sizes["flags"]) != (480, 1184, 100, 12, 184):
        raise ValueError("Native ABI differs from reviewed stock layout")
    if sizes["monster_max"] < 900 or sizes["room_max"] < END:
        raise ValueError("Proposed template or room IDs exceed native limit")
    return sizes


def load_plan():
    plan = json.loads(PLAN.read_text())
    rooms, monsters = plan["rooms"], plan["monsters"]
    if (plan["schema"] != 1 or plan["entry_room"] != ENTRY or plan["entry_exit"] != "hunttrail"
            or len(rooms) != 10 or len(monsters) != COUNT):
        raise ValueError("Unexpected beginner content inventory")
    by_key = {m["key"]: m for m in monsters}
    if len(by_key) != COUNT or len({m["name"].casefold() for m in monsters}) != COUNT:
        raise ValueError("Duplicate monster identity")
    used = set()
    for level, room in enumerate(rooms, 1):
        if room["id"] != FIRST + level - 1 or room["level"] != level:
            raise ValueError("Invalid room progression")
        keys = room["wandering"] + room["permanent"]
        if (room["wandering"] != [f"wander-{level}"] or
                room["permanent"] != ([f"permanent-{level}"] if level % 2 == 0 else [])):
            raise ValueError("Unexpected room population")
        if room["permanent_respawn_seconds"] != (600 + 30 * level if level % 2 == 0 else 0):
            raise ValueError("Unexpected permanent respawn interval")
        if used.intersection(keys):
            raise ValueError("Monster assigned to more than one tier")
        used.update(keys)
        for key in keys:
            m = by_key[key]
            if (m["level"] != level or m["permanent"] != key.startswith("permanent-") or
                    m["aggressive"] is not False or not 1 <= m["hp"] <= 200 or
                    not 1 <= m["xp"] <= 500 or not 0 <= m["gold"] <= 100 or
                    not 1 <= m["dice"] <= 2 or not 1 <= m["sides"] <= 8):
                raise ValueError("Invalid beginner monster tuning")
        if level % 2 == 0 and by_key[keys[1]]["hp"] <= by_key[keys[0]]["hp"]:
            raise ValueError("Permanent encounter must be stronger than the wanderer")
    if used != set(by_key):
        raise ValueError("Unplaced monster template")
    return rooms, monsters


def patch_fountain(data, entrance_sha=FOUNTAIN_SHA):
    if not re.fullmatch(r"[a-f0-9]{64}", entrance_sha) or native.digest(data) != entrance_sha:
        raise ValueError("Memorial Fountain changed; review the actual native room first")
    exits, end = native._exits(ENTRY, data)
    if native._name(data[2:82]) != "Oceancrest Memorial Fountain":
        raise ValueError("Wrong Oceancrest entrance")
    actual = [(native._name(e[:20]), struct.unpack_from("<h", e, 20)[0]) for e in exits]
    # The independently pinned academy entrance is also a valid predecessor.
    # Admit only this exact additional public edge; never ignore drift.
    if actual == FOUNTAIN_EXITS + [("academy",8971)]:
        if exits[-1] != native._exit("academy",8971):
            raise ValueError("Existing academy connection changed")
    elif actual != FOUNTAIN_EXITS:
        raise ValueError("Existing fountain exits differ")
    # Preserve every original byte of the room header, exits and entity
    # trailer. A named public exit is visible in the normal room display.
    return data[:480] + struct.pack("<i", len(exits) + 1) + b"".join(exits) + native._exit("hunttrail", FIRST) + data[end:]


def fresh_room(writer, row, ids):
    number, level = row["id"], row["level"]
    permanent = ids[row["permanent"][0]] if row["permanent"] else 0
    header = emit(writer, "room", number, row["name"], ids[row["wandering"][0]],
                  permanent, row["permanent_respawn_seconds"])
    if len(header) != 480:
        raise ValueError("Native room serializer returned wrong size")
    edges = [("out", ENTRY)]
    if level > 1:
        edges.append(("west", number - 1))
    if level < 10:
        edges.append(("east", number + 1))
    description = (row["description"] + "\nThese foes do not initiate combat. "
                   "Choose your target; named creatures are stronger and return on a longer timer.")
    texts = (row["name"].encode("ascii") + b"\0", description.encode("ascii") + b"\0", b"")
    return (header + struct.pack("<i", len(edges)) + b"".join(native._exit(*e) for e in edges)
            + struct.pack("<ii", 0, 0) +
            b"".join(struct.pack("<i", len(text)) + text for text in texts))


def scan_monster_references(world, sizes, first=800):
    """No old random/permanent slot may refer to the new monster file."""
    directory = world / "rooms"
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Expected a regular rooms directory")
    count = 0
    for path in directory.iterdir():
        if not re.fullmatch(r"r\d{5}", path.name):
            continue
        count += 1
        if count > native.MAX_ROOMS or path.is_symlink() or not path.is_file():
            raise ValueError("Unexpected room inventory")
        raw = path.read_bytes()
        if path.name in native.UNLOADABLE_LEGACY:
            expected_size, expected_sha = native.UNLOADABLE_LEGACY[path.name]
            if (len(raw), native.digest(raw)) != (expected_size, expected_sha):
                raise ValueError("Audited short native room changed")
            continue
        if not 484 <= len(raw) <= native.MAX_ROOM_BYTES:
            raise ValueError("Invalid native room size")
        random = struct.unpack_from("<10h", raw, sizes["random"])
        perm = [struct.unpack_from("<h", raw, sizes["perm"] + n * sizes["timer_bytes"] + sizes["misc"])[0]
                for n in range(10)]
        if any(first <= n < first+100 for n in (*random, *perm)):
            raise ValueError("Existing room already references the reserved monster file")


def plan(world, writer, entrance_sha=FOUNTAIN_SHA):
    world = Path(world)
    sizes = layout(writer)
    rooms, monsters = load_plan()
    ids = {m["key"]: FIRST_TEMPLATE + i for i, m in enumerate(monsters)}
    if len(ids) != COUNT or max(ids.values()) >= sizes["monster_max"]:
        raise ValueError("Invalid reserved monster range")
    table = world / MONSTER_FILE
    if table.exists() or table.is_symlink() or table.parent.is_symlink() or not table.parent.is_dir():
        raise ValueError("Reserved monster template file is unavailable")
    scan_monster_references(world, sizes)
    by_room = {row["id"]: row for row in rooms}
    updates, before = native.plan_reserved_rooms(world, ENTRY, FIRST, END,
                                                lambda data: patch_fountain(data, entrance_sha),
                                                lambda n: fresh_room(writer, by_room[n], ids))
    records = bytearray(sizes["monster_bytes"] * sizes["file_slots"])
    for m in monsters:
        record = emit(writer, "monster", m["name"], m["keyword"], m["description"], m["level"],
                      m["hp"], m["xp"], m["gold"], m["dice"], m["sides"], m["armor"], m["thaco"],
                      int(m["permanent"]))
        if len(record) != sizes["monster_bytes"]:
            raise ValueError("Native monster serializer returned wrong size")
        offset = ids[m["key"]] % 100 * sizes["monster_bytes"]
        records[offset:offset + len(record)] = record
    updates[MONSTER_FILE] = bytes(records)
    if set(updates) != TARGETS:
        raise ValueError("Unexpected world file update inventory")
    before.update({name: None for name in TARGETS - set(before)})
    return updates, before, ids, sizes


def manifest_for(updates, baseline, ids, sizes):
    return {"baseline": baseline, "candidate": {name: native.digest(data) for name, data in updates.items()},
            "monster_ids": ids, "native_layout": sizes, "plan_sha256": hashlib.sha256(PLAN.read_bytes()).hexdigest(),
            "status": "staged world-only candidate; private replay and guarded activation required"}


def read_candidate_file(directory, relative, maximum):
    """Bound reads and refuse linked files or intermediate directories."""
    relative = Path(relative)
    if relative.is_absolute() or ".." in relative.parts or not relative.parts:
        raise ValueError("Invalid candidate path")
    parent = directory.joinpath(*relative.parts[:-1])
    if any(p.is_symlink() for p in (directory, parent)) or not parent.is_dir():
        raise ValueError("Expected a regular candidate directory")
    fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        return native._read(fd, relative.name, maximum)
    finally:
        os.close(fd)


def verify_candidate(world, source, output, candidate_sha, cc="gcc", entrance_sha=FOUNTAIN_SHA):
    """Verify only: rebuild the reviewed plan and compare every candidate byte.

    An independently reviewed current fountain fingerprint may replace the
    stock fingerprint. Identity, four original exits, old entity bytes and
    all reservation checks remain mandatory. Never install or restart.
    """
    if not re.fullmatch(r"[a-f0-9]{64}", candidate_sha):
        raise ValueError("Supply the independently reviewed manifest SHA-256")
    if output.is_symlink() or not output.is_dir():
        raise ValueError("Expected an existing unlinked candidate directory")
    raw = read_candidate_file(output, "manifest.json", 65536)
    if native.digest(raw) != candidate_sha:
        raise ValueError("Candidate manifest differs from reviewed checksum")
    manifest = json.loads(raw)
    with tempfile.TemporaryDirectory(prefix="oceancrest-verify-") as tmp:
        writer = Path(tmp) / "writer"
        compile_writer(source, writer, cc)
        updates, baseline, ids, sizes = plan(world, writer, entrance_sha)
        if manifest != manifest_for(updates, baseline, ids, sizes):
            raise ValueError("Candidate differs from the exact reviewed world plan")
        for name, data in updates.items():
            if read_candidate_file(output, name, native.MAX_ROOM_BYTES) != data:
                raise ValueError("Candidate bytes differ: " + name)
        if plan(world, writer, entrance_sha) != (updates, baseline, ids, sizes):
            raise ValueError("World changed during candidate verification")
        if read_candidate_file(output, "manifest.json", 65536) != raw or any(
                read_candidate_file(output, name, native.MAX_ROOM_BYTES) != data
                for name, data in updates.items()):
            raise ValueError("Candidate changed during verification")
    return manifest


def stage(world, source, output, cc="gcc", entrance_sha=FOUNTAIN_SHA):
    world, source = world.resolve(strict=True), source.resolve(strict=True)
    if output.is_symlink():
        raise ValueError("Output must not be linked")
    output = output.resolve()
    if output.exists() or output == world or world in output.parents or output == source or source in output.parents:
        raise ValueError("Use a fresh staging directory outside world and native source")
    if any(root == output or root in output.parents for root in
           (Path("/srv/hollowdeep"), Path("/etc"), Path("/var/www"), Path("/var/lib/hollowdeep"))):
        raise ValueError("Stage outside production directories")
    with tempfile.TemporaryDirectory(prefix="oceancrest-record-writer-") as tmp:
        writer = Path(tmp) / "writer"
        compile_writer(source, writer, cc)
        updates, baseline, ids, sizes = plan(world, writer, entrance_sha)
        if plan(world, writer, entrance_sha) != (updates, baseline, ids, sizes):
            raise ValueError("World changed while staging")
    output.mkdir(mode=0o700)
    for name, data in updates.items():
        path = output / name
        path.parent.mkdir(mode=0o700, exist_ok=True)
        path.write_bytes(data)
    manifest = manifest_for(updates, baseline, ids, sizes)
    raw = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print("OCEANCREST BEGINNER CANDIDATE SHA256", native.digest(raw), flush=True)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cc", default="gcc")
    parser.add_argument("--entrance-sha256", default=FOUNTAIN_SHA,
                        help="Independently reviewed current fountain record SHA-256; defaults to stock")
    parser.add_argument("--verify-sha256", help="Verify an existing candidate instead of staging; reviewed manifest SHA-256")
    args = parser.parse_args()
    if args.verify_sha256:
        verify_candidate(args.world, args.source, args.output, args.verify_sha256, args.cc, args.entrance_sha256)
        print("OCEANCREST BEGINNER CANDIDATE VERIFIED; no installation performed", flush=True)
    else:
        stage(args.world, args.source, args.output, args.cc, args.entrance_sha256)
