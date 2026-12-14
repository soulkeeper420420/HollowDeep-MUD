#!/usr/bin/env python3
"""Exercise integration against the pinned old portable sources plus private-shaped fixtures.

The original native ward and mount state are private. This source-boundary
test reconstructs the reviewed inline catalogue, native flee include, and
movement checkpoint shapes. It cannot issue a private executable receipt.
"""
import argparse
import importlib.util
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


suite = load("suite", HERE / "stage-native-flag-suite.py")
ward = load("ward_fixture", HERE / "test-mirror-target.py")
source_fixture = None


def fixture(archive):
    with tempfile.TemporaryDirectory(prefix="hollowdeep-native-suite-") as temp:
        root = Path(temp)
        old = root / "reviewed"
        old.mkdir()
        data = subprocess.check_output(["git", "-C", str(ROOT), "archive", suite.BASE, "engine"], timeout=30)
        subprocess.run(["tar", "-xf", "-", "-C", str(old)], input=data, check=True, timeout=30)
        world = root / "world"
        subprocess.run([sys.executable, "-B", str(old / "engine/manage.py"), "prepare",
                        "--archive", str(archive), "--destination", str(world), "--admin", "Realmkeeper"],
                       check=True, timeout=90)
        snapshot = {path.name: path.read_bytes() for path in (world / "src_3.00").iterdir()
                    if path.is_file() and (path.name == "Makefile" or path.suffix in (".c", ".h", ".inc", ".S"))}
    # The public build uses external includes and doesn't have the private
    # atomic store/ward subsystem. Preserve all actual portable handler bodies
    # while substituting only the known private integration boundaries.
    snapshot.pop(suite.NEW_SOURCE)
    snapshot[suite.BOUNTY] = suite.previous(suite.BOUNTY)
    raw = snapshot[suite.CATALOG]
    start = raw.index(b'#include "hd_flag_catalog.inc"')
    end = raw.index(b"int dmcommands(creature *player, cmd *command)", start)
    snapshot[suite.CATALOG] = raw[:start] + suite.catalogue(old=True) + b"\n" + raw[end:]
    snapshot["magic1.c"] += b"\n" + ward.fixture().encode("latin-1")
    snapshot["hd_player_store.c"] = b'#include "hd_home_store.inc"\n'
    snapshot["hd_home_store.inc"] = suite.previous("hd_home_store.inc")
    snapshot["command7.c"] = snapshot["command7.c"].replace(b'#include "mstruct.h"',
                                                          b'#include "hd_player_store.h"', 1)
    for name, function in (("command2.c", "move"), ("command6.c", "go")):
        text = snapshot[name].decode("latin-1")
        matches = list(re.finditer(r"(?ms)^int " + function + r"\(.*?^\}", text))
        if len(matches) != 1:
            raise RuntimeError("Expected original portable movement function")
        match = matches[0]
        body = match.group()
        body = body[:-1] + "    if (hd79_breath_precommit(ply_ptr,rom_ptr)<0) return 0;\n}"
        snapshot[name] = (text[:match.start()] + body + text[match.end():]).encode("latin-1")
    return snapshot


class NativeSuiteTest(unittest.TestCase):
    def setUp(self):
        self.old = dict(source_fixture)

    def test_combined_transform_keeps_native_modules_and_adds_one_header(self):
        updated = suite.transform(self.old)
        self.assertEqual(set(updated), set(self.old) | {suite.NEW_SOURCE})
        self.assertEqual(self.old, source_fixture)
        self.assertEqual(updated["hd_player_store.c"], self.old["hd_player_store.c"])
        self.assertEqual(updated["Makefile"], self.old["Makefile"])
        self.assertEqual(updated["global.c"], self.old["global.c"])
        self.assertIn(b'#include "hd_player_store.h"', updated["command7.c"])
        self.assertNotIn(b'#include "mstruct.h"', updated["command7.c"])
        self.assertIn(b'#include "hd_flags.h"', updated[suite.CATALOG])
        self.assertIn(b"HD_MUTE_BOUNTY_PROGRESS", updated[suite.BOUNTY])
        self.assertIn(b"HD_MONSTER_ELITE_FREQUENT", updated[suite.BOUNTY])
        self.assertIn(b"hd_mount_route_state, ply_ptr", updated["command2.c"])
        self.assertIn(b"hd_mount_route_state, ply_ptr", updated["command6.c"])
        self.assertIn(b"int hd_mount_route_state(void *context)", updated["hd_home_store.inc"])
        self.assertIn(b"hd_sanctuary_status(", updated["combat.c"])
        self.assertIn(b"You invoke mirror-images on %s", updated["magic1.c"])
        self.assertIn(b"if (index == 3) state->images = 5;", updated["magic1.c"])
        self.assertEqual(suite.transform(self.old), updated)

    def test_changed_hunter_source_rejected(self):
        self.old[suite.BOUNTY] += b"\n/* unreviewed */"
        with self.assertRaisesRegex(RuntimeError, "Hunter Services source"):
            suite.transform(self.old)

    def test_changed_catalog_rejected(self):
        self.old[suite.CATALOG] = self.old[suite.CATALOG].replace(b"MUTE_BONUS", b"UNKNOWN", 1)
        with self.assertRaisesRegex(RuntimeError, "staff catalogue"):
            suite.transform(self.old)

    def test_private_flee_include_boundary_rejected(self):
        self.old["command7.c"] = self.old["command7.c"].replace(b"hd_player_store.h", b"other.h", 1)
        with self.assertRaisesRegex(RuntimeError, "private flee include"):
            suite.transform(self.old)

    def test_missing_private_checkpoint_rejected(self):
        self.old["command2.c"] = self.old["command2.c"].replace(
            b"hd79_breath_precommit(ply_ptr,rom_ptr)", b"unreviewed_checkpoint(ply_ptr,rom_ptr)")
        with self.assertRaisesRegex(RuntimeError, "checkpoint order"):
            suite.transform(self.old)

    def test_precommit_before_policy_rejected(self):
        anchor = b"\tif(F_ISSET(ext_ptr, XLOCKD)) {\n"
        source = self.old["command6.c"]
        matches = list(re.finditer(rb"(?ms)^int go\(.*?^\}", source))
        self.assertEqual(len(matches), 1)
        match = matches[0]
        body = match.group()
        self.assertEqual(body.count(anchor), 1)
        body = body.replace(anchor, b"    if (hd79_breath_precommit(ply_ptr,rom_ptr)<0) return 0;\n" + anchor, 1)
        self.old["command6.c"] = source[:match.start()] + body + source[match.end():]
        with self.assertRaisesRegex(RuntimeError, "checkpoint order"):
            suite.transform(self.old)

    def test_repeated_transform_refused(self):
        with self.assertRaisesRegex(RuntimeError, "Hunter Services source"):
            suite.transform(suite.transform(self.old))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    args = parser.parse_args()
    source_fixture = fixture(args.archive.resolve(strict=True))
    unittest.main(argv=[sys.argv[0]])
