#!/usr/bin/env python3
"""Check the narrow Bard room transformation against the pinned native world."""
import argparse
import hashlib
import importlib.util
import os
from pathlib import Path
import struct
import tarfile
import tempfile
import unittest

arguments = argparse.ArgumentParser(description=__doc__)
arguments.add_argument("--archive", type=Path, required=True)
args, remaining = arguments.parse_known_args()
spec = importlib.util.spec_from_file_location("bard_trainer", Path(__file__).resolve().parents[1] / "bard_trainer.py")
bard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bard)


class BardTrainerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        archive = args.archive.read_bytes()
        if hashlib.sha256(archive).hexdigest() != "05fa24e9d475636bb77020e00a3c2b77a21516af63eef7baf6779ffc1f75e0c0":
            raise ValueError("Tests require the pinned original Mordor distribution")
        with tarfile.open(args.archive) as bundle:
            cls.rooms = {number: bundle.extractfile(f"rooms/r{number:05d}").read()
                         for number in bard.ROUTE_IDS}
        cls.original = cls.rooms[bard.ROOM_ID]

    def changed(self, start, value, data=None):
        data = self.original if data is None else data
        return data[:start] + value + data[start + len(value):]

    def patch_reviewed(self, data):
        return bard.patch_room(data, expected_sha256=hashlib.sha256(data).hexdigest())

    def create_world(self, root):
        world = root / "world"
        (world / "rooms").mkdir(parents=True)
        for number, data in self.rooms.items():
            (world / "rooms" / f"r{number:05d}").write_bytes(data)
        return world

    def test_original_stage_pin_and_public_route(self):
        self.assertEqual(len(self.original), 870)
        self.assertEqual(hashlib.sha256(self.original).hexdigest(), bard.ORIGINAL_ROOM_SHA256)
        bard.validate_route(self.rooms)

    def test_only_training_flags_and_long_description_change(self):
        updated = bard.patch_room(self.original)
        # Independent fixed original offsets: header480, count4, exit44,
        # empty monster/object counts8, short-description length4/value53.
        long_begin, long_end = 593, 866
        length = struct.unpack_from("<i", updated, long_begin)[0]
        new_end = long_begin + 4 + length
        self.assertEqual(updated[:184], self.original[:184])
        self.assertEqual(updated[185:long_begin], self.original[185:long_begin])
        self.assertEqual(updated[new_end:], self.original[long_end:])
        self.assertEqual(updated[long_begin + 4:long_begin + 4 + 268],
                         self.original[long_begin + 4:long_end - 1])
        self.assertEqual(updated[184], 0x48)
        self.assertIn(bard.TRAINING_TEXT, updated[long_begin + 4:new_end])
        self.assertEqual(updated[new_end - 1], 0)

    def test_native_training_bits_match_only_bard(self):
        flags = bard.patch_room(self.original)[184]
        matching = [class_id for class_id in range(1, 11)
                    if all(bool(class_id & (1 << bit)) == bool(flags & (1 << (6-bit)))
                           for bit in range(4))]
        self.assertEqual(matching, [9])

    def test_unknown_baseline_and_invalid_pin_are_rejected(self):
        changed = self.changed(456, struct.pack("<i", 17))
        with self.assertRaisesRegex(ValueError, "SHA-256 baseline"):
            bard.patch_room(changed)
        for pin in (None, "", "a" * 63, "z" * 64, "A" * 64):
            with self.subTest(pin=pin), self.assertRaisesRegex(ValueError, "reviewed lowercase"):
                bard.patch_room(self.original, expected_sha256=pin)

    def test_explicit_reviewed_live_counter_is_preserved(self):
        changed = self.changed(456, struct.pack("<i", 17))
        self.assertEqual(self.patch_reviewed(changed)[456:460], struct.pack("<i", 17))

    def test_already_trained_room_and_other_class_are_rejected(self):
        for data in (bard.patch_room(self.original), self.changed(184, b"\x10")):
            with self.subTest(flags=data[184]), self.assertRaisesRegex(ValueError, "room flags changed"):
                self.patch_reviewed(data)

    def test_changed_identity_limits_special_and_trap_are_rejected(self):
        for start, value in ((0, struct.pack("<h", 2049)), (2, b"Different"),
                             (96, b"\x01"), (97, b"\x14"), (98, b"\x01"),
                             (100, b"\x01"), (185, b"\x01")):
            with self.subTest(offset=start), self.assertRaises(ValueError):
                self.patch_reviewed(self.changed(start, value))

    def test_stored_monsters_and_items_are_not_rebuilt_or_deleted(self):
        for start in (528, 532):
            for count in (-1, 1, 999999):
                with self.subTest(offset=start, count=count), self.assertRaisesRegex(ValueError, "stored monsters or objects"):
                    self.patch_reviewed(self.changed(start, struct.pack("<i", count)))

    def test_changed_exit_count_destination_or_restrictions_are_rejected(self):
        cases = [(480, struct.pack("<i", count)) for count in (-1, 0, 2, 2147483647)]
        cases += [(484, b"north"), (504, struct.pack("<h", 2034))]
        cases += [(506 + byte, bytes([1 << bit])) for byte in range(4) for bit in range(8)]
        for start, value in cases:
            with self.subTest(offset=start, value=value), self.assertRaises(ValueError):
                self.patch_reviewed(self.changed(start, value))

    def test_nonterminated_or_unsafe_names_are_rejected(self):
        for start, value in ((2, b"x" * 80), (2, b"\x1b"), (484, b"x" * 20), (484, b"\x00")):
            with self.subTest(offset=start), self.assertRaises(ValueError):
                self.patch_reviewed(self.changed(start, value))

    def test_description_lengths_and_terminators_are_checked(self):
        cases = [(593, struct.pack("<i", size)) for size in (-1, 0, 268, 270, 4097, 2147483647)]
        cases += [(865, b"x"), (600, b"\0"), (600, b"\x1b")]
        for start, value in cases:
            with self.subTest(offset=start, value=value), self.assertRaises(ValueError):
                self.patch_reviewed(self.changed(start, value))

    def test_truncation_and_unknown_trailing_data_are_rejected(self):
        for data in (self.original[:479], self.original[:483], self.original[:527],
                     self.original[:535], self.original[:539], self.original[:-1],
                     self.original + b"unexpected"):
            with self.subTest(length=len(data)), self.assertRaises(ValueError):
                self.patch_reviewed(data)

    def test_oversized_room_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "size"):
            self.patch_reviewed(self.original + bytes(bard.MAX_ROOM_BYTES))

    def test_public_route_requires_exact_set_and_metadata(self):
        for records in ({2048: self.original}, {**self.rooms, 2046: self.original}):
            with self.assertRaisesRegex(ValueError, "exactly the three"):
                bard.validate_route(records)
        for number, start, value in ((2034, 184, b"\x02"), (2047, 96, b"\x05"),
                                      (2034, 484 + 3 * 44 + 20, struct.pack("<h", 2046)),
                                      (2047, 484 + 2 * 44 + 22, b"\x04")):
            records = dict(self.rooms)
            records[number] = self.changed(start, value, records[number])
            with self.subTest(room=number, offset=start), self.assertRaises(ValueError):
                bard.validate_route(records)

    def test_plan_changes_only_stage_and_never_writes(self):
        with tempfile.TemporaryDirectory(prefix="hollowdeep-bard-test-") as directory:
            world = self.create_world(Path(directory))
            files = {path: path.read_bytes() for path in (world / "rooms").iterdir()}
            updates, baseline = bard.plan_world_update(world)
            self.assertEqual(set(updates), {"rooms/r02048"})
            self.assertEqual(updates["rooms/r02048"], bard.patch_room(self.original))
            self.assertEqual(baseline, {f"rooms/r{number:05d}": hashlib.sha256(data).hexdigest()
                                        for number, data in self.rooms.items()})
            self.assertEqual({path: path.read_bytes() for path in (world / "rooms").iterdir()}, files)

    def test_file_symlink_and_special_file_are_rejected(self):
        with tempfile.TemporaryDirectory(prefix="hollowdeep-bard-test-") as directory:
            root = Path(directory)
            world = self.create_world(root)
            path = world / "rooms/r02048"
            path.unlink()
            path.symlink_to(world / "rooms/r02047")
            with self.assertRaisesRegex(ValueError, "regular file"):
                bard.plan_world_update(world)
            path.unlink()
            os.mkfifo(path)
            with self.assertRaisesRegex(ValueError, "regular native room file"):
                bard.plan_world_update(world)

    def test_directory_symlinks_are_rejected(self):
        with tempfile.TemporaryDirectory(prefix="hollowdeep-bard-test-") as directory:
            root = Path(directory)
            world = self.create_world(root)
            linked = root / "linked"
            linked.symlink_to(world, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "symbolic link"):
                bard.plan_world_update(linked)
            (root / "other").mkdir()
            (root / "other/rooms").symlink_to(world / "rooms", target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "rooms directory"):
                bard.plan_world_update(root / "other")

    def test_planning_rejects_room_replaced_after_review(self):
        with tempfile.TemporaryDirectory(prefix="hollowdeep-bard-test-") as directory:
            world = self.create_world(Path(directory))
            path = world / "rooms/r02048"
            changed = self.changed(456, struct.pack("<i", 17))
            path.write_bytes(changed)
            with self.assertRaisesRegex(ValueError, "SHA-256 baseline"):
                bard.plan_world_update(world)
            self.assertEqual(path.read_bytes(), changed)


if __name__ == "__main__":
    unittest.main(argv=["test_bard_trainer.py", *remaining])
