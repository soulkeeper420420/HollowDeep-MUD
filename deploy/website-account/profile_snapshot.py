"""Strict decoder for the native, deliberately small HDPROFILE1 self-export."""
from map_snapshot import (SnapshotError, identity_valid, current_identity,
                          read_file, integer, label, valid_label)

MAX_PROFILE = 16384
STATS = ("level", "health", "health_max", "mana", "mana_max", "strength",
         "dexterity", "constitution", "intelligence", "piety", "experience", "gold")
LIMITS = (255, 32767, 32767, 32767, 32767, 255, 255, 255, 255, 255,
          2147483647, 2147483647)
WEAPONS = ("Sharp", "Thrust", "Blunt", "Pole", "Missile")
REALMS = ("Earth", "Wind", "Fire", "Water", "Void")
SLOTS = ("Body", "Arms", "Legs", "Neck 1", "Neck 2", "Hands", "Head", "Feet",
         "Finger 1", "Finger 2", "Finger 3", "Finger 4", "Finger 5", "Finger 6",
         "Finger 7", "Finger 8", "Held", "Shield", "Face", "Weapon")


def bounded(value, limit, minimum=0):
    if type(value) is not int or not minimum <= value <= limit:
        raise SnapshotError("Invalid profile number")
    return value


def validate_profile(profile):
    if not isinstance(profile, dict) or set(profile) != {"recorded", "stats", "weapons", "realms", "equipment"}:
        raise SnapshotError("Invalid profile schema")
    bounded(profile["recorded"], 4102444800, 1)
    stats = profile["stats"]
    if not isinstance(stats, dict) or set(stats) != set(STATS):
        raise SnapshotError("Invalid statistics")
    for field, maximum in zip(STATS, LIMITS):
        bounded(stats[field], maximum, 1 if field in ("level", "health_max") else 0)
    weapons, realms = profile["weapons"], profile["realms"]
    if not isinstance(weapons, list) or len(weapons) != 5 or not isinstance(realms, list) or len(realms) not in (4, 5):
        raise SnapshotError("Invalid training")
    for points in weapons + realms:
        bounded(points, 2147483647)
    equipment = profile["equipment"]
    if not isinstance(equipment, list) or len(equipment) > len(SLOTS):
        raise SnapshotError("Invalid equipment")
    last = 0
    for item in equipment:
        if not isinstance(item, dict) or set(item) != {"slot", "name"}:
            raise SnapshotError("Invalid item")
        slot = bounded(item["slot"], len(SLOTS), 1)
        if slot <= last or not valid_label(item["name"], 80):
            raise SnapshotError("Invalid equipment order or label")
        last = slot
    return profile


def decode_profile(raw):
    if not isinstance(raw, bytes) or not raw.endswith(b"\n") or not 0 < len(raw) < MAX_PROFILE:
        raise SnapshotError("Invalid profile size")
    lines = raw[:-1].split(b"\n")
    if not 4 <= len(lines) <= 25 or any(not row or len(row) >= 255 for row in lines):
        raise SnapshotError("Invalid profile records")
    header, stats, weapons, realms = (row.split(b" ") for row in lines[:4])
    if not (len(header) == 2 and header[0] == b"HDPROFILE1" and
            len(stats) == 13 and stats[0] == b"S" and
            len(weapons) == 6 and weapons[0] == b"W" and
            len(realms) == 5 and realms[0] == b"M"):
        raise SnapshotError("Invalid profile header")
    result = {
        "recorded": integer(header[1], 4102444800),
        "stats": {k: integer(v, lim) for k, v, lim in zip(STATS, stats[1:], LIMITS)},
        "weapons": [integer(n, 2147483647) for n in weapons[1:]],
        "realms": [integer(n, 2147483647) for n in realms[1:]],
        "equipment": [],
    }
    remaining = lines[4:]
    if remaining and remaining[0].startswith(b"V "):
        row = remaining.pop(0).split(b" ")
        if len(row) != 2:
            raise SnapshotError("Invalid Void record")
        result["realms"].append(integer(row[1], 2147483647))
    for line in remaining:
        row = line.split(b" ")
        if len(row) != 3 or row[0] != b"E":
            raise SnapshotError("Invalid equipment record")
        result["equipment"].append({"slot": integer(row[1], len(SLOTS)),
                                    "name": label(row[2], 80)})
    return validate_profile(result)


def profile_snapshot(dirfd, name, generation, native_uid):
    if not identity_valid(name, generation):
        raise SnapshotError("Invalid identity")
    current_identity(dirfd, name, generation, native_uid)
    try:
        data = read_file(dirfd, generation + ".profile", native_uid, MAX_PROFILE)
    except FileNotFoundError:
        result = None
    else:
        result = decode_profile(data)
    # Includes the missing-file case: distinguish no record from retired link.
    current_identity(dirfd, name, generation, native_uid)
    return result
