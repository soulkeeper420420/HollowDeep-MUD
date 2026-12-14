import json
from datetime import datetime, timezone
from pathlib import Path
from struct import pack, pack_into
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from export import collect

HERE = Path(__file__).resolve().parent


def write_room(path, name, exits, description=b""):
    binary = bytearray(484 + 44 * len(exits))
    binary[2:2 + len(name)] = name
    pack_into("<i", binary, 480, len(exits))
    for i, (label, destination, flags) in enumerate(exits):
        offset = 484 + 44 * i
        binary[offset:offset + len(label)] = label
        pack_into("<hI", binary, offset + 20, destination, flags)
    if description:
        long_text = description + b"\0"
        # One creature carrying a container with another object and one loose item.
        binary.extend(pack("<i", 1) + bytes(1184) + pack("<i", 1))
        binary.extend(bytes(352) + pack("<i", 1) + bytes(352) + pack("<i", 0))
        binary.extend(pack("<i", 1) + bytes(352) + pack("<i", 0))
        binary.extend(pack("<ii", 0, len(long_text)) + long_text)
    path.write_bytes(binary)


class AtlasExportTest(unittest.TestCase):
    def test_reads_rooms_and_exits_without_reading_unrelated_files(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch)
            write_room(path / "r02002", b"Kista Stables", [(b"down", 8940, 12), (b"secret", 6900, 1)], b"A fenced yard.\nHorses graze nearby.")
            write_room(path / "r08940", b"Trailhead", [(b"up", 2002, 0)])
            write_room(path / "r06900", b"Staff Caf\xe9", [])
            (path / "r03470").write_bytes(b"truncated")
            (path / "r02200").symlink_to(path / "r02002")
            (path / "players").write_text("ignored")
            result = collect(path, {"20": ["Kista", 20, 40, 2001]})
            self.assertEqual([row[0] for row in result["rooms"]], [2002, 6900, 8940])
            self.assertEqual(result["rooms"][0][2], [["down", 8940, 0], ["secret", 6900, 1]])
            self.assertEqual(result["rooms"][0][3], "A fenced yard.\nHorses graze nearby.")
            self.assertEqual(result["rooms"][1][1], "Staff Café")
            self.assertEqual(result["links"], [[20, 89, 2]])
            self.assertEqual(result["groups"][0], [20, "Kista", 20, 40, 1, 2002])
            self.assertEqual(result["skipped"], 1)

    @patch('export.datetime')
    def test_oceancrest_uses_membership_routes_and_exports_only_the_clan_tag(self, clock):
        clock.now.return_value = datetime(2026, 12, 13, 0, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch)
            rooms, data = path / "rooms", path / "hollowdeep-data"
            rooms.mkdir()
            data.mkdir()
            write_room(rooms / "r00800", b"Nearby room", [])
            write_room(rooms / "r08600", b"Oceancrest Guild Registry", [])
            for room_id, wing in ((8601, "Entry"), (8602, "Commons"), (8603, "Meeting Room")):
                write_room(rooms / f"r{room_id:05d}", f"Oceancrest Guild Hall 01 - {wing}".encode(), [])
            ledger = data / "clans.db"
            ledger.write_text("HOLLOWDEEP_CLANS 3 202701 20833 1 1 0 0\n"
                              "beacon Privateleader - 0 0 1 536563726574\n0 Privateleader\n")
            layout = {"86": ["Oceancrest Guild District", 10, 10, 8600]}
            snapshot = collect(rooms, layout)
            registry, entry = snapshot["rooms"][1:3]
            self.assertEqual(registry[2], [["hclan hall enter", 8601, 1 << 30]])
            self.assertIn(["hclan hall meeting", 8603, 1 << 30], entry[2])
            self.assertIn("Assigned clan: beacon", entry[3])
            self.assertNotIn("Privateleader", json.dumps(snapshot))
            self.assertNotIn("536563726574", json.dumps(snapshot))
            ledger.write_text(ledger.read_text().replace("CLANS 3", "CLANS 4")
                              + "2977 0 1 125 1\nPrivateleader 125 125 1800000000\n-\n")
            self.assertEqual(collect(rooms, layout), snapshot)
            ledger.write_text(ledger.read_text().replace("CLANS 4", "CLANS 5")
                              .replace("2977 0 1 125 1", "2977 0 8 125 1 3")
                              .replace("125 1800000000", "125 1800000000 0"))
            self.assertEqual(collect(rooms, layout), snapshot)
            ledger.write_text(ledger.read_text().replace(" 1 5365", " 75 5365"))
            self.assertEqual(collect(rooms, layout)["rooms"][1][2], [])

    def test_failed_refresh_keeps_last_successful_snapshot(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch)
            rooms = path / "rooms"
            rooms.mkdir()
            room = rooms / "r02002"
            write_room(room, b"Kista Stables", [])
            output = path / "atlas.json"
            command = [sys.executable, str(HERE / "export.py"), str(rooms), str(output)]
            subprocess.run(command, check=True, capture_output=True)
            self.assertEqual(output.stat().st_mode & 0o777, 0o640)
            original = output.read_text()
            self.assertEqual(json.loads(original)["rooms"][0][0], 2002)
            room.unlink()
            self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
            self.assertEqual(output.read_text(), original)


if __name__ == "__main__":
    unittest.main()
