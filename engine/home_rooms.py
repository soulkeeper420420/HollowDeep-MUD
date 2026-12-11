"""Plan native player-home rooms without changing a world.

The deployment adapter repeats this read-only plan under its update lock.
Only the reviewed public approach is edited. Private rooms have no public
inbound exits; the home command checks the owner's current saved guest list.
"""
import hashlib
import os
from pathlib import Path
import re
import stat
import struct

APPROACH = 2034
REGISTRY = 8500
FIRST_HOME = 8501
PLOTS = 64
ROOM_IDS = (APPROACH, *range(REGISTRY, FIRST_HOME + PLOTS))
ROOM_PATHS = frozenset(f"rooms/r{number:05d}" for number in ROOM_IDS)
APPROACH_SHA256 = "ae8484da0f3b8cfd06e86ac3c4a9ccb5d843af1999d2090814cf3092bdd51f15"
APPROACH_SHA = APPROACH_SHA256
ROOM_BYTES = 480
EXIT_BYTES = 44
FLAGS_OFFSET = 184
MAX_ROOM_BYTES = 2 * 1024 * 1024
MAX_ROOMS = 16000
MAX_DIRECTORY_ENTRIES = MAX_ROOMS + 256
SAFE_FLAGS = (11, 12, 17, 28, 35)
APPROACH_EXITS = (("west", 2503), ("north", 2519), ("south", 2521), ("east", 2047))
GUIDANCE = b"A lantern-lit arch marked 'residences' leads to the Kista Housing Registry.\nUse go residences to visit.\n"
# Exact native read_rom marks a short room-header read as an error and returns
# -1. These two reviewed, unchanged legacy files cannot create loaded rooms.
UNLOADABLE_LEGACY = {
    "r02323": (388, "c2c9c132ffbf404ba7a434c2de8e86dfdb7b37de2c26ae9e49cc315ef12a9bd0"),
    "r03470": (19, "908ab01555ccc9ec1a3e4f8ae71dec6d85de3daa7be17a393b5b24f14c33fdac"),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def _name(data):
    if b"\0" not in data:
        raise ValueError("Native room name is not terminated")
    value = data.split(b"\0", 1)[0]
    if not value or any(byte < 32 or byte > 126 for byte in value):
        raise ValueError("Native room name is not printable")
    return value.decode("ascii")


def _exit(name, destination):
    value = bytearray(EXIT_BYTES)
    encoded = name.encode("ascii")
    if not encoded or len(encoded) >= 20:
        raise ValueError("Invalid native exit name")
    value[:len(encoded)] = encoded
    struct.pack_into("<h", value, 20, destination)
    return bytes(value)


def _exits(number, data):
    if not ROOM_BYTES + 4 <= len(data) <= MAX_ROOM_BYTES:
        raise ValueError("Native room size is outside the reviewed bound")
    if number is not None and struct.unpack_from("<h", data)[0] != number:
        raise ValueError("Native room identity differs from its filename")
    count = struct.unpack_from("<i", data, ROOM_BYTES)[0]
    if not 0 <= count <= 256:
        raise ValueError("Native room exit count is invalid")
    end = ROOM_BYTES + 4 + count * EXIT_BYTES
    if end > len(data):
        raise ValueError("Native exit list is truncated")
    records = [data[ROOM_BYTES + 4 + n * EXIT_BYTES:ROOM_BYTES + 4 + (n + 1) * EXIT_BYTES]
               for n in range(count)]
    return records, end


def _descriptions(data, start):
    if start + 8 > len(data) or struct.unpack_from("<ii", data, start) != (0, 0):
        raise ValueError("The reviewed approach contains stored creatures or objects")
    position = start + 8
    spans = []
    for _ in range(3):
        begin = position
        if position + 4 > len(data):
            raise ValueError("Native description length is truncated")
        length = struct.unpack_from("<i", data, position)[0]
        position += 4
        if not 0 <= length <= 4096 or position + length > len(data):
            raise ValueError("Native description length is invalid")
        value = data[position:position + length]
        if value and (value[-1:] != b"\0" or b"\0" in value[:-1] or
                      any(byte not in (9, 10, 13) and not 32 <= byte <= 126 for byte in value[:-1])):
            raise ValueError("Native description is not terminated printable text")
        position += length
        spans.append((begin, position, value))
    if position != len(data):
        raise ValueError("Unexpected trailing native room data")
    return spans


def patch_approach(data):
    if not isinstance(data, bytes) or digest(data) != APPROACH_SHA256:
        raise ValueError("The public approach differs from its reviewed SHA-256")
    records, end = _exits(APPROACH, data)
    if (_name(data[2:82]) != "Tower Lane/Ivory Way Intersection" or
            data[96:101] != bytes(5) or data[FLAGS_OFFSET:FLAGS_OFFSET + 8] != bytes(8) or
            tuple((_name(record[:20]), struct.unpack_from("<h", record, 20)[0])
                  for record in records) != APPROACH_EXITS or
            any(record[22:26] != bytes(4) for record in records)):
        raise ValueError("The public approach metadata or existing exits changed")
    _, (begin, after, description), _ = _descriptions(data, end)
    if not description:
        raise ValueError("The public approach description is empty")
    updated = description[:-1] + b"\n\n" + GUIDANCE + b"\0"
    if len(updated) > 4096:
        raise ValueError("The public approach description is too long")
    return (data[:ROOM_BYTES] + struct.pack("<i", len(records) + 1) + b"".join(records) +
            _exit("residences", REGISTRY) + data[end:begin] +
            struct.pack("<i", len(updated)) + updated + data[after:])


def fresh_room(number):
    if number not in range(REGISTRY, FIRST_HOME + PLOTS):
        raise ValueError("Room is outside the reserved housing district")
    registry = number == REGISTRY
    title = "Kista Housing Registry" if registry else f"Lantern Row Home {number - FIRST_HOME + 1:02d}"
    header = bytearray(ROOM_BYTES)
    struct.pack_into("<h", header, 0, number)
    header[2:2 + len(title)] = title.encode("ascii")
    for flag in SAFE_FLAGS:
        header[FLAGS_OFFSET + flag // 8] |= 1 << (flag % 8)
    if registry:
        description = (
            "Warm lanterns illuminate a row of brass house keys above the registry desk.\n"
            "Lantern Row offers one permanent home per character for 100,000 gold.\n"
            "You must have reached level 5. Use hhome buy to review a purchase.\n"
            "Owners can store up to 20 items, including contents, and invite eight named guests.\n"
            "Use hhome list, hhome enter, or hhome enter <owner> to visit an invited home.\n"
            "Use out to return to Tower Lane.\n"
        )
    else:
        description = (
            "Soft lamplight rests on stone walls and a polished oak storage chest.\n"
            "This private home belongs to its registered owner. Named guests may visit.\n"
            "The owner can use hhome storage, hhome store <item>, and hhome take <slot>.\n"
            "Keep belongings in the chest; loose items cannot be left on the floor.\n"
            "Use out or hhome leave to return to the Kista Housing Registry.\n"
        )
    values = (title.encode("ascii") + b"\0", description.encode("ascii") + b"\0", b"")
    return (bytes(header) + struct.pack("<i", 1) + _exit("out", APPROACH if registry else REGISTRY) +
            struct.pack("<ii", 0, 0) + b"".join(struct.pack("<i", len(value)) + value for value in values))


def _read(directory_fd, name, maximum=MAX_ROOM_BYTES):
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd)
        with os.fdopen(fd, "rb") as source:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > maximum:
                raise ValueError("Expected a bounded regular native file")
            data = source.read(maximum + 1)
            if len(data) != info.st_size:
                raise ValueError("Native file changed during inspection")
            return data
    except OSError as error:
        raise ValueError("Cannot read a native file safely") from error


def check_builder_ranges(world, protected_rooms=ROOM_IDS):
    """Match the reviewed builder-registry format and reserve every edited room."""
    try:
        directory_fd = os.open(Path(world) / "hollowdeep-data",
                               os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return
    except OSError as error:
        raise ValueError("Expected a regular builder registry directory") from error
    try:
        try:
            os.stat("builders.db", dir_fd=directory_fd, follow_symlinks=False)
        except FileNotFoundError:
            return
        data = _read(directory_fd, "builders.db", 65536)
    finally:
        os.close(directory_fd)
    try:
        fields = data.decode("ascii").split()
        if len(fields) < 3 or fields[:2] != ["HOLLOWDEEP_BUILDERS", "1"]:
            raise ValueError("Unexpected builder registry format")
        count = int(fields[2])
        if count < 0 or count > 128 or len(fields) != 3 + 3 * count:
            raise ValueError("Unexpected builder registry length")
        for n in range(3, len(fields), 3):
            first, last = map(int, fields[n + 1:n + 3])
            if not 2 <= first <= last:
                raise ValueError("Invalid builder room range")
            if any(first <= room <= last for room in protected_rooms):
                raise ValueError("A builder assignment overlaps the housing release")
    except (UnicodeError, OverflowError) as error:
        raise ValueError("Invalid builder registry contents") from error


def plan_reserved_rooms(world, approach_id, registry, stop, patch, make_room):
    """Return deterministic updates and the one modified-room baseline.

    Reject any existing reserved room, trap or exit aimed into the district.
    Legacy filename/header mismatches outside the district do not hide edges.
    Only the two exact short files above are known to be unloadable. The room
    and builder scans must be repeated immediately before release installation.
    No existing entity tree is decoded or rebuilt, and no file is changed.
    """
    world = Path(world)
    if world.is_symlink():
        raise ValueError("World must not be a symbolic link")
    try:
        directory_fd = os.open(world / "rooms", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as error:
        raise ValueError("Expected a regular native rooms directory") from error
    try:
        entries = []
        with os.scandir(directory_fd) as inventory:
            for entry in inventory:
                entries.append(entry.name)
                if len(entries) > MAX_DIRECTORY_ENTRIES:
                    raise ValueError("Native room directory exceeds its bounded inventory")
        reserved = {f"r{number:05d}" for number in range(registry, stop)}
        if reserved.intersection(entries):
            raise ValueError("A reserved housing room already exists")
        approach = _read(directory_fd, f"r{approach_id:05d}")
        updated = patch(approach)
        for name in entries:
            if not re.fullmatch(r"r[0-9]{5}", name):
                continue
            number = int(name[1:])
            data = approach if number == approach_id else _read(directory_fd, name)
            if name in UNLOADABLE_LEGACY:
                length, expected = UNLOADABLE_LEGACY[name]
                if len(data) != length or digest(data) != expected:
                    raise ValueError("An audited unloadable legacy room changed")
                continue
            records, _ = _exits(None, data)
            embedded = struct.unpack_from("<h", data)[0]
            if registry <= embedded < stop:
                raise ValueError("An existing room header aliases the housing district")
            targets = [struct.unpack_from("<h", data, 102)[0]]
            targets.extend(struct.unpack_from("<h", record, 20)[0] for record in records)
            if any(registry <= destination < stop for destination in targets):
                raise ValueError("An existing trap or exit already targets the housing district")
    finally:
        os.close(directory_fd)
    check_builder_ranges(world, (approach_id, *range(registry, stop)))
    updates = {f"rooms/r{approach_id:05d}": updated}
    updates.update({f"rooms/r{number:05d}": make_room(number) for number in range(registry, stop)})
    return updates, {f"rooms/r{approach_id:05d}": digest(approach)}


def plan_world_update(world):
    return plan_reserved_rooms(world, APPROACH, REGISTRY, FIRST_HOME + PLOTS, patch_approach, fresh_room)


def prepare(world):
    return plan_world_update(world)
