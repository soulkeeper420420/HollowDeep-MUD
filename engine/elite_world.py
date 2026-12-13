#!/usr/bin/env python3
"""Plan and stage three native regional elites without changing a world.

The IDs are a release reservation, not permission to overwrite an existing
template. Run the collision scan again under the native updater's lock before
installing any staged bytes. This tool deliberately has no apply mode.
"""
import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct

from home_rooms import (MAX_DIRECTORY_ENTRIES, MAX_ROOM_BYTES, UNLOADABLE_LEGACY,
                        _exits, _name, check_builder_ranges)

CREATURE_BYTES = 1184
TEMPLATES_PER_FILE = 100
TEMPLATE_FILE_BYTES = CREATURE_BYTES * TEMPLATES_PER_FILE
MAX_TEMPLATE_ENTRIES = 8192
MAX_AUDIT_BYTES = 256 * 1024 * 1024
RESPAWN_SECONDS = 3600
PERMANENT_OFFSET = 216
PERMANENT_BYTES = 12
TEMPLATE_PATH = "objmon/m08"


@dataclass(frozen=True)
class Elite:
    template: int
    room: int
    room_name: str
    name: str
    key: str
    second: str
    description: str
    level: int
    hp: int
    xp: int
    gold: int
    armor: int
    thaco: int
    ndice: int
    sdice: int
    pdice: int
    strength: int
    dexterity: int
    constitution: int
    intelligence: int
    piety: int
    male: bool


ELITES = (
    Elite(800, 256, "Cramped Sewer Alcove", "Guttermaw Broodmother",
          "guttermaw", "broodmother", "Scarred sewer fur parts around a nest of razor-sharp fangs.",
          5, 90, 110, 25, 60, 15, 2, 4, 1, 12, 12, 14, 3, 4, False),
    Elite(801, 3042, "Goblin Meeting Room", "Ironbanner Captain",
          "ironbanner", "captain", "A veteran goblin watches from behind a battered iron shield.",
          8, 160, 250, 50, 40, 12, 3, 3, 1, 16, 14, 15, 10, 5, True),
    Elite(802, 2058, "Moat Around the Kista Towers", "Old Moatback",
          "moatback", "crocodile", "Dark overlapping scales cover this immense, patient crocodile.",
          10, 210, 400, 0, 20, 10, 3, 4, 2, 17, 12, 17, 4, 3, True),
)
TEMPLATE_IDS = frozenset(elite.template for elite in ELITES)
ROOM_IDS = frozenset(elite.room for elite in ELITES)
ROOM_PATHS = frozenset(f"rooms/r{number:05d}" for number in ROOM_IDS)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def _text(record, start, size, value):
    encoded = value.encode("ascii")
    if not encoded or len(encoded) >= size or any(byte < 32 or byte > 126 for byte in encoded):
        raise ValueError("Elite text does not fit a terminated native field")
    record[start:start + len(encoded)] = encoded


