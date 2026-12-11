#!/usr/bin/env python3
"""Test the reader replay's trust boundaries without native or production data."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("tested_home_compatibility_replay",
                                            ROOT / "deploy/replay-home-compatibility.py")
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)


class HomeCompatibilityReplayTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="home-replay-boundary-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.output = self.root / "output"
        self.output.mkdir()
        self.candidate = self.root / "candidate"
        self.candidate.mkdir()
        self.stage = SimpleNamespace(BINARY="src_3.00/frp.new", party=SimpleNamespace(FLAGS=("NATIVE", "ATOMIC")))
        self.runner = replay.Replay({}, self.output)
        self.config = {key: format(index + 1, "x") * (40 if key == "source_commit" else 64)
                       for index, key in enumerate(replay.PROVENANCE)}
        self.config["host_namespaces"] = {key: "host-" + key for key in ("net", "mnt", "pid")}

    def snapshot(self):
        return {"name": replay.CHARACTER, "version": 3, "level": 60, "class": 5, "race": 1,
                "remorts": 0, "blocked": 0, "gold": 345678, "experience": 123456, "room": 128,
                "quests": "a5" * 16, "spells": "01" * 16, "inventory": ["1234"], "inventory_nodes": 1,
                "roster": "abcd", "home": "abcd1234", "quest_receipt": 1, "second_receipt": 0,
                "home_summary": {"plot": 1, "revision": 7, "guests": 2, "slots": 2, "nodes": 3},
                "claims": 2, "receipts": {replay.LIFE_ID: "0" * 64, "1" * 32: "8" * 64}}

    def receipt(self):
        checks = [{"name": name, "label": name, "passed": True} for name in sorted(replay.REQUIRED_CHECKS)]
        return {**{key: self.config[key] for key in replay.PROVENANCE}, "format": replay.FORMAT,
                "status": "passed", "checks": checks, "passed": len(checks), "failed": 0,
                "isolation": {"chroot": True, "uid": 65534, "gid": 65534,
                              "namespaces": {key: "fresh-" + key for key in ("net", "mnt", "pid")}}}

    def candidate_files(self):
        binary = self.candidate / self.stage.BINARY
        binary.parent.mkdir()
        binary.write_bytes(b"unchanged exact candidate")
        fixture = self.root / "fixture"
        fixture.write_bytes(b"separate standalone fixture")
        for directory in ("player", "rooms", "help", "hollowdeep-data"):
            (self.candidate / directory).mkdir()
            (self.candidate / directory / "unreviewed").write_bytes(b"never copy")
        return fixture

    def test_rootfs_does_not_copy_any_existing_world_or_character_data(self):
        fixture = self.candidate_files()
        previous = os.umask(0o077)
        try:
            with patch.object(replay.isolation, "runtime_libraries", return_value=[]), \
                    patch.object(replay.os, "chown"), patch.object(replay.isolation, "create_random_device") as entropy:
                rootfs = replay.prepare_rootfs(self.candidate, fixture, self.output, self.stage)
        finally:
            os.umask(previous)
        self.assertEqual((rootfs / "bin/hollowdeep").read_bytes(), (self.candidate / self.stage.BINARY).read_bytes())
        for directory in ("player", "rooms", "help", "hollowdeep-data"):
            self.assertEqual(list((rootfs / directory).iterdir()), [])
        for directory in ("", "bin", "etc", "var", "var/lib", "var/lib/hollowdeep"):
            self.assertEqual((rootfs / directory).stat().st_mode & 0o777, 0o755)
        marker = rootfs / ".home-compatibility-replay"
        self.assertEqual(marker.read_bytes(), replay.SIGNATURE)
        self.assertEqual(marker.stat().st_mode & 0o777, 0o444)
        entropy.assert_called_once_with(rootfs)

    def test_candidate_symlink_is_rejected_before_runtime_setup(self):
        fixture = self.candidate_files()
        binary = self.candidate / self.stage.BINARY
        binary.unlink()
        binary.symlink_to(fixture)
        with patch.object(replay.isolation, "runtime_libraries", return_value=[]) as libraries, \
                patch.object(replay.isolation, "create_random_device") as entropy, self.assertRaises(RuntimeError):
            replay.prepare_rootfs(self.candidate, fixture, self.output, self.stage)
        libraries.assert_not_called()
        entropy.assert_not_called()

    def test_separate_fixture_keeps_native_main_and_uses_all_candidate_flags(self):
        source = self.candidate / "src_3.00"
        source.mkdir()
        (source / "main.o").write_bytes(b"unchanged native main")

        def build(arguments, **kwargs):
            self.assertTrue(all(flag + "=1" in arguments for flag in self.stage.party.FLAGS))
            self.assertEqual(arguments[0], "make")
            header = bytearray(20)
            header[:7] = b"\x7fELF\x01\x01\x01"
            header[18:20] = b"\x03\x00"
            (self.output / "home-compatibility-fixture").write_bytes(header)
            return subprocess.CompletedProcess(arguments, 0)

        with patch.object(replay.subprocess, "run", side_effect=build):
            replay.build_fixture(self.candidate, self.output, self.stage)
        self.assertEqual((source / "main.o").read_bytes(), b"unchanged native main")
        recipe = (self.output / "fixture.mk").read_text()
        self.assertIn("--redefine-sym main=hd_home_compat_original_main main.o", recipe)
        self.assertIn("$(filter-out main.o,$(OBJECTS))", recipe)
        self.assertNotIn("-o frp.new", recipe)

    def test_mutations_are_rejected_with_a_live_server_or_client(self):
        for process, client in ((SimpleNamespace(poll=lambda: None), None), (None, object())):
            self.runner.process, self.runner.client = process, client
            for operation in ("seed", "receipt"):
                with self.subTest(operation=operation), patch.object(replay.subprocess, "run") as call, \
                        self.assertRaises(RuntimeError):
                    self.runner.fixture(operation)
                call.assert_not_called()

    def test_mutation_marker_is_exclusive_protected_and_removed_after_failure(self):
        self.runner.rootfs.mkdir()
        marker = self.runner.rootfs / replay.MUTATION_MARKER
        with patch.object(replay.os, "fchown") as owner:
            with self.runner.mutation_window():
                self.assertEqual(marker.read_bytes(), replay.MUTATION_SIGNATURE)
                self.assertEqual(marker.stat().st_mode & 0o777, 0o444)
                with self.assertRaises(FileExistsError):
                    with self.runner.mutation_window():
                        self.fail("Nested mutation admitted")
            self.assertEqual(owner.call_args.args[1:], (0, 0))
            self.assertFalse(marker.exists())
            with self.assertRaisesRegex(RuntimeError, "synthetic failure"):
                with self.runner.mutation_window():
                    raise RuntimeError("synthetic failure")
            self.assertFalse(marker.exists())

    def test_fixture_rejects_arbitrary_names_paths_and_mutations(self):
        for operation, name in (("inspect", "Someone"), ("inspect", "../Homecompat"),
                                ("inspect", None), ("seed", replay.CHARACTER),
                                ("receipt", replay.CHARACTER), ("grant", None)):
            with self.subTest(operation=operation, name=name), patch.object(replay.subprocess, "run") as call, \
                    self.assertRaises(RuntimeError):
                self.runner.fixture(operation, name)
            call.assert_not_called()
        for name in replay.CHARACTERS:
            with patch.object(replay.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "{}", "")) as call:
                self.assertEqual(self.runner.fixture("inspect", name), {})
            self.assertEqual(call.call_args.args[0], ["/bin/compatibility-fixture", "inspect", name])
            self.assertEqual(call.call_args.kwargs["input"], "")

    def test_fixture_error_never_exposes_synthetic_password_or_leaves_mutation_open(self):
        self.runner.rootfs.mkdir()
        result = subprocess.CompletedProcess([], 2, "", "Failed using " + self.runner.password)
        with patch.object(replay.os, "fchown"), patch.object(replay.subprocess, "run", return_value=result), \
                self.assertRaises(RuntimeError) as caught:
            self.runner.fixture("seed")
        self.assertNotIn(self.runner.password, str(caught.exception))
        self.assertIn("[redacted]", str(caught.exception))
        self.assertFalse((self.runner.rootfs / replay.MUTATION_MARKER).exists())

    def test_start_rejects_regular_and_dangling_mutation_markers(self):
        self.runner.rootfs.mkdir()
        marker = self.runner.rootfs / replay.MUTATION_MARKER
        for symlink in (False, True):
            marker.symlink_to(self.root / "missing") if symlink else marker.write_bytes(b"open")
            with patch.object(replay.subprocess, "Popen") as start, self.assertRaises(RuntimeError):
                self.runner.start()
            start.assert_not_called()
            marker.unlink()

    def test_token_requires_one_complete_exact_line(self):
        token = "ab" * 16
        self.assertEqual(replay.confirmation_token("Preview\nTo confirm: remort confirm " + token + "\n"), token)
        for text in ("", "To confirm: remort confirm " + token[:-1],
                     "To confirm: remort confirm " + token + "a", "To confirm: remort confirm " + token.upper(),
                     "prefix To confirm: remort confirm " + token, "To confirm: remort confirm " + token + " extra",
                     ("To confirm: remort confirm " + token + "\n") * 2):
            with self.subTest(text=text), self.assertRaises(RuntimeError):
                replay.confirmation_token(text)

    def test_success_requires_actual_eof_with_server_still_running(self):
        client = Mock()
        client.connection.recv.side_effect = [b"Goodbye.\n", b""]
        self.runner.client = client
        self.runner.process = SimpleNamespace(poll=lambda: None)
        with patch.object(self.runner, "barrier") as barrier:
            self.runner.confirm("ab" * 16)
        client.read_until.assert_called_once_with(replay.SUCCESS, label="confirmed remort and reconnect notice")
        client.close.assert_called_once()
        barrier.assert_called_once()
        self.assertIsNone(self.runner.client)
        self.runner.client = Mock()
        with patch.object(replay.time, "monotonic", side_effect=[10, 23]), \
                patch.object(self.runner, "barrier") as barrier, self.assertRaises(RuntimeError):
            self.runner.confirm("ab" * 16)
        barrier.assert_not_called()
        self.assertIsNotNone(self.runner.client)

    def test_native_security_wait_is_bounded_and_requires_a_real_token(self):
        token = "cd" * 16
        with patch.object(self.runner, "command", side_effect=["Remort approval is pending.",
                "To confirm: remort confirm " + token + "\n"]), patch.object(replay.time, "sleep") as pause:
            self.assertEqual(self.runner.wait_preview(), token)
        pause.assert_called_once_with(1)
        with patch.object(self.runner, "command", return_value="Remort blocked."), \
                patch.object(replay.time, "monotonic", side_effect=[1, 37]), \
                patch.object(replay.time, "sleep") as pause, self.assertRaises(RuntimeError):
            self.runner.wait_preview()
        pause.assert_not_called()

    def test_retention_rejects_missing_or_changed_home_roster_assets_and_receipts(self):
        before = self.snapshot()
        self.assertTrue(replay.same_character(before, copy.deepcopy(before)))
        for field, value in (("home", ""), ("roster", ""), ("inventory", []), ("inventory_nodes", 0),
                             ("gold", 345679), ("quests", "00" * 16), ("spells", "00" * 16),
                             ("remorts", 1), ("blocked", 1), ("version", 2), ("quest_receipt", 0),
                             ("home_summary", None), ("claims", 0), ("receipts", {})):
            with self.subTest(field=field):
                self.assertFalse(replay.same_character(before, {**before, field: value}))
        for field in before:
            after = copy.deepcopy(before)
            del after[field]
            with self.subTest(missing=field):
                self.assertFalse(replay.same_character(before, after))

    def test_only_known_breath_migration_or_explicit_claim_may_add_a_receipt(self):
        before = self.snapshot()
        after = copy.deepcopy(before)
        after["claims"] += 1
        after["receipts"][replay.BREATH_ID] = "1" * 64
        self.assertTrue(replay.same_character(before, after))
        after["receipts"] = {**before["receipts"], "9" * 32: "1" * 64}
        self.assertFalse(replay.same_character(before, after))
        after["receipts"] = {**before["receipts"], replay.SECOND_ID: "7" * 64}
        after["second_receipt"] = 1
        self.assertFalse(replay.same_character(before, after))
        self.assertTrue(replay.same_character(before, after, receipt_added=replay.SECOND_ID))
        after["receipts"][replay.LIFE_ID] = "1" * 64
        self.assertFalse(replay.same_character(before, after, receipt_added=replay.SECOND_ID))

    def test_remort_changes_only_life_counter_among_existing_sections(self):
        before = self.snapshot()
        after = copy.deepcopy(before)
        after.update(level=1, experience=0, room=1, remorts=1, spells="00" * 16, **{"class": 9})
        after["receipts"][replay.LIFE_ID] = "0" * 63 + "1"
        self.assertTrue(replay.remort_retained(before, after))
        for field, value in (("home", ""), ("roster", ""), ("inventory", []), ("claims", 3), ("gold", 0)):
            self.assertFalse(replay.remort_retained(before, {**after, field: value}))
        for suffix in ("00000000", "00000002", "ffffffff"):
            changed = copy.deepcopy(after)
            changed["receipts"][replay.LIFE_ID] = "0" * 56 + suffix
            self.assertFalse(replay.remort_retained(before, changed))
        changed = copy.deepcopy(after)
        changed["receipts"]["1" * 32] = "7" * 64
        self.assertFalse(replay.remort_retained(before, changed))

    def test_receipt_requires_every_phase_unique_passes_and_exact_provenance(self):
        receipt = self.receipt()
        replay.validate_receipt(receipt, self.config)
        for missing in replay.REQUIRED_CHECKS:
            checks = [check for check in receipt["checks"] if check["name"] != missing]
            with self.subTest(missing=missing), self.assertRaises(RuntimeError):
                replay.validate_receipt({**receipt, "checks": checks, "passed": len(checks)}, self.config)
        changes = [{"format": "other"}, {"status": "failed"}, {"failed": 1}, {"passed": 1},
                   {"checks": []}, {"checks": [{"name": "fake", "passed": True}]},
                   {"checks": receipt["checks"] * 2, "passed": len(receipt["checks"]) * 2}]
        changes.extend({key: "0" * len(self.config[key])} for key in replay.PROVENANCE)
        for change in changes:
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                replay.validate_receipt({**receipt, **change}, self.config)

    def test_receipt_and_worker_require_unprivileged_chroot_and_fresh_namespaces(self):
        receipt = self.receipt()
        for field, value in (("chroot", False), ("uid", 0), ("gid", 0), ("namespaces", {}),
                             ("namespaces", self.config["host_namespaces"]),
                             ("namespaces", {key: "" for key in ("net", "mnt", "pid")})):
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                replay.validate_receipt({**receipt, "isolation": {**receipt["isolation"], field: value}}, self.config)
        config = self.output / "config.json"
        config.write_text(json.dumps(self.config))
        fresh = {key: "private-" + key for key in ("net", "mnt", "pid")}
        cases = [(1000, 1, fresh), (0, 1000, fresh)]
        cases.extend((0, 1, {**fresh, key: self.config["host_namespaces"][key]}) for key in fresh)
        for uid, pid, namespaces in cases:
            with self.subTest(uid=uid, pid=pid), patch.object(replay.os, "geteuid", return_value=uid), \
                    patch.object(replay.os, "getpid", return_value=pid), \
                    patch.object(replay, "namespaces", return_value=namespaces), \
                    patch.object(replay.subprocess, "run") as command, \
                    patch.object(replay, "Replay") as runner, self.assertRaises(RuntimeError):
                replay.worker(config)
            command.assert_not_called()
            runner.assert_not_called()

    def test_preparation_timeout_kills_the_namespace_process_group(self):
        self.stage.tested_manifest = Mock(return_value={"candidate": {self.stage.BINARY: "1" * 64},
                                                       "source_commit": "2" * 40})
        process = Mock(pid=12345)
        process.wait.side_effect = [subprocess.TimeoutExpired("unshare", 300), 0]
        target = self.output / "fresh"
        with patch.object(replay.os, "geteuid", return_value=0), patch.object(replay.os, "umask"), \
                patch.object(replay, "stage_adapter", return_value=self.stage), \
                patch.object(replay, "build_fixture"), patch.object(replay, "prepare_rootfs"), \
                patch.object(replay, "source_inputs", return_value=()), \
                patch.object(replay.isolation, "safe_output", return_value=target), \
                patch.object(replay.subprocess, "Popen", return_value=process) as launch, \
                patch.object(replay.os, "killpg") as kill, self.assertRaisesRegex(RuntimeError, "bounded runtime"):
            replay.run(self.candidate, "3" * 64, target)
        self.assertTrue(launch.call_args.kwargs["start_new_session"])
        self.assertIn("--kill-child=KILL", launch.call_args.args[0])
        kill.assert_called_once_with(12345, signal.SIGKILL)
        self.assertEqual([call.kwargs for call in process.wait.call_args_list], [{"timeout": 300}, {"timeout": 5}])


if __name__ == "__main__":
    unittest.main()
