#!/usr/bin/env python3
"""Exercise class-progression release boundaries without touching a game host."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("class_progression_release", ROOT / "deploy/stage-class-progression.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def original_study():
    # Read the checksum-pinned original distribution already included in the
    # project. No extraction, network access or live/source-file mutation.
    with tarfile.open(ROOT / "private/workshop-files/hollowdeep-server-kit.tar.gz") as kit:
        archive = kit.extractfile("hollowdeep-server-kit/Mordor_3.00.tar.gz").read()
    if release.digest(archive) != "05fa24e9d475636bb77020e00a3c2b77a21516af63eef7baf6779ffc1f75e0c0":
        raise AssertionError("The bundled original engine archive changed.")
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as original:
        magic = original.extractfile("src_3.00/magic1.c").read()
    start = magic.index(release.STUDY_START)
    return magic[start:start + release.STUDY_LENGTH]


def elf32(label):
    header = bytearray(32)
    header[:7] = b"\x7fELF\x01\x01\x01"
    header[16:18] = b"\x02\x00"
    header[18:20] = b"\x03\x00"
    return bytes(header) + label


GUIDANCE_PATCH = b'''diff --git a/engine/extensions/hollowdeep.c b/engine/extensions/hollowdeep.c
--- a/engine/extensions/hollowdeep.c
+++ b/engine/extensions/hollowdeep.c
@@ -1,3 +1,3 @@
 /* class guidance */
-int guidance = 0;
+int guidance = 1;
 /* end guidance */
'''


class ClassProgressionReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.study = original_study()

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="class-release-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.world = self.root / "world"
        self.output = self.root / "candidate"
        self.source = self.world / "src_3.00"
        self.source.mkdir(parents=True)
        self.magic = b'#include "mextern.h"\n\n' + self.study + b"int keep_other_magic(void) { return 7; }\n"
        files = {
            "magic1.c": self.magic,
            "hollowdeep.c": (b"/* live remort implementation */\nint remort_guard = 1;\n"
                            b"/* class guidance */\nint guidance = 0;\n/* end guidance */\n"),
            "global.c": (b'{ "study", 39, study },\n{ "learn", 39, study },\n'
                         b'{ "train", 46, train },\n{ "hclass", 85, hclass },\n'
                         b'{ "spells", 91, spells },\n{ "spell", 91, spells },\n'),
            "Makefile": b"OBJECTS = magic1.o hollowdeep.o\n\nfrp.new: $(OBJECTS)\n\t$(CC) -o $@ $(OBJECTS)\n",
            "preserved_live.h": b"/* live-only extension header */\n",
            "hd_player_store.h": b"/* verified live transactional store API */\n",
            "frp.new": elf32(b"synthetic-baseline"),
        }
        for name, data in files.items():
            (self.source / name).write_bytes(data)
        (self.world / "help").mkdir()
        for name in release.HELP_NAMES:
            (self.world / "help" / name).write_text("Existing help\n")
        self.baseline = release.digest(files["frp.new"])
        self.reviewed = {name: ("reviewed " + name + "\n").encode()
                         for name in (*release.NEW_MODULES, *release.HELP_NAMES)}
        self.build_calls = []
        self.real_run = subprocess.run

    @contextlib.contextmanager
    def staged_environment(self, build_effect=None, guidance=GUIDANCE_PATCH):
        def run(arguments, **kwargs):
            if arguments[0] == "make":
                self.build_calls.append(arguments)
                (self.output / release.BINARY).write_bytes(elf32(b"synthetic-candidate"))
                if build_effect:
                    build_effect()
                return subprocess.CompletedProcess(arguments, 0)
            return self.real_run(arguments, **kwargs)

        def symbols(path):
            base = {"main", "study", "spells", "hclass", "live_remort"}
            return base | release.ADDED_SYMBOLS if Path(path) == self.output / release.BINARY else base

        with patch.object(release, "BASELINE_BINARY", self.baseline), \
                patch.object(release, "reviewed_inputs", return_value=("b" * 40, guidance, self.reviewed)), \
                patch.object(release.subprocess, "run", side_effect=run), \
                patch.object(release.party, "symbols", side_effect=symbols), \
                patch.object(release, "undefined_symbols", return_value={"hd_store_save_live_player", "print"}), \
                contextlib.redirect_stdout(io.StringIO()):
            yield

    def stage(self):
        return release.stage(self.world, self.output, release.PARENT)

    def manifest_checksum(self):
        return release.digest((self.output / "manifest.json").read_bytes())

    def test_exact_reviewed_study_replacement_preserves_other_magic(self):
        self.assertEqual(len(self.study), 2171)
        self.assertEqual(release.digest(self.study), release.STUDY_SHA256)
        changed = release.patch_study(self.magic)
        self.assertIn(release.STUDY_WRAPPER, changed)
        self.assertIn(b"int keep_other_magic(void) { return 7; }", changed)
        self.assertEqual(changed.count(b'#include "hollowdeep_learning.h"'), 1)
        self.assertNotIn(b"S_SET(ply_ptr, obj_ptr->magicpower-1)", changed)

    def test_changed_duplicate_or_missing_study_is_rejected(self):
        variants = (self.magic.replace(b"Study what?", b"Study this?", 1),
                    self.magic + self.study, self.magic.replace(release.STUDY_START, b"int other()\n", 1))
        for data in variants:
            with self.subTest(variant=len(data)), self.assertRaises(RuntimeError):
                release.patch_study(data)

    def test_stage_preserves_live_extensions_and_builds_only_candidate(self):
        before = {p.name: p.read_bytes() for p in self.source.iterdir()}
        with self.staged_environment():
            manifest = self.stage()
            release.tested_manifest(self.output, self.manifest_checksum())
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.source.iterdir()})
        self.assertEqual(set(manifest["candidate"]), release.TARGETS)
        self.assertEqual(manifest["source_inputs"], release.source_hashes(release.snapshot_source(self.world)))
        changed = (self.output / "src_3.00/hollowdeep.c").read_bytes()
        self.assertIn(b"int remort_guard = 1;", changed)
        self.assertIn(b"int guidance = 1;", changed)
        self.assertEqual((self.output / "src_3.00/global.c").read_bytes(), before["global.c"])
        self.assertEqual((self.output / "src_3.00/preserved_live.h").read_bytes(), before["preserved_live.h"])
        self.assertEqual(len(self.build_calls), 1)
        for flag in release.party.FLAGS:
            self.assertIn(flag + "=1", self.build_calls[0])
        self.assertEqual(self.output.stat().st_mode & 0o777, 0o700)

    def test_wrong_engine_and_existing_module_stop_before_staging(self):
        for mutation in ("engine", "module"):
            with self.subTest(mutation=mutation), self.staged_environment():
                path = self.source / ("frp.new" if mutation == "engine" else release.NEW_MODULES[0])
                previous = path.read_bytes() if path.exists() else None
                path.write_bytes(b"unexpected installation")
                with self.assertRaises(RuntimeError):
                    self.stage()
                self.assertFalse(self.output.exists())
                if previous is None:
                    path.unlink()
                else:
                    path.write_bytes(previous)
        self.assertFalse(self.build_calls)

    def test_changed_aliases_and_symlink_source_are_rejected(self):
        global_c = self.source / "global.c"
        original = global_c.read_bytes()
        with self.staged_environment():
            global_c.write_bytes(original.replace(b'"learn", 39', b'"learn", 49'))
            with self.assertRaises(RuntimeError):
                self.stage()
            global_c.unlink()
            outside = self.root / "outside.c"
            outside.write_bytes(original)
            global_c.symlink_to(outside)
            with self.assertRaises(RuntimeError):
                self.stage()
        self.assertFalse(self.output.exists())

    def test_candidate_destination_must_be_new_and_outside_world(self):
        self.output.mkdir()
        alias = self.root / "alias"
        alias.symlink_to(self.world / "missing")
        for destination in (self.output, self.world, self.world / "candidate", alias):
            with self.subTest(destination=destination), patch.object(release, "reviewed_inputs") as reviewed:
                with self.assertRaises(RuntimeError):
                    release.stage(self.world, destination, release.PARENT)
                reviewed.assert_not_called()

    def test_zero_fuzz_patch_failure_never_changes_live_source(self):
        before = (self.source / "hollowdeep.c").read_bytes()
        broken = GUIDANCE_PATCH.replace(b"int guidance = 0;", b"int nonexistent = 0;")
        with self.staged_environment(guidance=broken), self.assertRaises(subprocess.CalledProcessError):
            self.stage()
        self.assertEqual((self.source / "hollowdeep.c").read_bytes(), before)
        self.assertFalse((self.output / "manifest.json").exists())
        self.assertFalse(self.build_calls)

    def test_live_source_drift_during_build_prevents_manifest(self):
        def change_live_header():
            (self.source / "preserved_live.h").write_bytes(b"concurrent live edit\n")

        with self.staged_environment(build_effect=change_live_header), self.assertRaises(RuntimeError):
            self.stage()
        self.assertFalse((self.output / "manifest.json").exists())

    def test_binary_architecture_fixtures_and_symbol_delta_are_enforced(self):
        candidate = self.root / "binary"
        candidate.write_bytes(elf32(b"candidate"))
        baseline = self.source / "frp.new"
        for added in (set(), {"hd_study"}, release.ADDED_SYMBOLS | {"unexpected_handler"}):
            with self.subTest(added=added), \
                    patch.object(release.party, "symbols", side_effect=lambda p: {"main"} | added
                                 if Path(p) == candidate else {"main"}), self.assertRaises(RuntimeError):
                release.validate_binary(candidate, baseline)
        variants = [b"\x7fELF\x02" + b"x" * 40, elf32(b"x").replace(b"\x03\x00", b"\x3e\x00", 1)]
        variants += [elf32(marker) for marker in release.FORBIDDEN_MARKERS]
        for data in variants:
            candidate.write_bytes(data)
            with self.assertRaises(RuntimeError):
                release.validate_binary(candidate, baseline)

    def test_compiled_learning_must_use_the_native_transactional_store(self):
        for symbols in (set(), {"save_ply"}, {"hd_store_save_live_player", "save_ply"}):
            with self.subTest(symbols=symbols), \
                    patch.object(release, "undefined_symbols", return_value=symbols), self.assertRaises(RuntimeError):
                release.validate_native_learning(self.source)
        with patch.object(release, "undefined_symbols", return_value={"hd_store_save_live_player", "print"}):
            release.validate_native_learning(self.source)

    def test_missing_native_store_header_stops_before_staging(self):
        (self.source / "hd_player_store.h").unlink()
        with self.staged_environment(), self.assertRaises(RuntimeError):
            self.stage()
        self.assertFalse(self.output.exists())

    def test_candidate_or_manifest_tampering_never_delegates_activation(self):
        with self.staged_environment():
            self.stage()
            checksum = self.manifest_checksum()
            with patch.object(release.party, "activate") as activate:
                with self.assertRaises(RuntimeError):
                    release.activate(self.output, "0" * 64, self.root / "helpers")
                path = self.output / "src_3.00/hollowdeep_learning.c"
                path.write_bytes(path.read_bytes() + b"altered")
                with self.assertRaises(RuntimeError):
                    release.activate(self.output, checksum, self.root / "helpers")
                activate.assert_not_called()

    def test_unexpected_manifest_provenance_paths_and_inventories_are_rejected(self):
        with self.staged_environment():
            original = self.stage()
            cases = []
            for field, value in (("parent_commit", "a" * 40), ("format", "other"), ("source_inputs", [])):
                candidate = dict(original)
                candidate[field] = value
                cases.append(candidate)
            candidate = json.loads(json.dumps(original))
            candidate["source_inputs"]["../outside.c"] = "a" * 64
            cases.append(candidate)
            candidate = json.loads(json.dumps(original))
            candidate["candidate"]["rooms/r00001"] = "a" * 64
            cases.append(candidate)
            for candidate in cases:
                (self.output / "manifest.json").write_text(json.dumps(candidate))
                with self.subTest(candidate=candidate["format"]), patch.object(release.party, "activate") as activate:
                    with self.assertRaises(RuntimeError):
                        release.activate(self.output, self.manifest_checksum(), self.root / "helpers")
                    activate.assert_not_called()

    def test_apply_delegates_to_existing_guards_and_rechecks_live_dependencies(self):
        with self.staged_environment():
            self.stage()
            checksum = self.manifest_checksum()
            helpers = self.root / "reviewed-helpers"
            with patch.object(release.party, "activate") as activate:
                release.activate(self.output, checksum, helpers)
                self.assertEqual(activate.call_args.args, (self.output, checksum, helpers))
                arguments = activate.call_args.kwargs
                self.assertEqual(arguments["journal"], "class-progression")
                self.assertEqual(arguments["targets"], release.TARGETS)
                self.assertEqual(arguments["baseline_binary"], self.baseline)
                self.assertIs(arguments["allow_existing_clans"], True)
                arguments["verify_world"](self.world)
                (self.source / "preserved_live.h").write_text("changed\n")
                with self.assertRaises(RuntimeError):
                    arguments["verify_world"](self.world)

    def test_wrong_parent_is_rejected_without_running_git(self):
        for parent in ("main", release.PARENT[:8], "a" * 40, None):
            with patch.object(release, "git") as git, self.assertRaises(RuntimeError):
                release.reviewed_inputs(parent)
            git.assert_not_called()

    def test_dirty_checkout_and_unapproved_extension_changes_are_rejected(self):
        def result(*arguments):
            if arguments[:2] == ("rev-parse", "--verify"):
                return (release.PARENT + "\n").encode()
            if arguments[0] == "status":
                return b" M engine/extensions/hollowdeep.c\n"
            raise AssertionError(arguments)

        with patch.object(release, "git", side_effect=result), self.assertRaises(RuntimeError):
            release.reviewed_inputs(release.PARENT)

        def changed(*arguments):
            if arguments[:2] == ("rev-parse", "--verify"):
                return release.PARENT.encode()
            if arguments == ("rev-parse", "HEAD"):
                return b"b" * 40
            if arguments[0] == "status":
                return b""
            if "--name-only" in arguments:
                return b"engine/extensions/unknown_world_changer.c\n"
            raise AssertionError(arguments)

        with patch.object(release, "git", side_effect=changed), patch.object(release.subprocess, "run"), \
                self.assertRaises(RuntimeError):
            release.reviewed_inputs(release.PARENT)


if __name__ == "__main__":
    unittest.main()
