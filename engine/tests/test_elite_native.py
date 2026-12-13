#!/usr/bin/env python3
"""Verify the elite hooks and world additions in a fresh portable preparation."""
import argparse
import hashlib
from pathlib import Path
import re
import sys
import tarfile
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import elite_native
import elite_world
import manage

ARCHIVE = None


class PortableEliteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if ARCHIVE is None:
            raise unittest.SkipTest("pass --archive for the checksum-pinned native source")
        if hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() != manage.ARCHIVE_SHA256:
            raise ValueError("Unexpected original Mordor archive checksum")
        cls.temporary = tempfile.TemporaryDirectory(prefix="hollowdeep-elite-portable-")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.destination = Path(cls.temporary.name) / "world"
        manage.prepare_archive(ARCHIVE, cls.destination, "Realmkeeper")
        cls.source = cls.destination / "src_3.00"

    def read(self, name):
        return (self.source / name).read_text(encoding="latin-1")

    def test_registered_built_and_help_installed(self):
        makefile, table = self.read("Makefile"), self.read("global.c")
        self.assertIn("hollowdeep_elite.o", makefile)
        self.assertIn("hollowdeep_elite.h", makefile)
        self.assertIn('#include "hollowdeep_elite.h"', table)
        self.assertEqual(table.count('{ "elites", 251, hd_elites }'), 1)
        self.assertEqual(table.count('{ "elite", 251, hd_elites }'), 1)
        self.assertEqual(len(re.findall(r',\s*251\s*,', table)), 2)
        self.assertEqual((self.destination / "help/help.251").read_bytes(),
                         (manage.ROOT / "extensions/help.251").read_bytes())
        self.assertEqual((self.source / "hollowdeep_elite.c").read_bytes(),
                         (manage.ROOT / "extensions/hollowdeep_elite.c").read_bytes())

    def test_all_lifetime_and_combat_hooks_occur_once(self):
        for name, calls in {
            "room.c": ("hd_elite_spawn(", "hd_elite_depart("),
            "files1.c": ("hd_elite_restore_room(", "hd_elite_forget("),
            "combat.c": ("hd_elite_before_attack(", "hd_elite_outgoing("),
            "command5.c": ("hd_elite_physical(",),
            "creature.c": ("hd_elite_drop_ready(", "hd_elite_drop(", "hd_elite_prepare_death("),
        }.items():
            with self.subTest(name=name):
                text = self.read(name)
                for call in calls:
                    self.assertEqual(text.count(call), 1)
                with self.assertRaisesRegex(ValueError, "already present"):
                    elite_native.patch_portable(name, text)

    def test_hook_order_preserves_native_damage_and_contribution(self):
        combat = self.read("combat.c")
        self.assertLess(combat.index("hd_elite_before_attack("), combat.index("crt_ptr->NUMHITS++"))
        self.assertIn("hd_elite_before_attack(crt_ptr, att_ptr, hd_elite_now)) return 0;", combat)
        self.assertLess(combat.index("hd_elite_outgoing("), combat.index("att_ptr->hpcur -= n;"))
        # The bonus is inside the ordinary mdice branch; breath/spell branches
        # remain earlier, without an elite outgoing call of their own.
        self.assertIn("n = mdice(crt_ptr);\n        n = hd_elite_outgoing(", combat)
        attack = self.read("command5.c")
        self.assertLess(attack.index("hd_elite_physical("), attack.index('"You hit for %d damage.'))
        self.assertLess(attack.index("hd_elite_physical("), attack.index("m = MIN(crt_ptr->hpcur, n);"))
        death = self.read("creature.c")
        self.assertLess(death.index("hd_elite_prepare_death(crt_ptr);"),
                        death.index("hd_party_begin(crt_ptr, &party);"))
        self.assertLess(death.index("ply_ptr->experience += expdiv;"), death.index("hd_elite_drop_ready("))
        self.assertIn("if (expdiv > 0)", death)
        self.assertLess(death.index("hd_elite_drop_ready("), death.index('"%s was carrying: "'))
        self.assertLess(death.index("hd_elite_drop_ready("), death.index("mrand(1, 100), &hd_elite_item)"))

    def test_fixed_world_data_matches_generator_and_preserves_original_rooms(self):
        with tarfile.open(ARCHIVE, "r:gz") as archive:
            for elite in elite_world.ELITES:
                name = f"rooms/r{elite.room:05d}"
                original = archive.extractfile(name).read()
                actual = (self.destination / name).read_bytes()
                self.assertEqual(actual, elite_world._patch_room(elite, original))
        templates = (self.destination / "objmon/m08").read_bytes()
        for index, elite in enumerate(elite_world.ELITES):
            self.assertEqual(templates[index * 1184:(index + 1) * 1184], elite_world.native_template(elite))

    def test_unknown_source_and_missing_anchors_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "No portable"):
            elite_native.patch_portable("other.c", "")
        with self.assertRaisesRegex(ValueError, "exactly one"):
            elite_native.patch_portable("room.c", '#include "mstruct.h"\n')
        with self.assertRaisesRegex(ValueError, "exactly one"):
            elite_native.replace_once("twice twice", "twice", "after", "fixture")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--archive", type=Path)
    arguments, remaining = parser.parse_known_args()
    ARCHIVE = arguments.archive
    unittest.main(argv=[sys.argv[0], *remaining])
