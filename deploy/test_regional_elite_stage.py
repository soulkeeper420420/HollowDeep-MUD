#!/usr/bin/env python3
"""Exercise regional elite staging guards with an isolated predecessor double.

This suite never builds a replacement server or imports private source. Actual
ELF32 compilation and native gameplay are separate, mandatory release gates.
"""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import struct
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
FAKE_PREDECESSOR = '''
import hashlib
from pathlib import Path
from types import SimpleNamespace
def digest(data): return hashlib.sha256(data).hexdigest()
def regular(path): return Path(path).read_bytes()
def hash_at(root, path):
    target = Path(root) / path
    return digest(target.read_bytes()) if target.exists() else None
def snapshot_source(root):
    return {p.name: p.read_bytes() for p in (Path(root) / "src_3.00").iterdir()
            if p.name == "Makefile" or p.suffix in (".c", ".h", ".inc", ".S")}
def source_hashes(snapshot): return {name: digest(data) for name, data in sorted(snapshot.items())}
BINARY = "src_3.00/frp.new"
HELP = frozenset({"help/help.249", "help/help.250"})
CHECKS = {"prior release gate"}
def replay_world(root): return {name: hash_at(root, name) for name in sorted(HELP)}
party = SimpleNamespace(support=SimpleNamespace(regular=regular, digest=digest, protected_dir=lambda p: None),
    hash_at=hash_at, symbols=lambda p: set(), activate=lambda *a, **kw: None, FLAGS=())
sources = SimpleNamespace(snapshot_source=snapshot_source, source_hashes=source_hashes,
    FORBIDDEN_MARKERS=(b"forbidden-fixture-marker",))
previous = SimpleNamespace(previous=SimpleNamespace(verify_catalog=lambda world: None))
'''


def native_snapshot():
    # These tiny synthetic functions are independent of all private source.
    return {name: data.encode("ascii") for name, data in {
        "Makefile": "OBJECTS = global.o creature.o\nfrp.new: $(OBJECTS)\n\tcc objects\n",
        "global.c": '#include "mstruct.h"\n#include "hollowdeep_bounty.h"\n'
                    '{ "journal", 250, hd_journal },\n{ "hjournal", 250, hd_journal },\n',
        "hollowdeep.c": 'int hcommands(creature *player, cmd *command)\n{\n'
            '    print(player->fd, "Chronicles: hquest, hquest accept <id>, hquest survey, hquest claim <id>, hprofile\\n");\n}\n',
        "hollowdeep_home.c": "case 242: case 244: case 247: case 249: case 250:\n    return 0;\n",
        "room.c": '#include "mstruct.h"\nvoid add_permcrt_rom(rom_ptr)\nroom *rom_ptr;\n{\n'
                  '    F_SET(crt_ptr, MPERMT);\n    add_crt_rom(crt_ptr, rom_ptr);\n'
                  '    hd_bounty_monster_origin(crt_ptr, rom_ptr->perm_mon[i].misc);\n}\n'
                  'void del_ply_rom(ply_ptr, rom_ptr)\ncreature *ply_ptr;\nroom *rom_ptr;\n{\n'
                  '\tply_ptr->parent_rom = 0;\n}\n',
        "files1.c": '#include "mstruct.h"\nint read_rom(fd, rom_ptr)\nint fd;\nroom *rom_ptr;\n{\n'
                    '    if (error) return -1;\n    hd_bounty_restore_room(rom_ptr);\n    return 0;\n}\n'
                    'void free_crt(crt_ptr)\ncreature *crt_ptr;\n{\n'
                    '\thd_bounty_monster_forget(crt_ptr);\n\tfree(crt_ptr);\n}\n',
        "combat.c": '#include "mstruct.h"\nint update_combat(crt_ptr)\ncreature *crt_ptr;\n{\n'
                    '   int      n = 0,rtn = 0,p = 0,fd,t = 0;\n   crt_ptr->NUMHITS++;\n'
                    '   if (ordinary_melee) {\n'
                    '        n = hd_ward_melee(crt_ptr, att_ptr, mdice(crt_ptr));\n'
                    '        if (n <= 0) return 0;\n   }\n   return 0;\n}\n',
        "command5.c": '#include "mstruct.h"\nint attack_crt(ply_ptr, crt_ptr)\n'
                      'creature *ply_ptr, *crt_ptr;\n{\n'
                      '        print(fd, "You hit for %d damage.\\n", n);\n'
                      '        m = MIN(crt_ptr->hpcur, n);\n        crt_ptr->hpcur -= n;\n}\n',
        "creature.c": '#include "mstruct.h"\nvoid die(crt_ptr, att_ptr)\ncreature *crt_ptr, *att_ptr;\n{\n'
                      '    if (crt_ptr->type == MONSTER) {\n        struct hd_party_rewards party;\n'
                      '        hd_party_begin(crt_ptr, &party);\n'
                      '        while (ep) {\n#ifdef HD74_PRIVATE_NATIVE\n'
                      'ply_ptr->experience = banked_xp(ply_ptr, expdiv);\n'
                      '#else\nply_ptr->experience += expdiv;\n#endif\n'
                      '        }\n        list_native_carrying();\n        capture_native_corpse();\n    }\n}\n',
        "preserved.inc": "/* Unrelated predecessor implementation must remain byte-identical. */\n",
    }.items()}


