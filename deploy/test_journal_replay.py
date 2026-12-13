#!/usr/bin/env python3
"""Check journal replay boundaries without launching a server or namespace."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("tested_journal_replay", ROOT / "deploy/replay-journal.py")
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)


class JournalReplayTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="journal-replay-boundary-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.output, self.candidate = self.root / "output", self.root / "candidate"
        self.output.mkdir()
        self.candidate.mkdir()
        self.runner = replay.Replay({}, self.output)
        self.runner.rootfs.mkdir()
        self.data = self.runner.rootfs / "hollowdeep-data"
        self.data.mkdir(mode=0o700)
        (self.runner.rootfs / "player").mkdir()
        for name in replay.home.CHARACTERS:
            (self.runner.rootfs / "player" / name).write_bytes(("synthetic " + name).encode())
        self.marker = self.runner.rootfs / ".home-ownership-replay"
        self.marker.write_bytes(replay.home.SIGNATURE)
        self.marker.chmod(0o444)
        self.sidecar = self.runner.journal_sidecar("kista")
        self.original = b"HOLLOWDEEP 1 1 0 0\n"
        self.sidecar.write_bytes(self.original)
        self.sidecar.chmod(0o600)

    @contextlib.contextmanager
    def native_ownership(self, uid=65534, gid=65534):
        """Exercise all real path/link/mode checks without requiring root."""
        original_fstat, original_stat = os.fstat, Path.stat

        def owner(info, user, group):
            fields = list(info)
            fields[4], fields[5] = user, group
            return os.stat_result(fields)

        def file_info(descriptor):
            return owner(original_fstat(descriptor), uid, gid)

        def path_info(path, *args, **kwargs):
            info = original_stat(path, *args, **kwargs)
            return owner(info, 0, 0) if path == self.marker else info

        with patch.object(replay.os, "fstat", side_effect=file_info), \
                patch.object(Path, "stat", new=path_info), patch.object(replay.os, "fchown"):
            yield

    def candidate_sources(self):
        source = self.candidate / "src_3.00"
        source.mkdir()
        for name in (replay.stage.INCLUDE, *replay.bounty.stage.NEW):
            (source / name).write_bytes((ROOT / "engine/extensions" / name).read_bytes())
        # The private native helpers must not be replaced by the public file.
        (source / "hollowdeep.c").write_bytes(b"private progression and native helpers\n")
        return source

    def test_check_inventory_retains_every_predecessor_gate(self):
        additions = {replay.HUNTERS_CHECK, replay.PERSONAL_CHECK, replay.OBJECTIVES_CHECK, replay.PERSISTENCE_CHECK}
        self.assertEqual(replay.stage.CHECKS, replay.bounty.stage.CHECKS | additions)
        self.assertIs(replay.Replay.run_bounties, replay.bounty.Replay.run_bounties)
        self.assertIs(replay.Replay.run_outfitter, replay.bounty.Replay.run_outfitter)
        self.assertIs(replay.Replay.run_voidrealm, replay.bounty.Replay.run_voidrealm)
        self.assertFalse(self.runner.hunters)
        self.assertTrue(replay.Replay({"hunters": True}, self.output).hunters)
        with contextlib.redirect_stdout(io.StringIO()):
            self.runner.check(replay.PERSONAL_CHECK, True)
        for name in (replay.PERSONAL_CHECK, "unreviewed gate"):
            with self.assertRaises(RuntimeError):
                self.runner.check(name, True)

    def test_preflight_runs_journal_and_all_previous_native_gates(self):
        self.candidate_sources()
        with patch.object(replay.subprocess, "run") as run:
            replay.preflight(self.candidate)
        calls = [call.args[0] for call in run.call_args_list]
        self.assertEqual([Path(call[2]).name for call in calls], [
            "test_journal.py", "test_bounty.py", "test_bounty_store.py", "test-voidwards.py", "test-sheet.py"])
        self.assertTrue(all("--m32" in call for call in calls[:2]))
        self.assertIn("--mirror5", calls[3])
        self.assertTrue(all(call.kwargs.get("check") for call in run.call_args_list))

    def test_preflight_rejects_stale_journal_and_bounty_inputs_before_tests(self):
        source = self.candidate_sources()
        for name in (replay.stage.INCLUDE, *replay.bounty.stage.NEW):
            path = source / name
            original = path.read_bytes()
            path.write_bytes(original + b"stale candidate")
            with self.subTest(source=name), patch.object(replay.subprocess, "run") as run, self.assertRaises(RuntimeError):
                replay.preflight(self.candidate)
            run.assert_not_called()
            path.write_bytes(original)

    def test_journal_reads_detect_creation_and_changes_to_authoritative_files(self):
        client = Mock()
        client.command.return_value = "saved view"
        self.runner.clients[replay.home.GUEST] = client
        before = self.runner.journal_files()
        self.assertEqual(self.runner.journal_reads(replay.home.GUEST, (("journal", "view"),)), {"journal": "saved view"})
        self.assertEqual(before, self.runner.journal_files())
        created = self.data / "homeguest.journal"
        def create_progress(*args, **kwargs):
            created.write_bytes(b"unexpected progress")
            return "saved view"

        client.command.side_effect = create_progress
        with self.assertRaisesRegex(RuntimeError, "changed authoritative"):
            self.runner.journal_reads(replay.home.GUEST, (("journal", "view"),))
        def change_record(*args, **kwargs):
            (self.runner.rootfs / "player" / replay.home.GUEST).write_bytes(b"changed bounty")
            return "saved view"

        client.command.side_effect = change_record
        with self.assertRaisesRegex(RuntimeError, "changed authoritative"):
            self.runner.journal_reads(replay.home.GUEST, (("journal bounty", "view"),))

    def test_wrapped_hint_uses_real_native_prompt_reader(self):
        connection = Mock()
        client = replay.home.telnet.Client(connection, SimpleNamespace(poll=lambda: None), [],
                                           prompt_pattern=replay.home.PROMPT)
        response = ("Hint: surveys are shared across your Chronicles; each real room counts\n"
                    " once.\n(600 H 600 M): ")
        client.pending = response
        self.runner.clients[replay.home.GUEST] = client
        result = self.runner.journal_reads(replay.home.GUEST, (
            ("journal hint first-steps", "each real room counts once"),))
        self.assertEqual(result["journal hint first-steps"], response)
        self.assertEqual(client.pending, "")
        connection.sendall.assert_called_once_with(b"journal hint first-steps\r\n")
        connection.recv.assert_not_called()

    def test_wrapped_expectations_require_the_same_words_and_punctuation(self):
        pattern = replay.wrapped_expectation("each real room counts once")
        self.assertRegex("each real room counts\n once.", pattern)
        for wrong in ("each real room counts twice", "each real room counts another once",
                      "each false room counts once", "each real roomcounts once"):
            self.assertIsNone(pattern.search(wrong), wrong)
        punctuated = replay.wrapped_expectation("Progress: 3/10 places; level 15/1.")
        self.assertIsNone(punctuated.search("Progress: 3/10 places; level 15/1x"))

    def test_wrapped_tuple_keeps_every_requirement_and_existing_regex_identity(self):
        existing = re.compile(r"BOUNTY\s+HISTORY / 2 lifetime claims")
        expected = ("Wayfarer badge", ("Kista Trailfinder", existing))
        transformed = replay.wrapped_expectation(expected)
        self.assertIs(transformed[1][1], existing)
        client = Mock()
        client.command.return_value = "Kista\n Trailfinder\nWayfarer\n badge\nBOUNTY HISTORY / 2 lifetime claims\n"
        self.assertEqual(replay.wrapped_command(client, "journal completed", expected), client.command.return_value)
        self.assertIs(client.command.call_args.args[1], existing)
        client.command.return_value = "Wrong badge\nKista Trailfinder\nBOUNTY HISTORY / 2 lifetime claims\n"
        with self.assertRaisesRegex(RuntimeError, "missing exact expected words"):
            replay.wrapped_command(client, "journal completed", expected)

    def test_wrapped_postconditions_retain_forbidden_rows_and_history_boundary(self):
        response = ("first-steps\n - Beyond the threshold\nNo completed\n Chronicles.\n"
                    "BOUNTY\n HISTORY / 2 lifetime claims\n2026-12-13 UTC - Hunt\n")
        text = replay.journal_text(response)
        self.assertIn("first-steps -", text)
        self.assertIn("No completed Chronicles.", text)
        self.assertNotIn("2026-12-13", text.split("BOUNTY HISTORY", 1)[0])

    def test_stopped_fixture_changes_only_the_fixed_existing_sidecar(self):
        before = self.runner.journal_files()
        with self.native_ownership():
            self.runner.write_journal_fixture("kista", replay.KISTA_RECOVERED)
        after = self.runner.journal_files()
        self.assertEqual(self.sidecar.read_bytes(), replay.KISTA_RECOVERED)
        self.assertEqual({key for key in before if before[key] != after[key]}, {"hollowdeep-data/homeguest.kista"})
        self.assertEqual(set(before), set(after))
        self.assertFalse((self.runner.rootfs / replay.home.MUTATION_MARKER).exists())

    def test_fixture_refuses_connected_or_running_world(self):
        for connected, process in ((True, None), (False, SimpleNamespace(poll=lambda: None))):
            self.runner.clients = {replay.home.GUEST: Mock()} if connected else {}
            self.runner.process = process
            with self.native_ownership(), self.assertRaisesRegex(RuntimeError, "server stopped"):
                self.runner.write_journal_fixture("kista", replay.KISTA_RECOVERED)
            self.assertEqual(self.sidecar.read_bytes(), self.original)

    def test_fixture_refuses_paths_payloads_and_unmarked_worlds(self):
        for suffix, payload in (("../player/Homeguest", b"x"), ("journal", b""), ("kista", "text"), ("kista", b"x" * 4097)):
            with self.subTest(suffix=suffix), self.assertRaises(RuntimeError):
                self.runner.write_journal_fixture(suffix, payload)
        self.marker.chmod(0o644)
        with self.native_ownership(), self.assertRaisesRegex(RuntimeError, "marker"):
            self.runner.write_journal_fixture("kista", replay.KISTA_RECOVERED)
        self.marker.write_bytes(b"not a synthetic world\n")
        self.marker.chmod(0o444)
        with self.native_ownership(), self.assertRaisesRegex(RuntimeError, "marker"):
            self.runner.write_journal_fixture("kista", replay.KISTA_RECOVERED)
        self.assertEqual(self.sidecar.read_bytes(), self.original)

    def test_fixture_rejects_links_bad_ownership_and_modes_without_truncation(self):
        outside = self.root / "must-not-touch"
        outside.write_bytes(self.original)
        self.sidecar.unlink()
        self.sidecar.symlink_to(outside)
        with self.native_ownership(), self.assertRaises(OSError):
            self.runner.write_journal_fixture("kista", replay.KISTA_RECOVERED)
        self.sidecar.unlink()
        os.link(outside, self.sidecar)
        self.sidecar.chmod(0o600)
        with self.native_ownership(), self.assertRaisesRegex(RuntimeError, "regular sidecar"):
            self.runner.write_journal_fixture("kista", replay.KISTA_RECOVERED)
        self.sidecar.unlink()
        self.sidecar.write_bytes(self.original)
        self.sidecar.chmod(0o644)
        with self.native_ownership(), self.assertRaisesRegex(RuntimeError, "regular sidecar"):
            self.runner.write_journal_fixture("kista", replay.KISTA_RECOVERED)
        self.sidecar.chmod(0o600)
        with self.native_ownership(uid=1000), self.assertRaisesRegex(RuntimeError, "directory"):
            self.runner.write_journal_fixture("kista", replay.KISTA_RECOVERED)
        self.assertEqual(outside.read_bytes(), self.original)
        self.assertEqual(self.sidecar.read_bytes(), self.original)

    def test_worker_cannot_mount_or_launch_in_host_namespaces(self):
        config = self.output / "replay-config.json"
        namespaces = {name: "host-" + name for name in ("net", "mnt", "pid")}
        config.write_text(json.dumps({"host_namespaces": namespaces}))
        for uid, pid, current in ((1000, 1, {name: "new-" + name for name in namespaces}),
                                  (0, 52, {name: "new-" + name for name in namespaces}),
                                  (0, 1, namespaces)):
            with self.subTest(uid=uid, pid=pid), patch.object(replay.os, "geteuid", return_value=uid), \
                    patch.object(replay.os, "getpid", return_value=pid), \
                    patch.object(replay.home, "namespaces", return_value=current), \
                    patch.object(replay.subprocess, "run") as run, \
                    patch.object(replay, "Replay") as factory, self.assertRaises(RuntimeError):
                replay.worker(config)
            run.assert_not_called()
            factory.assert_not_called()

    def test_nonroot_runner_cannot_preflight_or_build(self):
        with patch.object(replay.os, "geteuid", return_value=1000), \
                patch.object(replay, "preflight") as tests, \
                patch.object(replay.home, "build_fixture") as fixture, self.assertRaises(RuntimeError):
            replay.run(self.candidate, self.root / "new-output")
        tests.assert_not_called()
        fixture.assert_not_called()

    def test_native_travel_accepts_singular_and_plural_cooldown_before_success(self):
        for delay, unit in ((1, "second"), (2, "seconds")):
            replies = iter((f"Please wait {delay} more {unit}.", "You see the bounty board."))

            def command(name, direction, pattern):
                self.assertEqual((name, direction), (replay.home.GUEST, "south"))
                response = next(replies)
                self.assertRegex(response, pattern)
                return response

            with self.subTest(delay=delay), patch.object(self.runner, "command", side_effect=command) as move, \
                    patch.object(replay.bounty.time, "sleep") as wait:
                self.assertEqual(self.runner.bounty_move(replay.home.GUEST, "south", "bounty board"),
                                 "You see the bounty board.")
            self.assertEqual(move.call_count, 2)
            wait.assert_called_once_with(delay + 0.2)

    def test_native_travel_keeps_long_cooldown_and_retry_limits(self):
        for response, maximum in (("Please wait 11 more seconds.", 1), ("Please wait 1 more second.", 5)):
            with self.subTest(response=response), patch.object(self.runner, "command", return_value=response) as move, \
                    patch.object(replay.bounty.time, "sleep"), self.assertRaises(RuntimeError):
                self.runner.bounty_move(replay.home.GUEST, "south", "bounty board")
            self.assertEqual(move.call_count, maximum)

    def test_worker_retains_all_scenarios_and_binds_receipt_to_exact_bytes(self):
        binary = self.runner.rootfs / "bin/hollowdeep"
        binary.parent.mkdir()
        binary.write_bytes(b"exact native journal candidate")
        old = self.output / "rollback-engine"
        old.write_bytes(b"approved regional predecessor")
        world = {}
        for name in replay.stage.HELP:
            path = self.runner.rootfs / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(("reviewed " + name).encode())
            world[name] = replay.home.digest(path)
        config = self.output / "replay-config.json"
        config.write_text(json.dumps({
            "hunters": True,
            "world": world, "binary": replay.home.digest(binary), "previous": replay.home.digest(old),
            "manifest": "a" * 64, "host_namespaces": {name: "host-" + name for name in ("net", "mnt", "pid")},
        }))
        preflight = {"native bounty store failures and corruption", "regional bounty command and rotation boundaries"}
        special = {replay.PERSONAL_CHECK, replay.OBJECTIVES_CHECK, replay.PERSISTENCE_CHECK}
        scenarios = Mock()
        scenarios.run_bounties.side_effect = lambda: self.runner.checks.extend(sorted(
            (replay.bounty.stage.CHECKS | {replay.HUNTERS_CHECK}) - preflight))
        scenarios.run_journal.side_effect = lambda: self.runner.checks.extend(sorted(special))
        with patch.object(replay.os, "geteuid", return_value=0), patch.object(replay.os, "getpid", return_value=1), \
                patch.object(replay.home, "namespaces", return_value={name: "new-" + name for name in ("net", "mnt", "pid")}), \
                patch.object(replay.subprocess, "run"), patch.object(replay.isolation, "loopback"), \
                patch.object(replay.socket, "if_nameindex", return_value=[(1, "lo")]), \
                patch.object(replay.isolation, "stop"), patch.object(replay, "Replay", return_value=self.runner), \
                patch.object(self.runner, "run_voidrealm", scenarios.run_voidrealm), \
                patch.object(self.runner, "run_bounties", scenarios.run_bounties), \
                patch.object(self.runner, "run_outfitter", scenarios.run_outfitter), \
                patch.object(self.runner, "run_journal", scenarios.run_journal), contextlib.redirect_stdout(io.StringIO()):
            replay.worker(config)
        self.assertEqual([call[0] for call in scenarios.mock_calls],
                         ["run_voidrealm", "run_bounties", "run_outfitter", "run_journal"])
        scenarios.run_voidrealm.assert_called_once_with(True, True, True, True, True)
        scenarios.run_outfitter.assert_called_once_with(binary, old)
        receipt = json.loads((self.output / "replay.json").read_text())
        self.assertEqual(receipt["status"], "passed")
        self.assertEqual(receipt["manifest"], "a" * 64)
        self.assertEqual(receipt["binary"], replay.home.digest(binary))
        self.assertEqual(set(receipt["checks"]), replay.stage.CHECKS)


if __name__ == "__main__":
    unittest.main()
