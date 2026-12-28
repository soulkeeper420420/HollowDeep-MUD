#!/usr/bin/env python3
"""Check pinned predecessor recognition and source-only staging."""
import argparse
import hashlib
from pathlib import Path
import tempfile
import unittest
from stage_native import PINNED, SUPPORT, stage, transform

class TargetStageTests(unittest.TestCase):
    def setUp(self):
        self.raw = {p.name: p.read_bytes() for p in SOURCE.iterdir()
                    if p.is_file() and not p.is_symlink() and
                    (p.name == "Makefile" or p.suffix in (".c", ".h", ".inc"))}
    def test_only_reviewed_changes(self):
        mode, output = transform(self.raw)
        self.assertIn(mode, ("public-original","public-party-finder"))
        self.assertEqual({k for k in output if self.raw.get(k) != output[k]},
                         {"creature.c", "Makefile", SUPPORT})
        self.assertIn(b'if(match == 0)\n        return hd_monster_firstword_fallback', output["creature.c"])
        self.assertIn(b'if(EQUAL(cp->crt, str)', output["creature.c"])
        self.assertIn(b'creature.o: monster_keyword.inc', output["Makefile"])
        self.assertEqual(output["mtype.h"], self.raw["mtype.h"])
    def test_every_review_dependency_refuses_drift(self):
        for name in PINNED:
            with self.subTest(name=name):
                changed = dict(self.raw)
                changed[name] += b"\n/* source drift */\n"
                with self.assertRaises(ValueError): transform(changed)
                del changed[name]
                with self.assertRaises(ValueError): transform(changed)
    def test_duplicate_support(self):
        changed = dict(self.raw); changed[SUPPORT] = b"prior code"
        with self.assertRaises(ValueError): transform(changed)
    def test_stage_preserves_inputs(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); source = root / "source"; output = root / "output"
            source.mkdir()
            for name, content in self.raw.items(): (source / name).write_bytes(content)
            (source / "frp.new").write_bytes(b"not source")
            (source / "player-save").write_bytes(b"synthetic unrelated file")
            digest = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in source.iterdir()}
            changes = stage(source, output)
            self.assertEqual(set(changes), {"creature.c","Makefile",SUPPORT})
            self.assertTrue((output / "monster-keyword-stage.json").is_file())
            self.assertFalse((output / "frp.new").exists() or (output / "player-save").exists())
            self.assertEqual(digest, {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in source.iterdir()})
            with self.assertRaises(ValueError): stage(source,output)
            with self.assertRaises(ValueError): stage(source,source/"nested")
    def test_symlink_refusal(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); source = root / "source"; source.mkdir()
            (source / "creature.c").symlink_to(SOURCE/"creature.c")
            with self.assertRaises(ValueError): stage(source,root/"output")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args()
    SOURCE = args.source.resolve(strict=True)
    unittest.main(argv=[__file__],verbosity=2)
