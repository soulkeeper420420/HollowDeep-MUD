#!/usr/bin/env python3
"""Check Guild stage/replay guards without a host, native login or activation."""
import copy
from contextlib import ExitStack
import importlib.util
import json
from pathlib import Path
import shutil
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
        "hollowdeep.h": b"int hd_journal(void);\n",
        "hollowdeep_home.c": b"int private_native_store;\n",
        "hollowdeep_bonus.c": b"int old_bonus_runtime;\n",
        "hollowdeep_bonus.h": b"int old_bonus_declarations;\n",
        "update.c": b"int private_native_tick;\n",
        "command7.c": b"int private_native_escape;\n",
        "hollowdeep_help.c": b"int private_native_help;\n",
        "private_progression.c": b"int retained_private_progression;\n",
        "Makefile": b"OBJECTS = private_progression.o hollowdeep.o hollowdeep_bounty.o\n",
        "global.c": b'{ "journal", 250, hd_journal },\n{ "bounties", 249, hd_bounty },\n',
    }


def manifest_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


class ChainCase(unittest.TestCase):
    """Three real byte inventories and pinned synthetic release manifests."""
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.world = self.root / "world"
        self.original = native_source()
        self.successor = copy.deepcopy(self.original)
        for path in release.BONUS_SOURCES:
            self.successor[Path(path).name] += b"/* Reviewed Bonus Banners change. */\n"
        self.latest = copy.deepcopy(self.successor)
        for path in release.FLAG_SOURCES:
            self.latest[Path(path).name] += b"/* Reviewed Flag Atlas change. */\n"
        old_files = {"src_3.00/" + name: data for name, data in self.original.items()}
        old_files[release.BINARY] = b"reviewed Journal ELF32 fixture bytes"
        for name in release.previous.HELP | release.BONUS_HELP:
            old_files[name] = ("Original reviewed help: " + name + "\n").encode()
        current_files = {**old_files, **{"src_3.00/" + name: data for name, data in self.successor.items()}}
        current_files[release.BINARY] = b"reviewed Bonus Banners ELF32 fixture bytes"
        for name in release.BONUS_HELP:
            current_files[name] = ("Bonus Banners help: " + name + "\n").encode()
        latest_files = {**current_files, **{"src_3.00/" + name: data for name, data in self.latest.items()}}
        latest_files[release.BINARY] = b"reviewed Flag Atlas ELF32 fixture bytes"
        for name in release.FLAG_HELP:
            latest_files[name] = ("Flag Atlas help: " + name + "\n").encode()
        digest = release.party.support.digest
        self.journal = {
            "baseline": {name: digest(("older:" + name).encode()) for name in release.previous.TARGETS},
            "candidate": {name: digest(old_files[name]) for name in release.previous.TARGETS},
            "candidate_source_inputs": release.sources.source_hashes(self.original), "rooms": {},
            **{flag: True for flag in release.JOURNAL_FEATURES},
        }
        for name in ("src_3.00/" + release.previous.INCLUDE, "help/help.250"):
            self.journal["baseline"][name] = None
        self.bonus = {
            "baseline": {name: digest(old_files[name]) for name in release.BONUS_TARGETS},
            "candidate": {name: digest(current_files[name]) for name in release.BONUS_TARGETS},
            "candidate_source_inputs": release.sources.source_hashes(self.successor), "rooms": {},
            "staff_events": True, "bonus_banners": True,
        }
        self.flags = {
            "baseline": {name: digest(current_files[name]) for name in release.FLAG_TARGETS},
            "candidate": {name: digest(latest_files[name]) for name in release.FLAG_TARGETS},
            "candidate_source_inputs": release.sources.source_hashes(self.latest), "rooms": {},
            "staff_events": True, "flag_atlas": True,
        }
        self.journal_raw, self.bonus_raw = manifest_bytes(self.journal), manifest_bytes(self.bonus)
        self.flags_raw = manifest_bytes(self.flags)
        self.journal_path, self.bonus_path = self.root / "journal.json", self.root / "bonus.json"
        self.journal_path.write_bytes(self.journal_raw)
        self.bonus_path.write_bytes(self.bonus_raw)
        self.flags_path = self.root / "flags.json"
        self.flags_path.write_bytes(self.flags_raw)
        self.pins = ExitStack()
        self.addCleanup(self.pins.close)
        for module in (release, replay.stage):
            for key, value in {
                "JOURNAL_MANIFEST": digest(self.journal_raw), "BONUS_MANIFEST": digest(self.bonus_raw),
                "BASELINE": digest(self.flags_raw),
                "JOURNAL_BINARY": digest(old_files[release.BINARY]),
                "BONUS_BINARY": digest(current_files[release.BINARY]),
                "BASELINE_BINARY": digest(latest_files[release.BINARY]),
            }.items():
                self.pins.enter_context(patch.object(module, key, value))
        self.predecessor = release.load_predecessor(self.flags_path, self.journal_path, self.bonus_path)
        for name, data in latest_files.items():
            path = self.world / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    def reviewed_mutation(self, journal=None, bonus=None, flags=None):
        """Repin fixture bytes to exercise semantic chain checks after hashing."""
        journal_raw = manifest_bytes(self.journal if journal is None else journal)
        bonus_raw = manifest_bytes(self.bonus if bonus is None else bonus)
        flags_raw = manifest_bytes(self.flags if flags is None else flags)
        with patch.object(release, "JOURNAL_MANIFEST", release.party.support.digest(journal_raw)), \
                patch.object(release, "BONUS_MANIFEST", release.party.support.digest(bonus_raw)), \
                patch.object(release, "BASELINE", release.party.support.digest(flags_raw)):
            return release.VerifiedPredecessor(journal_raw, bonus_raw, flags_raw).bindings()