def room_data(number, title):
    header = bytearray(480)
    struct.pack_into("<h", header, 0, number)
    header[2:2 + len(title)] = title.encode()
    return bytes(header) + struct.pack("<6i", 0, 0, 0, 0, 0, 0)


class StageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.loader_directory = tempfile.TemporaryDirectory(prefix="hollowdeep-elite-stage-loader-")
        cls.addClassCleanup(cls.loader_directory.cleanup)
        checkout = Path(cls.loader_directory.name)
        (checkout / "deploy").mkdir()
        (checkout / "engine").symlink_to(ROOT / "engine", target_is_directory=True)
        script = checkout / "deploy/stage-regional-elites.py"
        shutil.copyfile(ROOT / "deploy/stage-regional-elites.py", script)
        (checkout / "deploy/stage-hunter-services.py").write_text(FAKE_PREDECESSOR)
        spec = importlib.util.spec_from_file_location("regional_elite_stage_test", script)
        cls.stage = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.stage)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="hollowdeep-elite-stage-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.world = self.root / "native"
        self.output = self.root / "candidate"
        for directory in ("src_3.00", "help", "rooms", "objmon"):
            (self.world / directory).mkdir(parents=True, exist_ok=True)
        for name, data in native_snapshot().items():
            (self.world / "src_3.00" / name).write_bytes(data)
        (self.world / self.stage.BINARY).write_bytes(b"baseline executable")
        for name in self.stage.previous.HELP:
            (self.world / name).write_bytes(("Inherited " + name + "\n").encode())
        for elite in self.stage.elite_world.ELITES:
            (self.world / f"rooms/r{elite.room:05d}").write_bytes(room_data(elite.room, elite.room_name))
        self.predecessor = {
            "hunter_services": True, "quest_journal": True, "hunters": True, "bounties": True,
            "candidate_source_inputs": self.stage.sources.source_hashes(native_snapshot()),
            "candidate": {name: self.stage.party.hash_at(self.world, name) for name in
                          (self.stage.BINARY, "src_3.00/creature.c", "help/help.249")},
            "replay_world": self.stage.previous.replay_world(self.world),
        }
        self.predecessor_file = self.root / "predecessor.json"
        self.predecessor_file.write_text(json.dumps(self.predecessor, sort_keys=True))
        self.stage.BASELINE = hashlib.sha256(self.predecessor_file.read_bytes()).hexdigest()

    def build(self):
        def fake_build(*args, **kwargs):
            executable = bytearray(64)
            executable[:7] = b"\x7fELF\x01\x01\x01"
            executable[18:20] = b"\x03\x00"
            (self.output / self.stage.BINARY).write_bytes(executable)
        def symbols(path):
            return self.stage.NEW_SYMBOLS if self.output in Path(path).parents else set()
        with patch.object(self.stage.subprocess, "run", side_effect=fake_build), \
                patch.object(self.stage.party, "symbols", side_effect=symbols):
            self.stage.stage(self.world, self.output, self.predecessor)
        return json.loads((self.output / "manifest.json").read_text())

    def receipt(self, manifest):
        path = self.root / "replay.json"
        path.write_text(json.dumps({"status": "passed",
            "manifest": hashlib.sha256((self.output / "manifest.json").read_bytes()).hexdigest(),
            "binary": manifest["candidate"][self.stage.BINARY], "checks": sorted(self.stage.CHECKS)}))
        return path

    def test_unpinned_staging_replay_and_activation_all_refuse(self):
        self.stage.BASELINE = None
        for action in (
            lambda: self.stage.load_predecessor(self.predecessor_file),
            lambda: self.stage.verify_world(self.world, self.predecessor),
            lambda: self.stage.verify_candidate(self.output, {}),
            lambda: self.stage.stage(self.world, self.output, self.predecessor),
            lambda: self.stage.activate(self.output, self.root / "none", self.root, self.predecessor),
        ):
            with self.assertRaisesRegex(RuntimeError, "unpinned"):
                action()
        self.assertFalse(self.output.exists())

    def test_predecessor_hash_is_exact(self):
        self.assertEqual(self.stage.load_predecessor(self.predecessor_file), self.predecessor)
        self.predecessor_file.write_text("{}")
        with self.assertRaisesRegex(RuntimeError, "exact reviewed"):
            self.stage.load_predecessor(self.predecessor_file)

    def test_transform_changes_only_reviewed_files_and_preserves_all_other_source(self):
        before = native_snapshot()
        after = dict(before)
        self.stage.transform(after)
        changed = {name for name in after if after[name] != before.get(name)}
        self.assertEqual(changed, set(self.stage.NEW) | set(self.stage.PATCHED))
        self.assertEqual(before["preserved.inc"], after["preserved.inc"])
        combat = after["combat.c"].decode()
        self.assertLess(combat.index("hd_elite_outgoing("), combat.index("hd_ward_melee(crt_ptr, att_ptr, n);"))
        self.assertIn("if (n <= 0) return 0;", combat)
        self.assertIn("hd_elite_before_attack(crt_ptr, att_ptr, hd_elite_now)) return 0;", combat)
        death = after["creature.c"].decode()
        self.assertLess(death.index("#endif"), death.index("if (expdiv > 0)"))
        self.assertLess(death.index("hd_elite_drop_ready("), death.index("list_native_carrying();"))
        self.assertLess(death.index("hd_elite_drop_ready("), death.index("capture_native_corpse();"))
        self.assertNotIn("lasttime[", after["combat.c"].decode())

    def test_id_names_and_repeat_transforms_refused(self):
        for collision in ('{ "other", 251, other },', '{ "elite", 252, other },', '{ "ELITES", 84, other },'):
            with self.subTest(collision=collision):
                source = native_snapshot()
                source["global.c"] += collision.encode()
                before = dict(source)
                with self.assertRaisesRegex(RuntimeError, "occupied"):
                    self.stage.transform(source)
                self.assertEqual(source, before)
        source = native_snapshot()
        self.stage.transform(source)
        with self.assertRaisesRegex(RuntimeError, "already present"):
            self.stage.transform(source)

    def test_missing_or_drifted_anchors_leave_input_unchanged(self):
        for name, anchor in (
            ("combat.c", b"n = hd_ward_melee(crt_ptr, att_ptr, mdice(crt_ptr));"),
            ("creature.c", b"#else\nply_ptr->experience += expdiv;\n#endif"),
            ("command5.c", b'print(fd, "You hit for %d damage.\\n", n);'),
            ("room.c", b"hd_bounty_monster_origin(crt_ptr, rom_ptr->perm_mon[i].misc);"),
        ):
            with self.subTest(name=name):
                source = native_snapshot()
                source[name] = source[name].replace(anchor, b"changed predecessor")
                before = dict(source)
                with self.assertRaisesRegex(RuntimeError, "transform refused"):
                    self.stage.transform(source)
                self.assertEqual(source, before)

    def test_staging_manifest_binds_sources_world_help_and_new_targets(self):
        before = {p.relative_to(self.world).as_posix(): p.read_bytes() for p in self.world.rglob("*") if p.is_file()}
        manifest = self.build()
        after = {p.relative_to(self.world).as_posix(): p.read_bytes() for p in self.world.rglob("*") if p.is_file()}
        self.assertEqual(before, after)
        self.assertEqual(set(manifest["candidate"]), self.stage.TARGETS)
        self.assertEqual(set(manifest["replay_world"]), self.stage.HELP)
        self.assertEqual(set(manifest["elite_world"]), self.stage.WORLD_TARGETS)
        self.assertEqual((self.output / "src_3.00/preserved.inc").read_bytes(), native_snapshot()["preserved.inc"])
        self.assertEqual(manifest["predecessor_manifest"], self.stage.BASELINE)
        self.assertIsNone(manifest["baseline"]["objmon/m08"])
        self.stage.verify_candidate(self.output, manifest)

    def test_full_source_and_inherited_help_tampering_rejected(self):
        manifest = self.build()
        for path in ("src_3.00/preserved.inc", "help/help.250", "rooms/r00256", "objmon/m08"):
            with self.subTest(path=path):
                target = self.output / path
                original = target.read_bytes()
                target.write_bytes(original + b"changed")
                with self.assertRaisesRegex(RuntimeError, "exact manifest"):
                    self.stage.verify_candidate(self.output, manifest)
                target.write_bytes(original)

    def test_world_metadata_tampering_rejected(self):
        manifest = self.build()
        bad = copy.deepcopy(manifest)
        bad["elite_world"]["rooms/r00256"]["bytes"] += 1
        with self.assertRaisesRegex(RuntimeError, "exact manifest"):
            self.stage.verify_candidate(self.output, bad)
        bad = copy.deepcopy(manifest)
        bad["rooms"] = {}
        with self.assertRaisesRegex(RuntimeError, "exact manifest"):
            self.stage.verify_candidate(self.output, bad)
        bad = copy.deepcopy(manifest)
        bad["baseline"]["src_3.00/combat.c"] = None
        with self.assertRaisesRegex(RuntimeError, "exact manifest"):
            self.stage.verify_candidate(self.output, bad)

    def test_locked_activation_callback_repeats_global_collision_scan(self):
        manifest = self.build()
        receipt = self.receipt(manifest)
        activation = Mock()
        with patch.object(self.stage.party, "activate", activation):
            self.stage.activate(self.output, receipt, self.root, self.predecessor)
        kwargs = activation.call_args.kwargs
        self.assertEqual(kwargs["targets"], self.stage.TARGETS)
        self.assertEqual(kwargs["journal"], "regional-elites")
        self.assertTrue(kwargs["allow_existing_clans"])
        callback = kwargs["verify_world"]
        callback(self.world)
        # This file is outside every activation target and predecessor hash.
        # Only the repeated whole-world audit can notice the collision.
        collision = bytearray(room_data(444, "Unrelated Room"))
        struct.pack_into("<h", collision, 192, 800)
        (self.world / "rooms/r00444").write_bytes(collision)
        with self.assertRaisesRegex(RuntimeError, "already references"):
            callback(self.world)

    def test_replay_checks_are_exact_and_cannot_be_duplicated(self):
        manifest = self.build()
        receipt = self.receipt(manifest)
        data = json.loads(receipt.read_text())
        data["checks"][-1] = data["checks"][0]
        receipt.write_text(json.dumps(data))
        activation = Mock()
        with patch.object(self.stage.party, "activate", activation), \
                self.assertRaisesRegex(RuntimeError, "replay does not match"):
            self.stage.activate(self.output, receipt, self.root, self.predecessor)
        activation.assert_not_called()

    def test_occupied_output_and_world_inputs_are_rejected(self):
        self.output.mkdir()
        with self.assertRaisesRegex(RuntimeError, "fresh private"):
            self.stage.stage(self.world, self.output, self.predecessor)
        with self.assertRaisesRegex(RuntimeError, "fresh private"):
            self.stage.stage(self.world, self.world / "candidate", self.predecessor)


if __name__ == "__main__":
    unittest.main()
