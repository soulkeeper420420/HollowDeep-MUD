"""Plan the reviewed Bard trainer change without writing or activating a world.

The caller must use the native ELF32 room ABI (480-byte room / 44-byte exit),
review the baseline, and perform its own builder-range, drift, idle-server and
rollback checks before activation.  Fresh portable worlds use the pinned
original room; a live release may supply its separately reviewed SHA-256.
"""
import hashlib
import os
from pathlib import Path
import re
import stat
import struct

ROOM_ID = 2048
ROOM_PATH = "rooms/r02048"
ROUTE_IDS = (2034, 2047, ROOM_ID)
ORIGINAL_ROOM_SHA256 = "a95c9959b80f6db146105b6c94fd48c77a4ea91686098b210d7fd58307bd6d43"
ROOM_BYTES = 480
EXIT_BYTES = 44
FLAGS_OFFSET = 184
TRAINING_MASK = 0x78
BARD_TRAINING_FLAGS = 0x48
MAX_ROOM_BYTES = 64 * 1024
MAX_DESCRIPTION_BYTES = 4096
TRAINING_TEXT = (
    b"Between performances, veteran bards teach voice, rhythm, and stagecraft.\n"
    b"Bards may train here when they have enough experience and gold.\n"
    b"Use hclass progress to review the requirements, then use train.\n"
)
_ROOM_NAMES = {
    2034: "Tower Lane/Ivory Way Intersection",
    2047: "Kista Amphitheater Main Seating",
    ROOM_ID: "Kista Amphitheater Stage",
}
_ROUTE_EXITS = {
    2034: (("west", 2503), ("north", 2519), ("south", 2521), ("east", 2047)),
    2047: (("south", 2046), ("west", 2034), ("north", ROOM_ID)),
    ROOM_ID: (("south", 2047),),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def _cstring(data):
    if b"\0" not in data:
        raise ValueError("Native room or exit name is not terminated")
    name = data.split(b"\0", 1)[0]
    if not name or any(value < 32 or value > 126 for value in name):
        raise ValueError("Native room or exit name is not printable ASCII")
    return name.decode("ascii")


def _room_exits(number, data):
    if not isinstance(data, bytes) or not ROOM_BYTES + 4 <= len(data) <= MAX_ROOM_BYTES:
        raise ValueError("Native room size is outside the reviewed bounds")
    if struct.unpack_from("<h", data)[0] != number:
        raise ValueError("Native room ID differs from the reviewed room")
    if _cstring(data[2:82]) != _ROOM_NAMES[number]:
        raise ValueError("Native room name differs from the reviewed room")
    if data[96:98] != b"\0\0" or data[98:101] != b"\0\0\0":
        raise ValueError("Reviewed public room gained entry limits, a special or a trap")
    if data[FLAGS_OFFSET:FLAGS_OFFSET + 8] != bytes(8):
        raise ValueError("Reviewed public room flags changed")
    count = struct.unpack_from("<i", data, ROOM_BYTES)[0]
    if count != len(_ROUTE_EXITS[number]):
        raise ValueError("Reviewed public exit count changed")
    end = ROOM_BYTES + 4 + count * EXIT_BYTES
    if end > len(data):
        raise ValueError("Native public exit list is truncated")
    for index, (direction, destination) in enumerate(_ROUTE_EXITS[number]):
        start = ROOM_BYTES + 4 + index * EXIT_BYTES
        record = data[start:start + EXIT_BYTES]
        if (_cstring(record[:20]), struct.unpack_from("<h", record, 20)[0]) != (direction, destination):
            raise ValueError("Reviewed public route changed")
        if record[22:26] != bytes(4):
            raise ValueError("Reviewed public route gained exit restrictions")
    return end


def validate_route(rooms):
    """Require the reviewed public intersection, seating and stage records."""
    if set(rooms) != set(ROUTE_IDS):
        raise ValueError("Supply exactly the three reviewed public route rooms")
    for number in ROUTE_IDS:
        _room_exits(number, rooms[number])


def _description_spans(data, start):
    # This reviewed stage has no serialized creatures or objects. Refuse to
    # rebuild an unfamiliar entity tree or accidentally remove its contents.
    if start + 8 > len(data):
        raise ValueError("Native room entity counts are truncated")
    if struct.unpack_from("<ii", data, start) != (0, 0):
        raise ValueError("Reviewed stage contains stored monsters or objects")
    position = start + 8
    spans = []
    for _ in range(3):
        begin = position
        if position + 4 > len(data):
            raise ValueError("Native room description length is truncated")
        length = struct.unpack_from("<i", data, position)[0]
        position += 4
        if length < 0 or length > MAX_DESCRIPTION_BYTES or position + length > len(data):
            raise ValueError("Native room description length is invalid")
        value = data[position:position + length]
        if value and (value[-1:] != b"\0" or b"\0" in value[:-1] or
                      any(byte not in (9, 10, 13) and not 32 <= byte <= 126 for byte in value[:-1])):
            raise ValueError("Native room description is not terminated printable text")
        position += length
        spans.append((begin, position, value))
    if position != len(data):
        raise ValueError("Native room has an unrecognized trailing record")
    return spans


def patch_room(data, *, expected_sha256=ORIGINAL_ROOM_SHA256):
    """Return the Bard stage bytes only when the supplied baseline is exact.

    This is intentionally not an idempotent write operation. An already
    changed room must be handled by the caller's reviewed deployment journal.
    Only flag byte 184 and the long-description length/value are replaced.
    """
    if not isinstance(expected_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ValueError("Supply a reviewed lowercase SHA-256 baseline")
    if not isinstance(data, bytes) or len(data) > MAX_ROOM_BYTES:
        raise ValueError("Native room size is outside the reviewed bounds")
    if digest(data) != expected_sha256:
        raise ValueError("Bard stage differs from the reviewed SHA-256 baseline")
    end = _room_exits(ROOM_ID, data)
    _, (begin, after, description), _ = _description_spans(data, end)
    if not description or TRAINING_TEXT in description:
        raise ValueError("Bard stage requires an original, nonempty long description")
    updated_description = description[:-1] + b"\n\n" + TRAINING_TEXT + b"\0"
    if len(updated_description) > MAX_DESCRIPTION_BYTES:
        raise ValueError("Bard instruction exceeds the native description bound")
    prefix = bytearray(data[:begin])
    prefix[FLAGS_OFFSET] = (prefix[FLAGS_OFFSET] & ~TRAINING_MASK) | BARD_TRAINING_FLAGS
    return bytes(prefix) + struct.pack("<i", len(updated_description)) + updated_description + data[after:]


def _read_room(directory_fd, number):
    try:
        fd = os.open(f"r{number:05d}", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                     dir_fd=directory_fd)
        with os.fdopen(fd, "rb") as source:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_ROOM_BYTES:
                raise ValueError("Expected a bounded regular native room file")
            data = source.read(MAX_ROOM_BYTES + 1)
            if len(data) != info.st_size:
                raise ValueError("Native room changed while it was being read")
            return data
    except OSError as error:
        raise ValueError("Cannot read a reviewed native room as a regular file") from error


def plan_world_update(world, *, expected_sha256=ORIGINAL_ROOM_SHA256):
    """Read three rooms and return (single-room update, all route baselines).

    No files are created, modified, or activated. The baseline mapping must be
    checked again under the deployment lock before replacing the stage.
    """
    world = Path(world)
    if world.is_symlink():
        raise ValueError("World must not be a symbolic link")
    try:
        directory_fd = os.open(world / "rooms", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as error:
        raise ValueError("Expected a regular native rooms directory") from error
    try:
        rooms = {number: _read_room(directory_fd, number) for number in ROUTE_IDS}
    finally:
        os.close(directory_fd)
    validate_route(rooms)
    updated = patch_room(rooms[ROOM_ID], expected_sha256=expected_sha256)
    baseline = {f"rooms/r{number:05d}": digest(rooms[number]) for number in ROUTE_IDS}
    return {ROOM_PATH: updated}, baseline
