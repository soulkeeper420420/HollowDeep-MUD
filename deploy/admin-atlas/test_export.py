import json
from pathlib import Path
from struct import pack, pack_into
import subprocess
import sys
import tempfile
import unittest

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
