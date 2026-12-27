"""Plan a public Oceancrest training academy without writing existing worlds.

Ten native classes (including the Mage-backed Necromancer and Warlock)
use the original class training flags. No class, XP, fee or remort changes.
Existing-world installation requires separately pinned entrance bytes, a
fresh reference/range scan, private replay and the normal maintenance gate.
"""
import importlib.util
from pathlib import Path
import re
import struct

spec = importlib.util.spec_from_file_location("training_room_codec", Path(__file__).with_name("home_rooms.py"))
native = importlib.util.module_from_spec(spec)
spec.loader.exec_module(native)

ENTRANCE = 1000
LOBBY = 8971
STOP = 8982
CLASSES = ("Assassin", "Barbarian", "Cleric", "Fighter", "Mage",
           "Paladin", "Ranger", "Thief", "Bard", "Monk")
ROOM_IDS = (ENTRANCE, *range(LOBBY, STOP))
ORIGINAL_SHA = "7544bb824c0d71d620a99f742d5105dcbbbd7baeba7079c0e24b31cd42f1209d"
EXIT = "academy"
ORIGINAL_EXITS = {"north": 1001, "east": 1002, "south": 1003, "west": 1004}
SAFE_FLAGS = (11, 35)  # RNOKIL, RNDOOR. Never use a staff class ID.


def patch_entrance(raw, expected_sha256=ORIGINAL_SHA):
    if not isinstance(expected_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ValueError("Supply a separately reviewed entrance SHA-256")
    if native.digest(raw) != expected_sha256:
        raise ValueError("Training entrance baseline changed")
    exits, end = native._exits(ENTRANCE, raw)
    if native._name(raw[2:82]) != "Oceancrest Memorial Fountain" or any(raw[96:104]):
        raise ValueError("Training entrance identity, level restrictions or trap changed")
    allowed = sum(1 << n for n in (11, 13, 35))
    if int.from_bytes(raw[184:192], "little") & ~allowed:
        raise ValueError("Training entrance has unreviewed room restrictions")
    seen = {}
    for record in exits:
        direction = native._name(record[:20]).casefold()
        if direction in seen or direction == EXIT:
            raise ValueError("Duplicate exit or academy already present")
        seen[direction] = struct.unpack_from("<h", record, 20)[0]
        if direction in ORIGINAL_EXITS and (record[22:26] != bytes(4) or record[40] != 0):
            raise ValueError("Original public approach gained restrictions")
    if any(seen.get(k) != v for k, v in ORIGINAL_EXITS.items()):
        raise ValueError("Original public fountain exits changed")
    # Preserve every existing exit, description, counter and entity byte.
    return raw[:480] + struct.pack("<i", len(exits)+1) + b"".join(exits) + native._exit(EXIT, LOBBY) + raw[end:]


def training_flags(class_id):
    if not 0 <= class_id <= 10:
        raise ValueError("Not a native player class")
    return sum(1 << (6-i) for i in range(4) if class_id & (1 << i))


def fresh_room(number):
    if not LOBBY <= number < STOP:
        raise ValueError("Not an academy room")
    class_id = number - LOBBY
    if class_id == 0:
        name = "Oceancrest Training Academy"
        description = ("A quiet public academy welcomes every adventurer. "
                       "Choose your class hall: " + ", ".join(c.lower() for c in CLASSES) +
                       ". Necromancers and Warlocks train in the mage hall. "
                       "Use go <class> to enter, hclass progress to review requirements, "
                       "and train when ready. Use go out to return to the fountain.")
        exits = [("out", ENTRANCE)] + [(c.lower(), LOBBY+i) for i,c in enumerate(CLASSES,1)]
    else:
        name = "Oceancrest " + CLASSES[class_id-1] + " Training Hall"
        description = ("This public hall provides unrestricted training for " + CLASSES[class_id-1] +
                       " adventurers at every supported level. "
                       "Use hclass progress, then train when your requirements are met. ")
        if class_id == 5:
            description += "Mages, Necromancers and Warlocks share this native class hall. "
        description += "Use go out to return to the academy."
        exits = [("out", LOBBY)]
    header = bytearray(480)
    struct.pack_into("<h", header, 0, number)
    header[2:2+len(name)] = name.encode("ascii")
    header[184] = training_flags(class_id)
    for bit in SAFE_FLAGS:
        header[184+bit//8] |= 1 << (bit%8)
    texts = (name.encode("ascii")+b"\0", description.encode("ascii")+b"\0", b"")
    return (bytes(header) + struct.pack("<i", len(exits)) +
            b"".join(native._exit(*e) for e in exits) + bytes(8) +
            b"".join(struct.pack("<i", len(t))+t for t in texts))


def plan_world_update(world, *, expected_sha256=ORIGINAL_SHA):
    """Return proposed room bytes and reviewed entrance baseline, no writes."""
    return native.plan_reserved_rooms(world, ENTRANCE, LOBBY, STOP,
                                      lambda raw: patch_entrance(raw, expected_sha256),
                                      fresh_room)