class BaselineAndTransformTests(ChainCase):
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
        bindings = self.predecessor.bindings()
        self.assertEqual(bindings["candidate_source_inputs"], self.flags["candidate_source_inputs"])
        self.assertTrue(bindings["features"]["quest_journal"])
        self.assertTrue(bindings["features"]["bonus_banners"])
        self.assertTrue(bindings["features"]["flag_atlas"])
        self.assertNotIn("quest_journal", json.loads(self.predecessor.bonus_raw))
        self.assertNotIn("replay_world", json.loads(self.predecessor.bonus_raw))
        self.assertNotIn("quest_journal", json.loads(self.predecessor.flags_raw))
        self.assertNotIn("bonus_banners", json.loads(self.predecessor.flags_raw))
        self.assertNotIn("replay_world", json.loads(self.predecessor.flags_raw))
        for path in (self.journal_path, self.bonus_path, self.flags_path):
            raw = path.read_bytes()
            path.write_bytes(raw + b" ")
            with self.assertRaisesRegex(RuntimeError, "exact reviewed"):
                release.load_predecessor(self.flags_path, self.journal_path, self.bonus_path)
            path.write_bytes(raw)
        for arguments in ((self.flags_path,), (self.flags_path, self.journal_path)):
            with self.assertRaisesRegex(RuntimeError, "all three exact reviewed"):
                release.load_predecessor(*arguments)
        with self.assertRaisesRegex(RuntimeError, "exact reviewed"):
            release.load_predecessor(self.journal_path, self.bonus_path, self.flags_path)

    def test_chain_preserves_unmodified_bindings_and_adds_only_reviewed_successors(self):
        bindings = self.predecessor.bindings()
        self.assertEqual(bindings["candidate"], {**self.journal["candidate"],
                         **self.bonus["candidate_source_inputs"], **self.bonus["candidate"],
                         **self.flags["candidate_source_inputs"], **self.flags["candidate"]})
        self.assertEqual(set(bindings["replay_world"]), release.HELP)
        for path in release.previous.TARGETS - release.BONUS_TARGETS - release.FLAG_TARGETS:
            self.assertEqual(bindings["candidate"][path], self.journal["candidate"][path])
        for path in release.BONUS_HELP:
            self.assertEqual(bindings["replay_world"][path], self.flags["candidate"][path])
        for path in release.BONUS_SOURCES - release.FLAG_SOURCES:
            self.assertEqual(bindings["candidate_source_inputs"][path], self.bonus["candidate"][path])

    def test_bonus_baseline_binary_and_source_links_must_match_journal(self):
        for group, path in (("baseline", release.BINARY), ("candidate", release.BINARY),
                            ("baseline", "src_3.00/global.c"), ("candidate", "src_3.00/update.c")):
            changed = copy.deepcopy(self.bonus)
            changed[group][path] = "0" * 64
            with self.subTest(group=group, path=path), self.assertRaises(RuntimeError):
                self.reviewed_mutation(bonus=changed)

    def test_source_inventory_changes_outside_the_exact_five_paths_are_rejected(self):
        for operation in ("add", "remove", "private-change", "omit-bonus-change"):
            changed = copy.deepcopy(self.bonus)
            inputs = changed["candidate_source_inputs"]
            if operation == "add":
                inputs["src_3.00/unreviewed.inc"] = "a" * 64
            elif operation == "remove":
                del inputs["src_3.00/private_progression.c"]
            elif operation == "private-change":
                inputs["src_3.00/private_progression.c"] = "a" * 64
            else:
                inputs["src_3.00/update.c"] = self.journal["candidate_source_inputs"]["src_3.00/update.c"]
            with self.subTest(operation=operation), self.assertRaisesRegex(RuntimeError, "exactly the five"):
                self.reviewed_mutation(bonus=changed)

    def test_narrow_bonus_proof_cannot_be_filled_with_fabricated_journal_flags(self):
        for field, value in (("quest_journal", True), ("replay_world", {}),
                             ("bonus_banners", False), ("rooms", {"rooms/r00001": "a" * 64})):
            changed = copy.deepcopy(self.bonus)
            changed[field] = value
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError, "predecessor proofs"):
                self.reviewed_mutation(bonus=changed)
        changed = copy.deepcopy(self.journal)
        changed["quest_journal"] = False
        with self.assertRaisesRegex(RuntimeError, "predecessor proofs"):
            self.reviewed_mutation(journal=changed)

    def test_missing_bonus_help_and_inconsistent_journal_source_targets_are_rejected(self):
        changed = copy.deepcopy(self.bonus)
        del changed["candidate"]["help/help.94"]
        with self.assertRaises(RuntimeError):
            self.reviewed_mutation(bonus=changed)
        changed = copy.deepcopy(self.journal)
        changed["candidate"]["src_3.00/hollowdeep.c"] = "a" * 64
        with self.assertRaisesRegex(RuntimeError, "target bindings disagree"):
            self.reviewed_mutation(journal=changed)

    def test_flags_baseline_links_must_follow_bonus_sources_help_and_binary(self):
        for group, path in (("baseline", release.BINARY), ("candidate", release.BINARY),
                            ("baseline", "src_3.00/command7.c"), ("candidate", "src_3.00/global.c"),
                            ("baseline", "help/help.94"), ("baseline", "help/help.95")):
            changed = copy.deepcopy(self.flags)
            changed[group][path] = "0" * 64
            with self.subTest(group=group, path=path), self.assertRaises(RuntimeError):
                self.reviewed_mutation(flags=changed)

    def test_flag_source_inventory_requires_exact_four_changes_without_new_paths(self):
        for operation in ("add", "remove", "private-change", "omit-flag-change", "revert-bonus-only-change"):
            changed = copy.deepcopy(self.flags)
            inputs = changed["candidate_source_inputs"]
            if operation == "add":
                inputs["src_3.00/hd_flags.h"] = "a" * 64
            elif operation == "remove":
                del inputs["src_3.00/private_progression.c"]
            elif operation == "private-change":
                inputs["src_3.00/private_progression.c"] = "a" * 64
            elif operation == "omit-flag-change":
                inputs["src_3.00/command7.c"] = self.bonus["candidate_source_inputs"]["src_3.00/command7.c"]
            else:
                inputs["src_3.00/update.c"] = self.journal["candidate_source_inputs"]["src_3.00/update.c"]
            with self.subTest(operation=operation), self.assertRaisesRegex(RuntimeError, "exactly the four"):
                self.reviewed_mutation(flags=changed)

    def test_narrow_flag_proof_cannot_invent_inherited_features_or_omit_targets(self):
        for field, value in (("quest_journal", True), ("bonus_banners", True), ("replay_world", {}),
                             ("flag_atlas", False), ("staff_events", False),
                             ("rooms", {"rooms/r00001": "a" * 64})):
            changed = copy.deepcopy(self.flags)
            changed[field] = value
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError, "Flag Atlas predecessor proof"):
                self.reviewed_mutation(flags=changed)
        for group in ("baseline", "candidate"):
            for path in release.FLAG_TARGETS:
                changed = copy.deepcopy(self.flags)
                del changed[group][path]
                with self.subTest(group=group, path=path), self.assertRaises(RuntimeError):
                    self.reviewed_mutation(flags=changed)

    def test_all_original_raw_proofs_remain_bound_after_initial_verification(self):
        for attribute in ("journal_raw", "bonus_raw", "flags_raw"):
            raw = getattr(self.predecessor, attribute)
            setattr(self.predecessor, attribute, raw + b" ")
            with self.subTest(attribute=attribute), self.assertRaisesRegex(RuntimeError, "exact reviewed"):
                self.predecessor.bindings()
            setattr(self.predecessor, attribute, raw)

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
        self.assertTrue(release.BONUS_HELP <= release.HELP)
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


