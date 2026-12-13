#!/usr/bin/env python3
"""Check Guild stage/replay guards without a host, native login or activation."""
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "deploy" / file)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


release = load("tested_hunter_services_stage", "stage-hunter-services.py")
replay = load("tested_hunter_services_replay", "replay-hunter-services.py")
TEST_PIN = "1" * 64


def native_source():
    return {
        "hollowdeep_bounty.c": b"/* Reviewed predecessor bounty runtime. */\n",
        "hollowdeep.c": b"int private_training_hook;\n#include \"hollowdeep_journal.inc\"\n",
        "hollowdeep_journal.inc": b"int hd_journal(void) { return 0; }\n",
        "hollowdeep_home.c": b"int private_native_store;\n",
        "private_progression.c": b"int retained_private_progression;\n",
        "Makefile": b"OBJECTS = private_progression.o hollowdeep.o hollowdeep_bounty.o\n",
        "global.c": b'{ "journal", 250, hd_journal },\n{ "bounties", 249, hd_bounty },\n',
    }


class BaselineAndTransformTests(unittest.TestCase):
    def test_unset_pin_refuses_before_world_reads_or_mutations(self):
        with patch.object(release, "BASELINE", None), \
                patch.object(release, "verify_world") as verify, \
                patch.object(release.party, "activate") as activate, \
                patch.object(release.party.support, "regular") as regular:
            for action in (
                lambda: release.load_predecessor(Path("missing-manifest")),
                lambda: release.stage(Path("world"), Path("candidate"), {}),
                lambda: release.activate(Path("candidate"), Path("receipt"), Path("helpers"), {}),
            ):
                with self.assertRaisesRegex(RuntimeError, "unpinned"):
                    action()
            verify.assert_not_called()
            activate.assert_not_called()
            regular.assert_not_called()
        with patch.object(replay.stage, "BASELINE", None), patch.object(replay.subprocess, "Popen") as process:
            with self.assertRaisesRegex(RuntimeError, "unpinned"):
                replay.run(Path("candidate"), Path("output"))
            process.assert_not_called()

    def test_predecessor_requires_the_exact_pinned_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "journal.json"
            raw = b'{"quest_journal":true}\n'
            path.write_bytes(raw)
            with patch.object(release, "BASELINE", release.party.support.digest(raw)):
                self.assertEqual(release.load_predecessor(path), {"quest_journal": True})
                path.write_bytes(raw + b" ")
                with self.assertRaisesRegex(RuntimeError, "exact reviewed"):
                    release.load_predecessor(path)

    def test_replaces_only_bounty_source_and_preserves_private_journal_inputs(self):
        source = native_source()
        before = copy.deepcopy(source)
        release.transform(source)
        self.assertEqual(set(source), set(before))
        self.assertEqual({name for name in source if source[name] != before[name]}, {release.SOURCE})
        self.assertEqual(source[release.SOURCE], (ROOT / "engine/extensions" / release.SOURCE).read_bytes())
        with self.assertRaisesRegex(RuntimeError, "already present"):
            release.transform(source)
        for missing in ({}, {release.SOURCE: b"static void show_guild_dossier(void);"}):
            with self.assertRaises(RuntimeError):
                release.transform(missing)

    def test_activation_targets_exclude_unchanged_inherited_help_and_sources(self):
        self.assertEqual(release.TARGETS, {
            "src_3.00/frp.new", "src_3.00/hollowdeep_bounty.c", "help/help.249",
        })
        self.assertIn("help/help.250", release.HELP)
        self.assertNotIn("help/help.250", release.TARGETS)
        self.assertTrue(release.previous.CHECKS < release.CHECKS)
        self.assertEqual(release.CHECKS - release.previous.CHECKS, {
            release.DISCOVERY_CHECK, release.DOSSIER_CHECK, release.PERSISTENCE_CHECK,
        })

    def test_existing_output_is_never_reused(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(release, "BASELINE", TEST_PIN), \
                patch.object(release, "verify_world") as verify:
            with self.assertRaisesRegex(RuntimeError, "fresh private"):
                release.stage(Path(directory) / "world", Path(directory), {})
            verify.assert_not_called()

    def test_binary_requires_elf32_and_exact_existing_exports(self):
        image = bytearray(32)
        image[:7] = b"\x7fELF\x01\x01\x01"
        image[18:20] = b"\x03\x00"
        symbols = {"hd_journal", "hd_bounty", "private_training_hook"}
        with patch.object(release.party.support, "regular", return_value=bytes(image)), \
                patch.object(release.party, "symbols", return_value=symbols):
            release.validate_binary(Path("candidate"), Path("baseline"))
        for changed in (symbols | {"unexpected_export"}, symbols - {"hd_journal"}):
            with patch.object(release.party.support, "regular", return_value=bytes(image)), \
                    patch.object(release.party, "symbols", side_effect=[changed, symbols]):
                with self.assertRaisesRegex(RuntimeError, "ELF32"):
                    release.validate_binary(Path("candidate"), Path("baseline"))
        image[4] = 2
        with patch.object(release.party.support, "regular", return_value=bytes(image)):
            with self.assertRaisesRegex(RuntimeError, "ELF32"):
                release.validate_binary(Path("candidate"), Path("baseline"))


class WorldTests(unittest.TestCase):
    def test_complete_source_and_predecessor_fingerprints_are_required(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(release, "BASELINE", TEST_PIN), \
                patch.object(release.previous.previous, "verify_catalog") as catalog:
            world = Path(directory)
            (world / "src_3.00").mkdir()
            (world / "help").mkdir()
            for name, data in native_source().items():
                (world / "src_3.00" / name).write_bytes(data)
            (world / release.BINARY).write_bytes(b"reviewed journal binary")
            (world / release.GUIDE).write_bytes(b"reviewed bounty help")
            predecessor = {"quest_journal": True, "hunters": True, "bounties": True,
                           "candidate_source_inputs": release.sources.source_hashes(native_source()),
                           "candidate": release.fingerprint(world)}
            self.assertEqual(release.verify_world(world, predecessor), native_source())
            catalog.assert_called_once_with(world)
            changed = copy.deepcopy(predecessor)
            changed["quest_journal"] = False
            with self.assertRaisesRegex(RuntimeError, "predecessor"):
                release.verify_world(world, changed)
            (world / "src_3.00/private_new.inc").write_bytes(b"unreviewed private addition")
            with self.assertRaisesRegex(RuntimeError, "differ"):
                release.verify_world(world, predecessor)
            (world / "src_3.00/private_new.inc").unlink()
            (world / release.GUIDE).write_bytes(b"changed help")
            with self.assertRaisesRegex(RuntimeError, "differ"):
                release.verify_world(world, predecessor)


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.pin = patch.object(release, "BASELINE", TEST_PIN)
        self.pin.start()
        self.addCleanup(self.pin.stop)
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.candidate = self.root / "candidate"
        self.candidate.mkdir()
        source = self.candidate / "src_3.00"
        source.mkdir()
        (source / release.SOURCE).write_bytes(b"int reviewed_bounty;\n")
        (source / "private_progression.c").write_bytes(b"int private_progression;\n")
        (self.candidate / release.BINARY).write_bytes(b"candidate native executable")
        for name in release.HELP:
            target = self.candidate / name
            target.parent.mkdir(exist_ok=True)
            target.write_text("Reviewed replay help: " + name + "\n")
        self.manifest = {
            "hunter_services": True, "quest_journal": True, "hunters": True, "bounties": True,
            "predecessor_manifest": TEST_PIN,
            "baseline": {name: "b" * 64 for name in release.TARGETS},
            "candidate": release.fingerprint(self.candidate),
            "candidate_source_inputs": release.sources.source_hashes(release.sources.snapshot_source(self.candidate)),
            "replay_world": release.replay_world(self.candidate),
        }
        self.receipt = self.root / "replay.json"
        self.data = {"status": "passed", "binary": self.manifest["candidate"][release.BINARY],
                     "checks": sorted(release.CHECKS)}
        self.write_manifest()
        self.predecessor = {"candidate": {release.BINARY: "b" * 64}}

    def write_manifest(self):
        raw = (json.dumps(self.manifest, indent=2, sort_keys=True) + "\n").encode()
        (self.candidate / "manifest.json").write_bytes(raw)
        self.data["manifest"] = release.party.support.digest(raw)

    def attempt(self):
        self.receipt.write_text(json.dumps(self.data) + "\n")
        with patch.object(release.party, "activate") as activate, \
                patch.object(release.party.support, "protected_dir"):
            release.activate(self.candidate, self.receipt, self.root / "helpers", self.predecessor)
            return activate

    def test_exact_receipt_uses_guarded_three_file_activation(self):
        activate = self.attempt()
        activate.assert_called_once()
        self.assertEqual(activate.call_args.kwargs["journal"], "hunter-services")
        self.assertEqual(activate.call_args.kwargs["targets"], release.TARGETS)
        self.assertEqual(activate.call_args.kwargs["baseline_binary"], "b" * 64)
        self.assertTrue(callable(activate.call_args.kwargs["verify_world"]))

    def test_forged_missing_duplicate_or_malformed_checks_are_rejected(self):
        original = copy.deepcopy(self.data)
        for field, value in (
            ("status", "failed"), ("manifest", "c" * 64), ("binary", "d" * 64),
            ("checks", self.data["checks"][:-1]),
            ("checks", self.data["checks"] + [self.data["checks"][0]]),
            ("checks", ["unreviewed"] + self.data["checks"][1:]),
            ("checks", None), ("checks", [{}]),
        ):
            with self.subTest(field=field, value=value):
                self.data = copy.deepcopy(original)
                self.data[field] = value
                with self.assertRaises(RuntimeError):
                    self.attempt()

    def test_candidate_source_private_inputs_and_inherited_help_cannot_drift(self):
        for name in (release.BINARY, "src_3.00/private_progression.c", release.GUIDE, "help/help.250"):
            with self.subTest(name=name):
                path = self.candidate / name
                before = path.read_bytes()
                path.write_bytes(before + b"unreviewed change")
                with self.assertRaisesRegex(RuntimeError, "exact manifest"):
                    self.attempt()
                path.write_bytes(before)
        (self.candidate / "src_3.00/unreviewed.inc").write_bytes(b"private source drift")
        with self.assertRaisesRegex(RuntimeError, "exact manifest"):
            self.attempt()

    def test_manifest_cannot_change_predecessor_or_activation_inventory(self):
        original = copy.deepcopy(self.manifest)
        for field, value in (
            ("predecessor_manifest", "c" * 64), ("quest_journal", False), ("hunter_services", False),
            ("candidate", {**self.manifest["candidate"], "help/help.250": self.manifest["replay_world"]["help/help.250"]}),
            ("replay_world", {release.GUIDE: self.manifest["replay_world"][release.GUIDE]}),
            ("baseline", {name: None for name in release.TARGETS}),
        ):
            with self.subTest(field=field):
                self.manifest = copy.deepcopy(original)
                self.manifest[field] = value
                self.write_manifest()
                with self.assertRaisesRegex(RuntimeError, "exact manifest"):
                    self.attempt()


class ReplayGuardTests(unittest.TestCase):
    def test_optional_rollback_copy_requires_the_exact_predecessor_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "reviewed-journal-engine"
            source.write_bytes(b"reviewed synthetic predecessor")
            output = root / "output"
            output.mkdir()
            manifest = {"baseline": {replay.stage.BINARY: "0" * 64}}
            with self.assertRaisesRegex(RuntimeError, "approved Journal predecessor"):
                replay.prepare_rollback(output, manifest, source)
            self.assertFalse((output / "rollback-engine").exists())
            manifest["baseline"][replay.stage.BINARY] = replay.stage.party.support.digest(source.read_bytes())
            old = replay.prepare_rollback(output, manifest, source)
            self.assertEqual(old.read_bytes(), source.read_bytes())
            self.assertEqual(old.stat().st_mode & 0o777, 0o755)
            with self.assertRaisesRegex(RuntimeError, "already exist"):
                replay.prepare_rollback(output, manifest, source)

    def test_check_inventory_keeps_inherited_gates_and_rejects_false_or_duplicate_results(self):
        runner = object.__new__(replay.Replay)
        runner.checks = []
        with patch("builtins.print"):
            runner.check(replay.journal.PERSONAL_CHECK, True)
            runner.check(replay.stage.DOSSIER_CHECK, True)
        for name, result in ((replay.stage.DOSSIER_CHECK, True), ("unreviewed gate", True),
                             (replay.stage.PERSISTENCE_CHECK, False)):
            with self.assertRaises(RuntimeError):
                runner.check(name, result)
        self.assertEqual(runner.checks, [replay.journal.PERSONAL_CHECK, replay.stage.DOSSIER_CHECK])

    def test_read_windows_reject_file_asset_or_bounty_changes(self):
        for changed in (None, "hunter_files", "hunter_assets", "hunter_records"):
            with self.subTest(changed=changed):
                runner = object.__new__(replay.Replay)
                client = Mock()
                client.command.return_value = "observed response"
                runner.clients = {replay.home.GUEST: client}
                for method in ("hunter_files", "hunter_assets", "hunter_records"):
                    setattr(runner, method, Mock(side_effect=[{"before": 1}, {"before": 2 if method == changed else 1}]))
                with patch.object(replay.journal, "wrapped_command", return_value="observed response") as wrapped:
                    if changed:
                        with self.assertRaisesRegex(RuntimeError, "authoritative state or assets"):
                            runner.hunter_reads(replay.home.GUEST, (("bounty services", "expected response"),))
                    else:
                        self.assertEqual(runner.hunter_reads(replay.home.GUEST, (("bounty services", "expected response"),)),
                                         {"bounty services": "observed response"})
                    wrapped.assert_called_once_with(client, "bounty services", "expected response", paginate=False, empty_page_eof=True)

    def test_native_wrapping_keeps_every_dossier_fact_required(self):
        runner = object.__new__(replay.Replay)
        client = Mock()
        runner.clients = {replay.home.GUEST: client}
        for method in ("hunter_files", "hunter_assets", "hunter_records"):
            setattr(runner, method, Mock(return_value={"unchanged": True}))
        command = "bounty dossier mansion-rats"
        expected = ("HUNTER'S GUILD / DOSSIER", "Template level: 1 | Maximum HP: 96")
        client.command.return_value = "HUNTER'S GUILD /\r\n DOSSIER\nTemplate level: 1 | Maximum\nHP: 96"
        self.assertEqual(runner.hunter_reads(replay.home.GUEST, ((command, expected),))[command], client.command.return_value)
        client.command.return_value = "HUNTER'S GUILD / DOSSIER\nTemplate level: 2 | Maximum HP: 96"
        with self.assertRaisesRegex(RuntimeError, "missing exact expected words"):
            runner.hunter_reads(replay.home.GUEST, ((command, expected),))

    def test_explicit_save_exposes_unsaved_asset_changes(self):
        runner = object.__new__(replay.Replay)
        runner.command = Mock()
        runner.hunter_assets = Mock(return_value={"gold": "changed"})
        runner.hunter_records = Mock(return_value={"completed": 2})
        with self.assertRaisesRegex(RuntimeError, "explicitly saved"):
            runner.save_hunter_assets({"gold": "original"}, {"completed": 2})
        self.assertEqual(runner.command.call_count, 3)

    def test_dossier_cases_cover_all_nine_reviewed_fixture_targets(self):
        runner = object.__new__(replay.Replay)
        cases = runner.dossier_cases()
        self.assertEqual({line for line, _ in cases}, {"bounty dossier " + row[0] for row in replay.journal.bounty.CONTRACTS})
        self.assertEqual(len(cases), 9)
        for _, expected in cases:
            self.assertIn("Template level: 1 | Maximum HP: 96", expected)


if __name__ == "__main__":
    unittest.main()
