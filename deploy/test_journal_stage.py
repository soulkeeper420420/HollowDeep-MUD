#!/usr/bin/env python3
"""Journal adapter guards without a production world, native login or activation."""
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("tested_journal_stage", ROOT / "deploy/stage-journal.py")
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)


def native_source():
    return {
        "global.c": b'#include "hollowdeep_bounty.h"\n{ "bounties", 249, hd_bounty },\n',
        "hollowdeep.h": b'int hquest(creature *player, cmd *command);\n',
        "hollowdeep_home.c": b'case 242: case 244: case 247: case 249:\n    return 0;\n',
        "Makefile": b'OBJECTS = private_progression.o hollowdeep.o\n',
        "private_progression.c": b'int retained_private_progression = 1;\n',
        "hollowdeep.c": (
            b'int retained_private_helper = 1;\nint hcommands(creature *player, cmd *command)\n{\n'
            b'        print(player->fd, "Training: hclass progress | Next goal: hquest next\\n");\n'
            b'    print(player->fd, "Chronicles: hquest, hquest accept <id>, hquest survey, hquest claim <id>, hprofile\\n");\n'
            b'    return 0;\n}\nint retained_private_tail = 2;\n'
        ),
    }


class TransformTests(unittest.TestCase):
    def test_preserves_private_source_and_only_adds_reviewed_journal_hooks(self):
        source = native_source()
        before = copy.deepcopy(source)
        release.transform(source)
        self.assertEqual(set(source), set(before) | {release.INCLUDE})
        self.assertEqual(source["private_progression.c"], before["private_progression.c"])
        for marker in (b"retained_private_helper", b"retained_private_tail"):
            self.assertIn(marker, source["hollowdeep.c"])
        self.assertEqual(source[release.INCLUDE],
                         (ROOT / "engine/extensions" / release.INCLUDE).read_bytes())
        for command in (b'{ "journal", 250, hd_journal }', b'{ "hjournal", 250, hd_journal }'):
            self.assertEqual(source["global.c"].count(command), 1)
        self.assertIn(b"case 249: case 250:", source["hollowdeep_home.c"])
        self.assertTrue(source["Makefile"].startswith(before["Makefile"]))
        self.assertIn(b"CFLAGS += -DHD_JOURNAL_BOUNTIES", source["Makefile"])

    def test_rejects_command_id_name_and_repeat_collisions(self):
        for registry in (b'{ "journal", 99, other },', b'{ "hjournal", 99, other },',
                         b'{ "other", 250, other },', b'int hd_journal();'):
            with self.subTest(registry=registry):
                source = native_source()
                source["global.c"] += registry
                with self.assertRaises(RuntimeError):
                    release.transform(source)
        source = native_source()
        release.transform(source)
        with self.assertRaises(RuntimeError):
            release.transform(source)

    def test_missing_or_duplicate_native_anchors_fail_closed(self):
        for filename, anchor in (
            ("global.c", b'{ "bounties", 249, hd_bounty },'),
            ("global.c", b'#include "hollowdeep_bounty.h"'),
            ("hollowdeep.h", b'int hquest(creature *player, cmd *command);'),
            ("hollowdeep_home.c", b'case 242: case 244: case 247: case 249:'),
        ):
            for replacement in (b"changed anchor", anchor + b"\n" + anchor):
                with self.subTest(filename=filename, replacement=replacement):
                    source = native_source()
                    source[filename] = source[filename].replace(anchor, replacement)
                    with self.assertRaises(RuntimeError):
                        release.transform(source)

    def test_existing_output_is_never_reused(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(release, "verify_world") as verify:
                with self.assertRaises(RuntimeError):
                    release.stage(Path(directory) / "world", Path(directory), {})
                verify.assert_not_called()


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.candidate = self.root / "candidate"
        self.candidate.mkdir()
        source = self.candidate / "src_3.00"
        source.mkdir()
        (source / "journal.c").write_text("int journal_candidate;\n")
        self.manifest = {
            "quest_journal": True,
            "hunters": True,
            "candidate": {release.BINARY: "a" * 64},
            "candidate_source_inputs": release.sources.source_hashes(
                release.sources.snapshot_source(self.candidate)),
        }
        raw = (json.dumps(self.manifest) + "\n").encode()
        (self.candidate / "manifest.json").write_bytes(raw)
        self.receipt = self.root / "replay.json"
        self.data = {"status": "passed", "manifest": release.party.support.digest(raw),
                     "binary": "a" * 64, "checks": sorted(release.CHECKS)}
        self.predecessor = {"candidate": {release.BINARY: "b" * 64}}

    def attempt(self):
        self.receipt.write_text(json.dumps(self.data) + "\n")
        with patch.object(release.party, "activate") as activate, \
                patch.object(release.party.support, "protected_dir"):
            release.activate(self.candidate, self.receipt, self.root / "helpers", self.predecessor)
            return activate

    def test_exact_receipt_uses_guarded_native_activation(self):
        activate = self.attempt()
        activate.assert_called_once()
        self.assertEqual(activate.call_args.kwargs["journal"], "quest-journal")
        self.assertEqual(activate.call_args.kwargs["targets"], release.TARGETS)
        self.assertEqual(activate.call_args.kwargs["baseline_binary"], "b" * 64)
        self.assertTrue(callable(activate.call_args.kwargs["verify_world"]))

    def test_forged_incomplete_or_duplicate_checks_are_rejected(self):
        original = copy.deepcopy(self.data)
        for field, value in (
            ("status", "failed"), ("manifest", "c" * 64), ("binary", "d" * 64),
            ("checks", self.data["checks"][:-1]),
            ("checks", self.data["checks"] + [self.data["checks"][0]]),
            ("checks", ["unreviewed"] + self.data["checks"][1:]),
        ):
            with self.subTest(field=field, value=value):
                self.data = copy.deepcopy(original)
                self.data[field] = value
                with self.assertRaises(RuntimeError):
                    self.attempt()

    def test_source_drift_after_replay_is_rejected(self):
        (self.candidate / "src_3.00/journal.c").write_text("int changed_after_replay;\n")
        with self.assertRaises(RuntimeError):
            self.attempt()

    def test_extra_inherited_source_after_replay_is_rejected(self):
        (self.candidate / "src_3.00/unreviewed.inc").write_text("int unreviewed;\n")
        with self.assertRaises(RuntimeError):
            self.attempt()


if __name__ == "__main__":
    unittest.main()