class WorldTests(ChainCase):
    def test_stage_embeds_all_original_proofs_and_preserves_bonus_and_flags(self):
        output = self.root / "staged"

        def built(*arguments, **options):
            (output / release.BINARY).write_bytes(b"synthetic rebuilt candidate")

        with patch.object(release.previous.previous, "verify_catalog"), \
                patch.object(release.subprocess, "run", side_effect=built) as build, \
                patch.object(release, "validate_binary") as binary, patch("builtins.print"):
            release.stage(self.world, output, self.predecessor)
        build.assert_called_once()
        binary.assert_called_once_with(output / release.BINARY, self.world / release.BINARY)
        manifest = json.loads((output / "manifest.json").read_text())
        self.assertEqual(manifest["predecessor_chain"], release.chain_identity())
        self.assertEqual(manifest["baseline"][release.BINARY], release.BASELINE_BINARY)
        self.assertEqual((output / release.PROVENANCE["quest_journal"]).read_bytes(), self.journal_raw)
        self.assertEqual((output / release.PROVENANCE["bonus_banners"]).read_bytes(), self.bonus_raw)
        self.assertEqual((output / release.PROVENANCE["flag_atlas"]).read_bytes(), self.flags_raw)
        for name in release.BONUS_SOURCES | release.BONUS_HELP | release.FLAG_SOURCES:
            self.assertEqual((output / name).read_bytes(), (self.world / name).read_bytes())
        release.verify_candidate(output, manifest)

    def test_complete_source_and_predecessor_fingerprints_are_required(self):
        with patch.object(release.previous.previous, "verify_catalog") as catalog:
            self.assertEqual(release.verify_world(self.world, self.predecessor), self.latest)
            catalog.assert_called_once_with(self.world)
            with self.assertRaisesRegex(RuntimeError, "predecessor"):
                release.verify_world(self.world, {"quest_journal": True, **self.predecessor.bindings()})
            (self.world / "src_3.00/private_new.inc").write_bytes(b"unreviewed private addition")
            with self.assertRaisesRegex(RuntimeError, "differ"):
                release.verify_world(self.world, self.predecessor)
            (self.world / "src_3.00/private_new.inc").unlink()
            for name in (release.GUIDE, "help/help.250", "help/help.94", "src_3.00/global.c", release.BINARY):
                path = self.world / name
                before = path.read_bytes()
                path.write_bytes(before + b"unreviewed change")
                with self.subTest(path=name), self.assertRaisesRegex(RuntimeError, "differ"):
                    release.verify_world(self.world, self.predecessor)
                path.write_bytes(before)


