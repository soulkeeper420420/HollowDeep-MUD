#!/usr/bin/env python3
"""Export only map fields from the native Linux 32-bit room records."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import stat
from struct import error as StructError, unpack_from
import tempfile

ROOM_PATTERN = re.compile(r"r([0-9]{5})\Z")
ROOM_HEADER_SIZE = 484
EXIT_SIZE = 44
CREATURE_SIZE = 1184
OBJECT_SIZE = 352
MAX_DESCRIPTION_SIZE = 8192
TRANSIENT_FLAGS = (1 << 2) | (1 << 3)
NON_PUBLIC_EXIT = (1 << 0) | (1 << 1) | (1 << 19)


def read_name(raw):
    text = raw.split(b"\0", 1)[0].decode("latin-1")
    return "".join(char if char.isprintable() else " " for char in text).strip()


def read_count(stream, limit):
    count, = unpack_from("<i", stream.read(4))
    if not 0 <= count <= limit:
        raise ValueError("Invalid native record count")
    return count


def skip_objects(stream):
    count = read_count(stream, 10000)
    budget = 10000
    while count:
        if not budget:
            raise ValueError("Too many nested objects")
        stream.seek(OBJECT_SIZE, os.SEEK_CUR)
        count += read_count(stream, budget) - 1
        budget -= 1


def read_description(stream):
    # The descriptions follow embedded creatures and their inventories,
    # then the room's own items. Skip those records without decoding them.
    try:
        for _ in range(read_count(stream, 100)):
            stream.seek(CREATURE_SIZE, os.SEEK_CUR)
            skip_objects(stream)
        skip_objects(stream)
        texts = []
        for _ in range(2):
            length = read_count(stream, MAX_DESCRIPTION_SIZE)
            raw = stream.read(length)
            if len(raw) != length or (raw and not raw.endswith(b"\0")):
                return ""
            text = raw.rstrip(b"\0").decode("latin-1")
            texts.append("".join(char for char in text if char.isprintable() or char in "\n\t").strip())
        return texts[1] or texts[0]
    except (ValueError, StructError):
        return ""


def read_room(path, room_id):
    with path.open("rb") as stream:
        header = stream.read(ROOM_HEADER_SIZE)
        if len(header) != ROOM_HEADER_SIZE:
            return None
        count = unpack_from("<i", header, 480)[0]
        if not 0 <= count <= 100:
            return None
        raw_exits = stream.read(count * EXIT_SIZE)
        description = read_description(stream) if len(raw_exits) == count * EXIT_SIZE else ""
    if len(raw_exits) != count * EXIT_SIZE:
        return None
    exits = []
    for offset in range(0, len(raw_exits), EXIT_SIZE):
        target, flags = unpack_from("<hI", raw_exits, offset + 20)
        exits.append([read_name(raw_exits[offset:offset + 20]), target, flags & ~TRANSIENT_FLAGS])
    return [room_id, read_name(header[2:82]) or f"Room {room_id}", exits, description]


HALL_REGISTRY = 8600
HALL_PLOTS = 24
HALL_ROOMS = 3
CLAN_ACCESS = 1 << 30
CLAN_LEDGER_BYTES = 49152


def hall_assignments(rooms_path):
    path = rooms_path.parent / "hollowdeep-data" / "clans.db"
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                return {}
            entries = stream.read(CLAN_LEDGER_BYTES + 1)
        if len(entries) > CLAN_LEDGER_BYTES:
            return {}
        lines = entries.decode("ascii").splitlines()
        header = lines[0].split()
        if len(header) != 8 or header[0] != "HOLLOWDEEP_CLANS" or header[1] not in ("3", "4", "5"):
            return {}
        count = int(header[4])
        if not 0 <= count <= HALL_PLOTS or len(lines) <= count:
            return {}
        assigned, tags = {}, set()
        for line in lines[1:count + 1]:
            tag, _, _, _, _, raw_plot, _ = line.split()
            plot = int(raw_plot)
            if (not re.fullmatch(r"[a-z][a-z0-9]{2,15}", tag) or tag in tags or
                    not 0 <= plot <= HALL_PLOTS or plot in assigned):
                return {}
            tags.add(tag)
            if plot:
                assigned[plot] = tag
        return assigned
    except (OSError, UnicodeError, ValueError, IndexError):
        return {}


def add_hall_paths(rooms, assignments):
    if HALL_REGISTRY not in rooms:
        return
    for plot, tag in assignments.items():
        first = HALL_REGISTRY + 1 + (plot - 1) * HALL_ROOMS
        wings = range(first, first + HALL_ROOMS)
        if any(room not in rooms or not rooms[room][1].startswith(f"Oceancrest Guild Hall {plot:02d} - ")
               for room in wings):
            continue
        rooms[HALL_REGISTRY][2].append(["hclan hall enter", first, CLAN_ACCESS])
        for room in wings:
            rooms[room][3] += f"\nAssigned clan: {tag}"
            for name, target in zip(("entry", "commons", "meeting"), wings):
                if target != room:
                    rooms[room][2].append([f"hclan hall {name}", target, CLAN_ACCESS])


def collect(rooms_path, layout):
    rooms = {}
    by_group = defaultdict(list)
    skipped = 0
    for path in sorted(rooms_path.iterdir()):
        match = ROOM_PATTERN.fullmatch(path.name)
        if not match or path.is_symlink() or not path.is_file():
            continue
        room_id = int(match[1])
        try:
            room = read_room(path, room_id)
        except FileNotFoundError:
            room = None
        if room is None:
            skipped += 1
            continue
        rooms[room_id] = room
        by_group[room_id // 100].append(room_id)
    if not rooms:
        raise RuntimeError("No readable room records. Keeping the last successful atlas.")

    add_hall_paths(rooms, hall_assignments(rooms_path))
    links = Counter()
    for room_id, _, exits, _ in rooms.values():
        for _, target, flags in exits:
            source_group, target_group = room_id // 100, target // 100
            if target in rooms and source_group != target_group and not flags & NON_PUBLIC_EXIT:
                links[tuple(sorted((source_group, target_group)))] += 1

    groups = []
    unmapped = 0
    bottom = max(item[2] for item in layout.values())
    for group_id, members in sorted(by_group.items()):
        if str(group_id) in layout:
            name, x, y, anchor = layout[str(group_id)]
        else:
            name = f"Rooms {group_id * 100}–{group_id * 100 + 99}"
            if group_id == 69:
                name = "Staff rooms"
            x, y = 100 + unmapped % 8 * 90, bottom + 90 + unmapped // 8 * 70
            anchor = members[0]
            unmapped += 1
        groups.append([group_id, name, x, y, len(members), anchor if anchor in rooms else members[0]])
    return {
        "rooms": list(rooms.values()),
        "groups": groups,
        "links": [[a, b, count] for (a, b), count in sorted(links.items())],
        "skipped": skipped,
        "updatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rooms", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    layout = json.loads(Path(__file__).with_name("layout.json").read_text())
    snapshot = collect(args.rooms, layout)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=args.output.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(snapshot, stream, separators=(",", ":"))
            stream.flush()
            os.fchmod(stream.fileno(), 0o640)
            os.fsync(stream.fileno())
        temporary.replace(args.output)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)
    print(f"World atlas: {len(snapshot['rooms'])} rooms, {len(snapshot['groups'])} groups, "
          f"{snapshot['skipped']} unreadable records")


if __name__ == "__main__":
    main()
