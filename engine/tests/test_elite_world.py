#!/usr/bin/env python3
"""Collision, byte-preservation and staging checks for regional elite data."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import elite_world as world

ARCHIVE = None
ARCHIVE_SHA256 = "05fa24e9d475636bb77020e00a3c2b77a21516af63eef7baf6779ffc1f75e0c0"


def room_bytes(number, title):
    header = bytearray(480)
    struct.pack_into("<h", header, 0, number)
    header[2:2 + len(title)] = title.encode("ascii")
    struct.pack_into("<10h", header, 192, 17, 40, 39, 0, 0, 0, 0, 0, 0, 0)
    header[212] = 4
    header[184] = 2
    edge = bytearray(44)
    edge[:5] = b"south"
    struct.pack_into("<h", edge, 20, 2)
    descriptions = (title.encode("ascii") + b"\0", b"Existing regional description.\n\0", b"")
    return bytes(header) + struct.pack("<i", 1) + edge + struct.pack("<ii", 0, 0) + b"".join(
        struct.pack("<i", len(text)) + text for text in descriptions)


class WorldTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="hollowdeep-elite-world-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.native = self.root / "native"
        (self.native / "rooms").mkdir(parents=True)
        (self.native / "objmon").mkdir()
        for elite in world.ELITES:
            self.file(f"rooms/r{elite.room:05d}", room_bytes(elite.room, elite.room_name))

    def file(self, relative, data):
        path = self.native / relative
        path.write_bytes(data)
        return path

    def snapshot(self):
        return {path.relative_to(self.native).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in self.native.rglob("*") if path.is_file()}

    def refused(self, pattern=None):
        context = self.assertRaisesRegex(ValueError, pattern) if pattern else self.assertRaises(ValueError)
        with context:
            world.plan_world_update(self.native)

    def test_plan_is_deterministic_and_read_only(self):
        before = self.snapshot()
        updates, baselines = world.plan_world_update(self.native)
        self.assertEqual(world.plan_world_update(self.native), (updates, baselines))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(set(updates), {"objmon/m08", "rooms/r00256", "rooms/r03042", "rooms/r02058"})
        self.assertIsNone(baselines["objmon/m08"])
        for path in before:
            self.assertEqual(baselines[path], before[path])

    def test_only_selected_permanent_slot_changes(self):
        updates, _ = world.plan_world_update(self.native)
        for elite in world.ELITES:
            path = f"rooms/r{elite.room:05d}"
            before = (self.native / path).read_bytes()
            after = updates[path]
            self.assertEqual(len(before), len(after))
            self.assertEqual(before[:216], after[:216])
            self.assertEqual(before[228:], after[228:])
            self.assertEqual(struct.unpack_from("<iih", after, 216), (3600, 0, elite.template))
            self.assertEqual(after[226:228], bytes(2))

    def test_templates_follow_actual_native_abi(self):
        updates, _ = world.plan_world_update(self.native)
        bundle = updates["objmon/m08"]
        self.assertEqual(len(bundle), 118400)
        self.assertEqual(bundle[3 * 1184:], bytes(97 * 1184))
        expected = (
            ("Guttermaw Broodmother", "guttermaw", "broodmother", 5, 90, 110, 25, 60, 15, (2, 4, 1), False),
            ("Ironbanner Captain", "ironbanner", "captain", 8, 160, 250, 50, 40, 12, (3, 3, 1), True),
            ("Old Moatback", "moatback", "crocodile", 10, 210, 400, 0, 20, 10, (3, 4, 2), True),
        )
        for index, fields in enumerate(expected):
            name, key, second, level, hp, xp, gold, armor, thaco, dice, male = fields
            record = bundle[index * 1184:(index + 1) * 1184]
            self.assertEqual(record[:80].split(b"\0", 1)[0].decode(), name)
            self.assertEqual(record[255:275].split(b"\0", 1)[0].decode(), key)
            self.assertEqual(record[275:295].split(b"\0", 1)[0].decode(), second)
            self.assertEqual(record[295:315], b"elite" + bytes(15))
            self.assertEqual(struct.unpack_from("<h", record, 316)[0], -1)
            self.assertEqual(record[318:324], bytes((level, 1, 0, 0, 0, 0)))
            self.assertEqual(struct.unpack_from("<h", record, 324)[0], -200)
            self.assertEqual(struct.unpack_from("<4h", record, 332), (hp, hp, 0, 0))
            self.assertEqual(record[340:342], bytes((armor, thaco)))
            self.assertEqual(struct.unpack_from("<ii", record, 344), (xp, gold))
            self.assertEqual(struct.unpack_from("<3h", record, 352), dice)
            expected_flags = (1 << 5) | (1 << 15) | (1 << 25) | ((1 << 12) if male else 0)
            self.assertEqual(int.from_bytes(record[412:420], "little"), expected_flags)
            self.assertEqual(record[160:255], bytes(95))
            self.assertEqual(record[358:412], bytes(54))
            self.assertEqual(record[420:], bytes(764))

    def test_unrelated_m08_records_are_preserved(self):
        for size in (10 * 1184, 100 * 1184):
            with self.subTest(size=size):
                baseline = bytes(3 * 1184) + b"z" * (size - 3 * 1184)
                self.file("objmon/m08", baseline)
                updates, baselines = world.plan_world_update(self.native)
                self.assertEqual(updates["objmon/m08"][3 * 1184:size], baseline[3 * 1184:])
                self.assertEqual(updates["objmon/m08"][size:], bytes(118400 - size))
                self.assertEqual(baselines["objmon/m08"], hashlib.sha256(baseline).hexdigest())
                self.assertEqual((self.native / "objmon/m08").read_bytes(), baseline)

    def test_empty_existing_template_file_has_a_baseline(self):
        self.file("objmon/m08", b"")
        updates, baselines = world.plan_world_update(self.native)
        self.assertEqual(len(updates["objmon/m08"]), 118400)
        self.assertEqual(baselines["objmon/m08"], hashlib.sha256(b"").hexdigest())

    def test_allocated_ids_refused_even_without_a_name(self):
        for index in range(3):
            with self.subTest(index=index):
                data = bytearray(118400)
                data[index * 1184 + 1183] = 1
                self.file("objmon/m08", data)
                self.refused("already allocated")

    def test_duplicate_names_refused_in_any_template_file(self):
        for elite in world.ELITES:
            for name in (elite.name, elite.name.lower()):
                with self.subTest(name=name):
                    data = bytearray(1184)
                    data[:len(name)] = name.encode()
                    self.file("objmon/m03", data)
                    self.refused("already exists")

    def test_malformed_and_oversized_templates_refused(self):
        self.file("objmon/m02", bytes(1185))
        self.refused("partial record")
        self.file("objmon/m02", bytes(118401))
        self.refused("bounded")

    def test_room_reference_collisions_refused(self):
        for template in (800, 801, 802):
            for offset in (192, 224):
                with self.subTest(template=template, offset=offset):
                    data = bytearray(room_bytes(444, "Another Room"))
                    struct.pack_into("<h", data, offset, template)
                    self.file("rooms/r00444", data)
                    self.refused("already references")

    def test_existing_same_release_refused(self):
        updates, _ = world.plan_world_update(self.native)
        for path, data in updates.items():
            self.file(path, data)
        self.refused("already exists")

    def test_room_reference_without_template_also_refused(self):
        data = bytearray((self.native / "rooms/r00256").read_bytes())
        struct.pack_into("<h", data, 224, 800)
        self.file("rooms/r00256", data)
        self.refused("already references")

    def test_reviewed_room_names_ids_and_presence_required(self):
        path = self.native / "rooms/r00256"
        original = path.read_bytes()
        path.unlink()
        self.refused("absent")
        self.file("rooms/r00256", room_bytes(255, "Cramped Sewer Alcove"))
        self.refused("identity")
        self.file("rooms/r00256", room_bytes(256, "Renamed Room"))
        self.refused("name differs")
        unterminated = bytearray(original)
        unterminated[2:82] = b"x" * 80
        self.file("rooms/r00256", unterminated)
        self.refused("not terminated")

    def test_aliasing_room_header_refused(self):
        self.file("rooms/r00444", room_bytes(256, "Cramped Sewer Alcove"))
        self.refused("aliases")

    def test_malformed_room_sizes_exit_lists_and_legacy_exceptions(self):
        for data in (bytes(479), bytes(483), bytes(480) + struct.pack("<i", -1),
                     bytes(480) + struct.pack("<i", 257), bytes(480) + struct.pack("<i", 2)):
            with self.subTest(size=len(data), tail=data[-4:]):
                self.file("rooms/r00444", data)
                self.refused()
        (self.native / "rooms/r00444").unlink()
        self.file("rooms/r02323", bytes(388))
        self.refused("unloadable legacy room changed")

    def test_first_completely_empty_slot_selected(self):
        data = bytearray((self.native / "rooms/r00256").read_bytes())
        for slot in range(4):
            struct.pack_into("<i", data, 216 + slot * 12 + 4, 100 + slot)
        self.file("rooms/r00256", data)
        updates, _ = world.plan_world_update(self.native)
        after = updates["rooms/r00256"]
        self.assertEqual(data[:264], after[:264])
        self.assertEqual(data[276:], after[276:])
        self.assertEqual(struct.unpack_from("<iih", after, 264), (3600, 0, 800))

    def test_full_permanent_slots_refused(self):
        data = bytearray((self.native / "rooms/r00256").read_bytes())
        for slot in range(10):
            struct.pack_into("<h", data, 224 + slot * 12, 17)
        self.file("rooms/r00256", data)
        self.refused("no completely empty")

    def test_symbolic_hard_links_and_fifos_refused(self):
        outside = self.root / "outside"
        outside.write_bytes(bytes(1184))
        path = self.native / "objmon/m08"
        path.symlink_to(outside)
        self.refused("safely")
        path.unlink()
        os.link(outside, path)
        self.refused("regular")
        path.unlink()
        os.mkfifo(path)
        self.refused("regular")
        path.unlink()
        room_path = self.native / "rooms/r00256"
        baseline = room_path.read_bytes()
        outside.write_bytes(baseline)
        room_path.unlink()
        room_path.symlink_to(outside)
        self.refused("safely")

    def test_directory_symlinks_refused_in_all_components(self):
        linked = self.root / "linked"
        linked.symlink_to(self.native, target_is_directory=True)
        with self.assertRaises(ValueError):
            world.plan_world_update(linked)
        with self.assertRaises(ValueError):
            world.plan_world_update(linked / ".")
        moved = self.root / "moved-rooms"
        (self.native / "rooms").rename(moved)
        (self.native / "rooms").symlink_to(moved, target_is_directory=True)
        self.refused("safely")

    def test_builder_ranges_and_registry_checked(self):
        (self.native / "hollowdeep-data").mkdir()
        self.file("hollowdeep-data/builders.db", b"HOLLOWDEEP_BUILDERS 1 1 Builder 2000 2100\n")
        self.refused("builder assignment overlaps")
        self.file("hollowdeep-data/builders.db", b"HOLLOWDEEP_BUILDERS 1 1 Builder 5000 5100\n")
        self.assertEqual(len(world.plan_world_update(self.native)[0]), 4)
        self.file("hollowdeep-data/builders.db", b"bad registry\n")
        self.refused("registry")

    def test_audit_has_directory_and_byte_bounds(self):
        with patch.object(world, "MAX_DIRECTORY_ENTRIES", 2):
            self.refused("bounded inventory")
        with patch.object(world, "MAX_AUDIT_BYTES", 1):
            self.refused("byte bound")

    def test_staging_emits_reviewable_hash_manifest_without_world_changes(self):
        before = self.snapshot()
        destination = self.root / "stage"
        manifest = world.stage_world_update(self.native, destination)
        self.assertEqual(before, self.snapshot())
        self.assertEqual(manifest, json.loads((destination / "manifest.json").read_text()))
        self.assertTrue(manifest["stage_only"])
        self.assertTrue(manifest["requires_locked_revalidation"])
        self.assertEqual(manifest["format"], "HOLLOWDEEP_ELITES")
        self.assertEqual(manifest["version"], 1)
        self.assertEqual(manifest["native_creature_bytes"], 1184)
        for path, entry in manifest["files"].items():
            data = (destination / path).read_bytes()
            self.assertEqual(entry["after_sha256"], hashlib.sha256(data).hexdigest())
            self.assertEqual(entry["bytes"], len(data))
            self.assertEqual(entry["before_sha256"], before.get(path))
        with self.assertRaisesRegex(ValueError, "fresh"):
            world.stage_world_update(self.native, destination)

    def test_staging_inside_world_and_symlink_destination_refused(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            world.stage_world_update(self.native, self.native / "stage")
        with self.assertRaisesRegex(ValueError, "outside"):
            world.stage_world_update(self.native, self.native)
        linked = self.root / "linked"
        linked.symlink_to(self.native, target_is_directory=True)
        with self.assertRaises(ValueError):
            world.stage_world_update(self.native, linked / "stage")
        self.assertFalse((self.native / "stage").exists())

    def test_collision_prevents_any_staging_output(self):
        self.file("objmon/m08", b"x" * 1184)
        destination = self.root / "stage"
        with self.assertRaises(ValueError):
            world.stage_world_update(self.native, destination)
        self.assertFalse(destination.exists())


class OriginalArchiveTests(unittest.TestCase):
    def test_plan_against_pinned_original_archive(self):
        if ARCHIVE is None:
            self.skipTest("pass --archive to verify the pinned original world")
        self.assertEqual(hashlib.sha256(ARCHIVE.read_bytes()).hexdigest(), ARCHIVE_SHA256)
        with tempfile.TemporaryDirectory(prefix="hollowdeep-elite-original-") as temporary:
            native = Path(temporary)
            (native / "rooms").mkdir()
            (native / "objmon").mkdir()
            with tarfile.open(ARCHIVE, "r:gz") as bundle:
                for member in bundle.getmembers():
                    parts = Path(member.name).parts
                    if len(parts) != 2 or parts[0] not in ("rooms", "objmon"):
                        continue
                    if not member.isfile():
                        continue
                    if parts[0] == "objmon" and not (len(parts[1]) == 3 and parts[1][0] == "m" and parts[1][1:].isdigit()):
                        continue
                    if parts[0] == "rooms" and not (len(parts[1]) == 6 and parts[1][0] == "r" and parts[1][1:].isdigit()):
                        continue
                    self.assertLessEqual(member.size, world.MAX_ROOM_BYTES)
                    (native / member.name).write_bytes(bundle.extractfile(member).read())
            updates, baselines = world.plan_world_update(native)
            self.assertEqual(set(updates), {"objmon/m08", "rooms/r00256", "rooms/r03042", "rooms/r02058"})
            self.assertEqual(baselines, {
                "objmon/m08": None,
                "rooms/r00256": "359060bc4426b52637e9e7a3259ddb49cbad7a64dcb2c8d6ef35a48cde8e4a29",
                "rooms/r03042": "90ae63d1ec9158ccfeb3ea00a5e12bb09af19cf8a502838475af7ad1eb6fe583",
                "rooms/r02058": "fb8793a25da32902d55f671a3c8ee15416d895da4162e7aec5d0cc289278f1e8",
            })
            for path, after in updates.items():
                if path.startswith("rooms/"):
                    before = (native / path).read_bytes()
                    self.assertEqual(before[:216] + before[228:], after[:216] + after[228:])
            self.assertFalse((native / "objmon/m08").exists())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--archive", type=Path)
    arguments, remaining = parser.parse_known_args()
    ARCHIVE = arguments.archive
    unittest.main(argv=[sys.argv[0], *remaining])