class ReceiptTests(ChainCase):
    def setUp(self):
        super().setUp()
        self.candidate = self.root / "candidate"
        shutil.copytree(self.world, self.candidate)
        source = self.candidate / "src_3.00"
        (source / release.SOURCE).write_bytes((ROOT / "engine/extensions" / release.SOURCE).read_bytes())
        (self.candidate / release.BINARY).write_bytes(b"candidate native executable")
        (self.candidate / release.GUIDE).write_bytes((ROOT / "engine/extensions/help.249").read_bytes())
        (self.candidate / "predecessors").mkdir()
        (self.candidate / release.PROVENANCE["quest_journal"]).write_bytes(self.journal_raw)
        (self.candidate / release.PROVENANCE["bonus_banners"]).write_bytes(self.bonus_raw)
        (self.candidate / release.PROVENANCE["flag_atlas"]).write_bytes(self.flags_raw)
        self.manifest = {
            "hunter_services": True, **self.predecessor.bindings()["features"],
            "predecessor_manifest": release.BASELINE, "predecessor_chain": release.chain_identity(),
            "baseline": release.fingerprint(self.world),
            "candidate": release.fingerprint(self.candidate),
            "candidate_source_inputs": release.sources.source_hashes(release.sources.snapshot_source(self.candidate)),
            "replay_world": release.replay_world(self.candidate),
        }
        self.receipt = self.root / "replay.json"
        self.data = {"status": "passed", "binary": self.manifest["candidate"][release.BINARY],
                     "checks": sorted(release.CHECKS)}
        self.write_manifest()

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
        self.assertEqual(activate.call_args.kwargs["baseline_binary"], release.BASELINE_BINARY)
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
        for name in (release.BINARY, "src_3.00/private_progression.c", "src_3.00/hollowdeep_bonus.c",
                     release.GUIDE, "help/help.250", "help/help.94", *release.PROVENANCE.values()):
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

    def test_candidate_cannot_rebind_preserved_successor_bytes_to_forged_hashes(self):
        for name, group in (("src_3.00/update.c", "candidate_source_inputs"),
                            ("src_3.00/command7.c", "candidate_source_inputs"),
                            ("help/help.94", "replay_world")):
            original = copy.deepcopy(self.manifest)
            path = self.candidate / name
            before = path.read_bytes()
            path.write_bytes(before + b"forged successor change")
            self.manifest[group][name] = release.party.support.digest(path.read_bytes())
            self.write_manifest()
            with self.subTest(path=name), self.assertRaisesRegex(RuntimeError, "exact manifest"):
                self.attempt()
            path.write_bytes(before)
            self.manifest = original
            self.write_manifest()

    def test_manifest_cannot_change_predecessor_or_activation_inventory(self):
        original = copy.deepcopy(self.manifest)
        for field, value in (
            ("predecessor_manifest", "c" * 64), ("quest_journal", False), ("hunter_services", False),
            ("predecessor_chain", {"bonus_banners": release.BASELINE}), ("bonus_banners", False),
            ("predecessor_chain", {"quest_journal": release.JOURNAL_MANIFEST,
                                   "bonus_banners": release.BONUS_MANIFEST}), ("flag_atlas", False),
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
            source = root / "reviewed-flags-engine"
            source.write_bytes(b"reviewed synthetic predecessor")
            output = root / "output"
            output.mkdir()
            manifest = {"baseline": {replay.stage.BINARY: "0" * 64}}
            with self.assertRaisesRegex(RuntimeError, "approved Flag Atlas predecessor"):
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
