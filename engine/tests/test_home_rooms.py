#!/usr/bin/env python3
"""Check native housing geometry and fail-closed planning against the original world."""
import argparse
import hashlib
import importlib.util
import os
from pathlib import Path
import re
import signal
import struct
import sys
import tarfile
import tempfile
import unittest

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--archive", type=Path, required=True)
args, remaining = parser.parse_known_args()
if hashlib.sha256(args.archive.read_bytes()).hexdigest() != "05fa24e9d475636bb77020e00a3c2b77a21516af63eef7baf6779ffc1f75e0c0":
    parser.error("Supply the verified original Mordor distribution archive")
root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("tested_home_rooms", root / "home_rooms.py")
rooms = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rooms)
sys.path.insert(0, str(root))
import clan_hall_rooms


def record(number=2000, *, trap=0, targets=()):
    data = bytearray(480)
    struct.pack_into("<h", data, 0, number)
    data[2:14] = b"Scan fixture"
    struct.pack_into("<h", data, 102, trap)
    exits = [b"passage" + bytes(13) + struct.pack("<h", target) + bytes(22)
             for target in targets]
    return bytes(data) + struct.pack("<i", len(exits)) + b"".join(exits) + bytes(20)


def descriptions(data):
    count = struct.unpack_from("<i", data, 480)[0]
    offset = 484 + count * 44
    if struct.unpack_from("<ii", data, offset) != (0, 0):
        raise AssertionError("Synthetic room unexpectedly stores entities")
    offset += 8
    result = []
    for _ in range(3):
        length = struct.unpack_from("<i", data, offset)[0]
        offset += 4
        result.append(data[offset:offset + length])
        offset += length
    if offset != len(data):
        raise AssertionError("Unexpected room trailer")
    return result


class HomeRoomsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tarfile.open(args.archive) as archive:
            cls.approach = archive.extractfile("rooms/r02034").read()
            cls.legacy = {name: archive.extractfile("rooms/" + name).read()
                          for name in ("r02323", "r03470")}

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="hollowdeep-home-rooms-")
        self.addCleanup(self.temporary.cleanup)
        self.world = Path(self.temporary.name) / "world"
        (self.world / "rooms").mkdir(parents=True)
        (self.world / "rooms/r02034").write_bytes(self.approach)

    def put(self, name, data):
        path = self.world / "rooms" / name
        path.write_bytes(data)
        return path

    def plan(self):
        return rooms.plan_world_update(self.world)

    def test_deterministic_scope_and_no_writes(self):
        before = (self.world / "rooms/r02034").read_bytes()
        updates, baseline = self.plan()
        self.assertEqual(set(updates), {"rooms/r02034", *(f"rooms/r{n:05d}" for n in range(8500, 8565))})
        self.assertEqual(set(updates), rooms.ROOM_PATHS)
        self.assertEqual(baseline, {"rooms/r02034": rooms.APPROACH_SHA256})
        self.assertEqual(rooms.APPROACH_SHA, rooms.APPROACH_SHA256)
        self.assertEqual(rooms.prepare(self.world), (updates, baseline))
        self.assertEqual(self.plan(), (updates, baseline))
        self.assertEqual((self.world / "rooms/r02034").read_bytes(), before)
        self.assertEqual({p.name for p in (self.world / "rooms").iterdir()}, {"r02034"})

    def test_approach_preserves_header_exits_and_other_descriptions(self):
        changed = rooms.patch_approach(self.approach)
        self.assertEqual(changed[:480], self.approach[:480])
        self.assertEqual(struct.unpack_from("<i", changed, 480)[0], 5)
        self.assertEqual(changed[484:660], self.approach[484:660])
        self.assertEqual(changed[660:704], b"residences" + bytes(10) + struct.pack("<h", 8500) + bytes(22))
        old, new = descriptions(self.approach), descriptions(changed)
        self.assertEqual(new[0], old[0])
        self.assertEqual(new[2], old[2])
        self.assertEqual(new[1], old[1][:-1] + b"\n\n" + rooms.GUIDANCE + b"\0")
        self.assertIn(b"go residences", new[1])
        with self.assertRaises(ValueError):
            rooms.patch_approach(changed)

    def test_every_new_room_has_only_safe_flags_and_one_public_exit(self):
        for number in range(8500, 8565):
            with self.subTest(number=number):
                data = rooms.fresh_room(number)
                self.assertEqual(struct.unpack_from("<h", data)[0], number)
                self.assertEqual(data[184:192], b"\0\x18\x02\x10\x08\0\0\0")
                header = bytearray(data[:480])
                header[:82] = bytes(82)
                header[184:192] = bytes(8)
                self.assertEqual(header, bytes(480))
                self.assertEqual(struct.unpack_from("<i", data, 480)[0], 1)
                expected = 2034 if number == 8500 else 8500
                self.assertEqual(data[484:528], b"out" + bytes(17) + struct.pack("<h", expected) + bytes(22))
                self.assertEqual(struct.unpack_from("<ii", data, 528), (0, 0))
                text = descriptions(data)
                self.assertTrue(text[0].endswith(b"\0") and text[1].endswith(b"\0"))
                self.assertEqual(text[2], b"")
                self.assertIn(b"hhome", text[1])
        for invalid in (0, 8499, 8565, 16000):
            with self.assertRaises(ValueError):
                rooms.fresh_room(invalid)

    def test_oceancrest_hall_planning_preserves_public_exits(self):
        with tarfile.open(args.archive) as archive:
            approach = archive.extractfile("rooms/r00757").read()
        self.put("r00757", approach)
        updates, baseline = clan_hall_rooms.plan_world_update(self.world)
        self.assertEqual(len(updates), 74)
        self.assertEqual(baseline, {"rooms/r00757": clan_hall_rooms.APPROACH_SHA})
        self.assertEqual((self.world / "rooms/r00757").read_bytes(), approach)
        old, _ = rooms._exits(757, approach)
        new, _ = rooms._exits(757, updates["rooms/r00757"])
        self.assertEqual(new[:-1], old)
        self.assertEqual(new[-1], rooms._exit("guildhall", 8600))
        for number in range(8600, 8673):
            data = updates[f"rooms/r{number:05d}"]
            self.assertEqual(rooms._exits(number, data)[0],
                             [rooms._exit("out", 757 if number == 8600 else 8600)])
        self.put("r01999", record(1999, targets=(8602,)))
        with self.assertRaises(ValueError):
            clan_hall_rooms.plan_world_update(self.world)

    def test_approach_drift_rejects(self):
        path = self.world / "rooms/r02034"
        for changed in (self.approach + b"\0", self.approach[:-1], bytes(len(self.approach))):
            with self.subTest(size=len(changed)):
                path.write_bytes(changed)
                with self.assertRaises(ValueError):
                    self.plan()
        path.write_bytes(self.approach)

    def test_reserved_filename_rejects_before_parsing(self):
        for name in ("r08500", "r08501", "r08564"):
            with self.subTest(name=name):
                path = self.put(name, b"")
                with self.assertRaisesRegex(ValueError, "reserved"):
                    self.plan()
                path.unlink()
        path = self.world / "rooms/r08500"
        path.symlink_to("missing")
        with self.assertRaisesRegex(ValueError, "reserved"):
            self.plan()

    def test_unrelated_header_mismatch_is_allowed(self):
        self.put("r02000", record(3000, targets=(1, 2503)))
        self.assertEqual(len(self.plan()[0]), 66)

    def test_embedded_reserved_id_rejects_with_unrelated_filename(self):
        for number in (8500, 8501, 8564):
            self.put("r02000", record(number))
            with self.subTest(number=number), self.assertRaisesRegex(ValueError, "header aliases"):
                self.plan()

    def test_incoming_exit_and_trap_reject_even_with_mismatched_header(self):
        for number in (8500, 8501, 8564):
            for kind, data in (("exit", record(3000, targets=(number,))),
                               ("trap", record(3000, trap=number))):
                self.put("r02000", data)
                with self.subTest(number=number, kind=kind), self.assertRaisesRegex(ValueError, "targets"):
                    self.plan()

    def test_exact_audited_short_files_are_allowed(self):
        for name, data in self.legacy.items():
            self.assertEqual((len(data), hashlib.sha256(data).hexdigest()), rooms.UNLOADABLE_LEGACY[name])
            self.assertLess(len(data), 480)
            self.put(name, data)
        self.assertEqual(len(self.plan()[0]), 66)

    def test_audited_short_files_cannot_change_or_be_renamed(self):
        for name, data in self.legacy.items():
            path = self.world / "rooms" / name
            for changed in (data + b"\0", data[:-1], bytes([data[0] ^ 1]) + data[1:], record(2000)):
                with self.subTest(name=name, size=len(changed)):
                    path.write_bytes(changed)
                    with self.assertRaisesRegex(ValueError, "audited"):
                        self.plan()
            path.unlink()
            copied = self.put("r02000", data)
            with self.assertRaises(ValueError):
                self.plan()
            copied.unlink()

    def test_unknown_short_and_invalid_exit_prefix_reject(self):
        for data in (b"", bytes(19), bytes(388), bytes(480), bytes(483),
                     record()[:480] + struct.pack("<i", -1),
                     record()[:480] + struct.pack("<i", 257) + bytes(257 * 44),
                     record()[:480] + struct.pack("<i", 1) + bytes(43)):
            self.put("r02000", data)
            with self.subTest(size=len(data)), self.assertRaises(ValueError):
                self.plan()
        self.put("r02000", record(targets=(1,) * 256))
        self.assertEqual(len(self.plan()[0]), 66)

    def test_room_size_boundary(self):
        path = self.put("r02000", record())
        with path.open("r+b") as output:
            output.truncate(2 * 1024 * 1024)
        self.assertEqual(len(self.plan()[0]), 66)
        with path.open("ab") as output:
            output.write(b"\0")
        with self.assertRaises(ValueError):
            self.plan()

    def test_symlinks_hardlinks_and_fifo_reject_without_blocking(self):
        path = self.world / "rooms/r02000"
        path.symlink_to("r02034")
        with self.assertRaises(ValueError):
            self.plan()
        path.unlink()
        os.link(self.world / "rooms/r02034", path)
        with self.assertRaises(ValueError):
            self.plan()
        path.unlink()
        os.mkfifo(path)
        signal.alarm(3)
        try:
            with self.assertRaises(ValueError):
                self.plan()
        finally:
            signal.alarm(0)

    def test_linked_world_and_room_directory_reject(self):
        alias = self.world.parent / "alias"
        alias.symlink_to(self.world, target_is_directory=True)
        with self.assertRaises(ValueError):
            rooms.prepare(alias)
        (self.world / "rooms").rename(self.world / "actual")
        (self.world / "rooms").symlink_to("actual", target_is_directory=True)
        with self.assertRaises(ValueError):
            self.plan()

    def test_directory_entry_budget(self):
        directory = self.world / "rooms"
        for number in range(16255):
            (directory / f".unused-{number}").touch()
        self.assertEqual(len(self.plan()[0]), 66)
        (directory / ".excess").touch()
        with self.assertRaisesRegex(ValueError, "bounded inventory"):
            self.plan()

    def test_builder_ranges_accept_nonoverlap_and_reject_each_edited_boundary(self):
        directory = self.world / "hollowdeep-data"
        directory.mkdir()
        registry = directory / "builders.db"
        for text in ("HOLLOWDEEP_BUILDERS 1 0\n",
                     "HOLLOWDEEP_BUILDERS 1 2\nAster 2 2033\nBeryl 8565 9000\n"):
            registry.write_text(text)
            self.assertEqual(len(self.plan()[0]), 66)
        for first, last in ((2034, 2034), (8400, 8500), (8501, 8501), (8564, 9000), (2, 15999)):
            registry.write_text(f"HOLLOWDEEP_BUILDERS 1 1\nAster {first} {last}\n")
            with self.subTest(first=first, last=last), self.assertRaisesRegex(ValueError, "overlaps"):
                self.plan()

    def test_malformed_or_linked_builder_registry_rejects(self):
        directory = self.world / "hollowdeep-data"
        directory.mkdir()
        registry = directory / "builders.db"
        for data in (b"", b"OTHER 1 0", b"HOLLOWDEEP_BUILDERS 1 -1",
                     b"HOLLOWDEEP_BUILDERS 1 129", b"HOLLOWDEEP_BUILDERS 1 1",
                     b"HOLLOWDEEP_BUILDERS 1 0 extra", b"HOLLOWDEEP_BUILDERS 1 1 Aster 1 2",
                     b"HOLLOWDEEP_BUILDERS 1 1 Aster 3 2", b"\xff"):
            registry.write_bytes(data)
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.plan()
        registry.unlink()
        target = self.world / "builder-copy"
        target.write_text("HOLLOWDEEP_BUILDERS 1 0\n")
        registry.symlink_to(target)
        with self.assertRaises(ValueError):
            self.plan()
        registry.unlink()
        os.link(target, registry)
        with self.assertRaises(ValueError):
            self.plan()

    def test_full_original_world_scans_with_audited_legacy_irregularities(self):
        mismatch = []
        count = 0
        with tarfile.open(args.archive) as archive:
            for member in archive.getmembers():
                if not re.fullmatch(r"rooms/r[0-9]{5}", member.name):
                    continue
                self.assertTrue(member.isfile())
                data = archive.extractfile(member).read()
                self.put(Path(member.name).name, data)
                count += 1
                if len(data) >= 480 and struct.unpack_from("<h", data)[0] != int(member.name[-5:]):
                    mismatch.append(member.name)
        self.assertGreater(count, 1000)
        self.assertEqual(len(mismatch), 8)
        updates, baseline = self.plan()
        self.assertEqual(len(updates), 66)
        self.assertEqual(baseline, {"rooms/r02034": rooms.APPROACH_SHA256})
        self.assertEqual(len(list((self.world / "rooms").iterdir())), count)


if __name__ == "__main__":
    unittest.main(argv=["test_home_rooms.py", *remaining])
