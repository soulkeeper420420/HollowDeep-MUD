"""Build the reserved Oceancrest Guild Registry and clan hall room files."""
import struct

from home_rooms import (FLAGS_OFFSET, ROOM_BYTES, SAFE_FLAGS, _descriptions,
                        _exit, _exits, digest, plan_reserved_rooms)

APPROACH = 757
REGISTRY = 8600
PLOTS = 24
ROOMS_PER_HALL = 3
END = REGISTRY + 1 + PLOTS * ROOMS_PER_HALL
APPROACH_SHA = "41fb285e89a592e0befd12b328cd87cd6e48f314c89d159672d1686b72cb5c41"
WING_NAMES = ("Entry", "Commons", "Meeting Room")
WING_DESCRIPTIONS = (
    "Salt air drifts through the oak doors. A staircase leads toward the commons.",
    "Brass lamps warm a long table. The clan noticeboard hangs near the meeting chamber.",
    "High windows overlook Oceancrest. Chairs encircle a table beneath a polished beam.",
)


def patch_approach(data):
    if digest(data) != APPROACH_SHA:
        raise ValueError("Oceancrest Circle differs from the reviewed room")
    exits, end = _exits(APPROACH, data)
    _, (start, after, description), _ = _descriptions(data, end)
    description = (description[:-1] + b"\n\nA carved arch leads to the Guild Registry."
                   b" Use go guildhall to enter.\n\0")
    return (data[:ROOM_BYTES] + struct.pack("<i", len(exits) + 1)
            + b"".join(exits) + _exit("guildhall", REGISTRY)
            + data[end:start] + struct.pack("<i", len(description))
            + description + data[after:])


def fresh_room(number):
    if not REGISTRY <= number < END:
        raise ValueError("Room is outside the Oceancrest hall reservation")
    if number == REGISTRY:
        title = "Oceancrest Guild Registry"
        description = ("Clan leaders may claim one hall here with hclan hall claim.\n"
                       "Members can enter their hall with hclan hall enter.\n"
                       "Use hclan hall for commands, or out to return to Oceancrest Circle.")
        edges = [("out", APPROACH)]
    else:
        plot, wing = divmod(number - REGISTRY - 1, ROOMS_PER_HALL)
        title = f"Oceancrest Guild Hall {plot + 1:02d} - {WING_NAMES[wing]}"
        description = (WING_DESCRIPTIONS[wing]
                       + "\nUse hclan hall entry, commons, meeting, notice or leave.")
        # A public exit remains visible to the native room parser. Virtual
        # edges between private rooms use the checked clan hall command.
        edges = [("out", REGISTRY)]
    header = bytearray(ROOM_BYTES)
    struct.pack_into("<h", header, 0, number)
    encoded = title.encode("ascii")
    header[2:2 + len(encoded)] = encoded
    for flag in SAFE_FLAGS:
        header[FLAGS_OFFSET + flag // 8] |= 1 << (flag % 8)
    descriptions = (encoded + b"\0", description.encode("ascii") + b"\n\0", b"")
    return (bytes(header) + struct.pack("<i", len(edges))
            + b"".join(_exit(name, target) for name, target in edges)
            + struct.pack("<ii", 0, 0)
            + b"".join(struct.pack("<i", len(value)) + value for value in descriptions))


def plan_world_update(world):
    return plan_reserved_rooms(world, APPROACH, REGISTRY, END, patch_approach, fresh_room)