def native_template(elite):
    """A clean little-endian 32-bit Mordor creature template, never a save."""
    if elite not in ELITES:
        raise ValueError("Elite is outside the reviewed catalogue")
    record = bytearray(CREATURE_BYTES)
    _text(record, 0, 80, elite.name)
    _text(record, 80, 80, elite.description)
    _text(record, 255, 20, elite.key)
    _text(record, 275, 20, elite.second)
    _text(record, 295, 20, "elite")
    struct.pack_into("<h", record, 316, -1)
    record[318] = elite.level
    record[319] = 1  # MONSTER; class/race/wander remain zero.
    struct.pack_into("<h", record, 324, -200)
    record[326:331] = bytes((elite.strength, elite.dexterity, elite.constitution,
                             elite.intelligence, elite.piety))
    struct.pack_into("<hh", record, 332, elite.hp, elite.hp)
    record[340:342] = bytes((elite.armor, elite.thaco))
    struct.pack_into("<ii", record, 344, elite.xp, elite.gold)
    struct.pack_into("<hhh", record, 352, elite.ndice, elite.sdice, elite.pdice)
    # MNOPRE, MUNSTL and fixed native gold. No aggressive, charm, follow,
    # unkillable or permanent bit; add_permcrt_rom sets MPERMT at placement.
    flags = (5, 15, 25, 12) if elite.male else (5, 15, 25)
    for flag in flags:
        record[412 + flag // 8] |= 1 << (flag % 8)
    return bytes(record)


def _open_directory(path):
    """Open each directory component without following symbolic links."""
    path = Path(os.path.abspath(path))
    fd = os.open(path.anchor, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in path.parts[1:]:
            following = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                dir_fd=fd)
            os.close(fd)
            fd = following
        return fd
    except OSError:
        os.close(fd)
        raise


def _inventory(directory_fd, limit):
    entries = []
    with os.scandir(directory_fd) as directory:
        for entry in directory:
            entries.append(entry.name)
            if len(entries) > limit:
                raise ValueError("Native directory exceeds its bounded inventory")
    return sorted(entries)


def _read(directory_fd, name, maximum):
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                     dir_fd=directory_fd)
        with os.fdopen(fd, "rb") as source:
            before = os.fstat(source.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > maximum:
                raise ValueError("Expected a bounded, single-link regular native file")
            data = source.read(maximum + 1)
            after = os.fstat(source.fileno())
            identity = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
            if (len(data) != before.st_size or
                    any(getattr(before, item) != getattr(after, item) for item in identity)):
                raise ValueError("Native file changed during inspection")
            return data
    except OSError as error:
        raise ValueError("Cannot read a native file safely: " + name) from error


def _patch_room(elite, data):
    _exits(elite.room, data)
    if _name(data[2:82]) != elite.room_name:
        raise ValueError("Elite room name differs from its reviewed location")
    for slot in range(10):
        start = PERMANENT_OFFSET + slot * PERMANENT_BYTES
        if data[start:start + PERMANENT_BYTES] == bytes(PERMANENT_BYTES):
            result = bytearray(data)
            struct.pack_into("<iih", result, start, RESPAWN_SECONDS, 0, elite.template)
            return bytes(result)
    raise ValueError("Elite room has no completely empty permanent-monster slot")


def plan_world_update(world):
    """Return candidate bytes and before-hashes, without changing the world.

    An absent m08 has a None before-hash. Existing unrelated template records,
    room descriptions, exits, inventories and timers retain their exact bytes.
    The caller must repeat the whole plan under its native-world update lock.
    """
    world = Path(world)
    world_fd = rooms_fd = monsters_fd = None
    templates = None
    rooms = {}
    total = 0
    try:
        world_fd = _open_directory(world)
        rooms_fd = os.open("rooms", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                           dir_fd=world_fd)
        monsters_fd = os.open("objmon", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                              dir_fd=world_fd)
        for name in _inventory(monsters_fd, MAX_TEMPLATE_ENTRIES):
            if not re.fullmatch(r"m[0-9]{2}", name):
                continue
            data = _read(monsters_fd, name, TEMPLATE_FILE_BYTES)
            if len(data) % CREATURE_BYTES:
                raise ValueError("Native monster template file has a partial record")
            total += len(data)
            if total > MAX_AUDIT_BYTES:
                raise ValueError("Native collision audit exceeds its byte bound")
            for start in range(0, len(data), CREATURE_BYTES):
                creature_name = data[start:start + 80].split(b"\0", 1)[0].lower()
                if any(creature_name == elite.name.encode("ascii").lower() for elite in ELITES):
                    raise ValueError("A named elite already exists in a monster template")
            if name == "m08":
                templates = data
        candidates = bytearray(templates or b"")
        candidates.extend(bytes(TEMPLATE_FILE_BYTES - len(candidates)))
        for elite in ELITES:
            start = (elite.template % TEMPLATES_PER_FILE) * CREATURE_BYTES
            if any(candidates[start:start + CREATURE_BYTES]):
                raise ValueError("Reserved elite template ID is already allocated")
            candidates[start:start + CREATURE_BYTES] = native_template(elite)
        for name in _inventory(rooms_fd, MAX_DIRECTORY_ENTRIES):
            if not re.fullmatch(r"r[0-9]{5}", name):
                continue
            data = _read(rooms_fd, name, MAX_ROOM_BYTES)
            total += len(data)
            if total > MAX_AUDIT_BYTES:
                raise ValueError("Native collision audit exceeds its byte bound")
            if name in UNLOADABLE_LEGACY:
                size, expected = UNLOADABLE_LEGACY[name]
                if len(data) != size or digest(data) != expected:
                    raise ValueError("An audited unloadable legacy room changed")
                continue
            _exits(None, data)
            number = int(name[1:])
            embedded = struct.unpack_from("<h", data)[0]
            if embedded in ROOM_IDS and embedded != number:
                raise ValueError("An existing room header aliases an elite location")
            references = struct.unpack_from("<10h", data, 192)
            references += tuple(struct.unpack_from("<h", data, 224 + 12 * slot)[0]
                                for slot in range(10))
            if TEMPLATE_IDS.intersection(references):
                raise ValueError("A room already references a reserved elite template ID")
            if number in ROOM_IDS:
                rooms[number] = data
        if rooms.keys() != ROOM_IDS:
            raise ValueError("One or more reviewed elite rooms are absent")
        # This release changes existing public rooms and must not overwrite an
        # assigned builder's region. Reuse the established registry validator.
        check_builder_ranges(world, ROOM_IDS)
        updates = {TEMPLATE_PATH: bytes(candidates)}
        baselines = {TEMPLATE_PATH: digest(templates) if templates is not None else None}
        for elite in ELITES:
            path = f"rooms/r{elite.room:05d}"
            updates[path] = _patch_room(elite, rooms[elite.room])
            baselines[path] = digest(rooms[elite.room])
        return updates, baselines
    except OSError as error:
        raise ValueError("Native world directories could not be inspected safely") from error
    finally:
        for fd in (monsters_fd, rooms_fd, world_fd):
            if fd is not None:
                os.close(fd)


def stage_world_update(world, destination):
    """Write a fresh review directory outside the world; never install it."""
    world = Path(os.path.abspath(world))
    destination = Path(os.path.abspath(destination))
    if destination == world or world in destination.parents:
        raise ValueError("Staged output must be outside the native world")
    if destination.exists() or destination.is_symlink():
        raise ValueError("Staged output must be a fresh directory")
    updates, baselines = plan_world_update(world)
    parent_fd = stage_fd = None
    try:
        parent_fd = _open_directory(destination.parent)
        os.mkdir(destination.name, mode=0o700, dir_fd=parent_fd)
        stage_fd = os.open(destination.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                           dir_fd=parent_fd)
        for name in ("objmon", "rooms"):
            os.mkdir(name, mode=0o700, dir_fd=stage_fd)
        for relative, data in updates.items():
            fd = os.open(relative, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=stage_fd)
            with os.fdopen(fd, "wb") as target:
                target.write(data)
                target.flush()
                os.fsync(target.fileno())
        manifest = {
            "format": "HOLLOWDEEP_ELITES", "version": 1,
            "stage_only": True, "requires_locked_revalidation": True,
            "native_creature_bytes": CREATURE_BYTES,
            "respawn_seconds": RESPAWN_SECONDS,
            "elites": [asdict(elite) for elite in ELITES],
            "files": {path: {"before_sha256": baselines[path],
                              "after_sha256": digest(data), "bytes": len(data)}
                      for path, data in sorted(updates.items())},
        }
        fd = os.open("manifest.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=stage_fd)
        with os.fdopen(fd, "w", encoding="ascii") as target:
            json.dump(manifest, target, indent=2, sort_keys=True)
            target.write("\n")
            target.flush()
            os.fsync(target.fileno())
        os.fsync(stage_fd)
        os.fsync(parent_fd)
        return manifest
    except OSError as error:
        # Never remove an unreviewed path while handling an error. A partial
        # output lacks a complete manifest and cannot be treated as a release.
        raise ValueError("Could not finish the fresh staging directory") from error
    finally:
        for fd in (stage_fd, parent_fd):
            if fd is not None:
                os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--world", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        manifest = stage_world_update(args.world, args.output)
    except ValueError as error:
        parser.error(str(error))
    print(f"Staged {len(manifest['elites'])} regional elites in {len(manifest['files'])} files.")
    print("No live files changed. Repeat all collision checks under the native update lock.")


if __name__ == "__main__":
    main()
