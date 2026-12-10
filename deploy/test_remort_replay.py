#!/usr/bin/env python3
"""Verify remort replay boundaries without a native server or real namespace."""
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
spec = importlib.util.spec_from_file_location("tested_remort_replay", ROOT / "deploy/replay-remort-progression.py")
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)


class RemortReplayTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="remort-replay-test-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.output = self.root / "output"
        self.output.mkdir()
        self.candidate = self.root / "candidate"
        self.candidate.mkdir()
        self.runner = replay.Replay({}, self.output)
        self.config = {key: str(index + 1) * (40 if key == "source_commit" else 64)
                       for index, key in enumerate(replay.PROVENANCE)}
        self.config["host_namespaces"] = {key: "host-" + key for key in ("net", "mnt", "pid")}

    def snapshot(self):
        return {"race": 1, "class": 9, "level": 1, "remorts": 1, "blocked": 0,
                "gold": 345678, "alignment": -150, "proficiency": [1, 2, 3, 4, 5],
                "realm": [6, 7, 8, 9], "quests_hex": "80" * 16, "quest_receipt": 1,
                "preferences": [1] * 7, "enchant_uses": 1, "total_items": 4, "top_items": 3,
                "nested_items": 1, "lesson": 1, "equipped": 0, "inventory_hash": "12345678",
                "keepsakes_hash": "87654321", "prayer_cooldown": [100, 7200], "experience": 0,
                "stats": [13, 13, 14, 13, 13], "spells_hex": "00" * 16,
                "hp": [15, 15], "mp": [3, 3], "room": 1}

    def receipt(self):
        checks = [{"name": name, "label": name, "passed": True} for name in sorted(replay.REQUIRED_CHECKS)]
        return {**{key: self.config[key] for key in replay.PROVENANCE}, "format": replay.FORMAT,
                "status": "passed", "checks": checks, "passed": len(checks), "failed": 0,
                "isolation": {"chroot": True, "uid": 65534, "gid": 65534,
                              "namespaces": {key: "fresh-" + key for key in ("net", "mnt", "pid")}}}

    def candidate_files(self):
        binary = self.candidate / replay.stage.BINARY
        binary.parent.mkdir()
        binary.write_bytes(b"unchanged candidate binary")
        (self.candidate / "help").mkdir()
        for name in replay.stage.HELP_NAMES:
            (self.candidate / "help" / name).write_text("reviewed help\n")
        (self.candidate / "rooms").mkdir()
        (self.candidate / replay.stage.ROOM_PATH).write_bytes(b"exact reviewed public Bard stage")
        fixture = self.root / "fixture"
        fixture.write_bytes(b"separate fixture")
        return fixture

    def test_confirmation_token_requires_one_exact_complete_line(self):
        token = "ab" * 16
        self.assertEqual(replay.confirmation_token("Preview\nTo confirm: remort confirm " + token + "\n"), token)
        for text in ("", "To confirm: remort confirm " + token[:-1],
                     "To confirm: remort confirm " + token + "a",
                     "To confirm: remort confirm " + token.upper(),
                     "prefix To confirm: remort confirm " + token,
                     "To confirm: remort confirm " + token + " extra",
                     ("To confirm: remort confirm " + token + "\n") * 2):
            with self.subTest(text=text), self.assertRaises(RuntimeError):
                replay.confirmation_token(text)

    def test_rootfs_copies_only_exact_bard_room_and_no_existing_players_or_other_rooms(self):
        fixture = self.candidate_files()
        (self.candidate / "player").mkdir()
        (self.candidate / "player/NotSynthetic").write_bytes(b"must never copy")
        (self.candidate / "rooms/r02034").write_bytes(b"must synthesize instead")
        previous = os.umask(0o077)
        try:
            with patch.object(replay.isolation, "runtime_libraries", return_value=[]), \
                    patch.object(replay.os, "chown") as owner, \
                    patch.object(replay.isolation, "create_random_device") as entropy:
                rootfs = replay.prepare_rootfs(self.candidate, fixture, self.output)
        finally:
            os.umask(previous)
        self.assertEqual((rootfs / "bin/hollowdeep").read_bytes(), (self.candidate / replay.stage.BINARY).read_bytes())
        self.assertEqual((rootfs / replay.stage.ROOM_PATH).read_bytes(), (self.candidate / replay.stage.ROOM_PATH).read_bytes())
        self.assertEqual({path.name for path in (rootfs / "rooms").iterdir()}, {"r02048"})
        self.assertEqual(list((rootfs / "player").iterdir()), [])
        self.assertEqual((rootfs / ".remort-progression-replay").read_bytes(), replay.SIGNATURE)
        for name in ("", "bin", "etc", "var", "var/lib", "var/lib/hollowdeep"):
            self.assertEqual((rootfs / name).stat().st_mode & 0o777, 0o755)
        self.assertEqual((rootfs / replay.stage.ROOM_PATH).stat().st_mode & 0o777, 0o600)
        self.assertEqual((rootfs / ".remort-progression-replay").stat().st_mode & 0o777, 0o444)
        self.assertTrue(all(call.args[1:] == (65534, 65534) for call in owner.call_args_list))
        entropy.assert_called_once_with(rootfs)

    def test_room_symlink_is_not_accepted_as_the_reviewed_stage(self):
        fixture = self.candidate_files()
        target = self.candidate / replay.stage.ROOM_PATH
        target.unlink()
        unrelated = self.root / "unreviewed-room"
        unrelated.write_bytes(b"not a reviewed candidate room")
        target.symlink_to(unrelated)
        with patch.object(replay.isolation, "runtime_libraries", return_value=[]), \
                patch.object(replay.os, "chown"), \
                patch.object(replay.isolation, "create_random_device") as entropy, self.assertRaises(RuntimeError):
            replay.prepare_rootfs(self.candidate, fixture, self.output)
        entropy.assert_not_called()

    def test_separate_fixture_uses_native_flags_and_never_replaces_candidate_main(self):
        source = self.candidate / "src_3.00"
        source.mkdir()
        (source / "main.o").write_bytes(b"untouched native main")

        def build(arguments, **kwargs):
            self.assertEqual(arguments[0], "make")
            self.assertTrue(all(flag + "=1" in arguments for flag in replay.stage.party.FLAGS))
            header = bytearray(20)
            header[:7] = b"\x7fELF\x01\x01\x01"
            header[18:20] = b"\x03\x00"
            (self.output / "remort-progression-fixture").write_bytes(header)
            return subprocess.CompletedProcess(arguments, 0)

        with patch.object(replay.subprocess, "run", side_effect=build):
            result = replay.build_fixture(self.candidate, self.output)
        self.assertEqual(result.name, "remort-progression-fixture")
        self.assertEqual((source / "main.o").read_bytes(), b"untouched native main")
        recipe = (self.output / "fixture.mk").read_text()
        self.assertIn("--redefine-sym main=hd_remort_replay_original_main main.o", recipe)
        self.assertIn("$(filter-out main.o,$(OBJECTS))", recipe)
        self.assertNotIn("-o frp.new", recipe)

    def test_fixture_mutations_are_rejected_while_a_server_or_client_is_active(self):
        self.runner.process = SimpleNamespace(poll=lambda: None)
        with patch.object(replay.subprocess, "run") as call, self.assertRaises(RuntimeError):
            self.runner.fixture("fund-training")
        call.assert_not_called()
        self.runner.process = None
        self.runner.client = object()
        with patch.object(replay.subprocess, "run") as call, self.assertRaises(RuntimeError):
            self.runner.fixture("seed")
        call.assert_not_called()

    def test_mutation_window_is_exclusive_protected_and_removed_on_failure(self):
        self.runner.rootfs.mkdir()
        marker = self.runner.rootfs / replay.MUTATION_MARKER
        with patch.object(replay.os, "fchown") as owner:
            with self.runner.mutation_window():
                self.assertEqual(marker.read_bytes(), replay.MUTATION_SIGNATURE)
                self.assertEqual(marker.stat().st_mode & 0o777, 0o444)
                with self.assertRaises(FileExistsError):
                    with self.runner.mutation_window():
                        self.fail("Concurrent mutation window admitted")
            owner.assert_called_once()
            self.assertEqual(owner.call_args.args[1:], (0, 0))
            self.assertFalse(marker.exists())
            with self.assertRaisesRegex(RuntimeError, "fixture failure"):
                with self.runner.mutation_window():
                    raise RuntimeError("fixture failure")
            self.assertFalse(marker.exists())

    def test_fixture_accepts_only_fixed_names_and_whitelisted_operations(self):
        self.runner.rootfs.mkdir()
        marker = self.runner.rootfs / replay.MUTATION_MARKER

        def inspect(arguments, **kwargs):
            self.assertFalse(marker.exists())
            self.assertEqual(arguments, ["/bin/remort-fixture", "inspect", replay.CHARACTER])
            self.assertEqual(kwargs["input"], "")
            self.assertEqual(kwargs["env"], replay.isolation.child_environment())
            return subprocess.CompletedProcess(arguments, 0, '{"remorts":1}', "")

        self.runner.process = SimpleNamespace(poll=lambda: None)
        with patch.object(replay.subprocess, "run", side_effect=inspect):
            self.assertEqual(self.runner.snapshot(), {"remorts": 1})
        for operation, name in (("inspect", "Someone"), ("inspect", "../Remortreplay"),
                                ("seed", replay.CHARACTER), ("grant", None), ("inspect", None)):
            with self.subTest(operation=operation, name=name), \
                    patch.object(replay.subprocess, "run") as call, self.assertRaises(RuntimeError):
                self.runner.fixture(operation, name)
            call.assert_not_called()

    def test_fixture_failure_redacts_password_and_closes_mutation_window(self):
        self.runner.rootfs.mkdir()
        result = subprocess.CompletedProcess([], 2, "", "Failed using " + self.runner.password)
        with patch.object(replay.os, "fchown"), patch.object(replay.subprocess, "run", return_value=result), \
                self.assertRaises(RuntimeError) as caught:
            self.runner.fixture("seed")
        self.assertNotIn(self.runner.password, str(caught.exception))
        self.assertIn("[redacted]", str(caught.exception))
        self.assertFalse((self.runner.rootfs / replay.MUTATION_MARKER).exists())

    def test_server_start_refuses_any_open_or_symlink_mutation_marker(self):
        self.runner.rootfs.mkdir()
        marker = self.runner.rootfs / replay.MUTATION_MARKER
        for symlink in (False, True):
            if symlink:
                marker.symlink_to(self.root / "missing")
            else:
                marker.write_bytes(replay.MUTATION_SIGNATURE)
            with patch.object(replay.subprocess, "Popen") as start, self.assertRaises(RuntimeError):
                self.runner.start()
            start.assert_not_called()
            marker.unlink()

    def test_confirmation_requires_success_notice_and_actual_eof_before_saved_inspection(self):
        client = Mock()
        client.connection.recv.side_effect = [b"Goodbye.\n", b""]
        self.runner.client = client
        self.runner.process = SimpleNamespace(poll=lambda: None)
        with patch.object(self.runner, "barrier") as barrier:
            self.runner.confirm("ab" * 16)
        client.send.assert_called_once_with("remort confirm " + "ab" * 16)
        client.read_until.assert_called_once_with(replay.SUCCESS, label="confirmed remort and reconnect notice")
        client.close.assert_called_once()
        barrier.assert_called_once()
        self.assertIsNone(self.runner.client)

    def test_native_security_wait_requires_a_real_complete_preview_and_is_bounded(self):
        token = "cd" * 16
        with patch.object(self.runner, "command", side_effect=[
                "Remort: training approval is pending.",
                "To confirm: remort confirm " + token + "\n"]) as command, \
                patch.object(replay.time, "sleep") as pause:
            self.assertEqual(self.runner.wait_preview("bard")[0], token)
        self.assertEqual(command.call_count, 2)
        pause.assert_called_once_with(1)
        with patch.object(self.runner, "command", return_value="Remort remains blocked."), \
                patch.object(replay.time, "monotonic", side_effect=[1, 37]), \
                patch.object(replay.time, "sleep") as pause, self.assertRaises(RuntimeError):
            self.runner.wait_preview("bard")
        pause.assert_not_called()

    def test_movement_retries_only_after_explicit_native_cooldown_and_its_delay(self):
        prompt = "HP 15/15 | MP 3/3 | Breath 100/100: "
        room = "Kista Amphitheater Stage"
        self.runner.client = Mock()
        success = "\n" + room + "\n\nA public stage.\n" + prompt
        self.runner.client.read_until.side_effect = ["Please wait 1 more second.\n" + prompt, success]
        with patch.object(replay.time, "sleep") as pause:
            self.assertEqual(self.runner.move("north", room), success)
        pause.assert_called_once_with(1)
        self.assertEqual([call.args for call in self.runner.client.send.call_args_list], [("north",), ("north",)])
        for call in self.runner.client.read_until.call_args_list:
            self.assertIs(call.kwargs["prompt"], True)
            self.assertLessEqual(call.kwargs["timeout"], 12)
            self.assertIsNotNone(call.args[0].search(success))
            self.assertIsNotNone(call.args[0].search("Please wait 2 more seconds.\n" + prompt))

    def test_movement_never_retries_wrong_ambiguous_or_missing_responses(self):
        room = "Kista Amphitheater Stage"
        prompt = "HP 15/15 | MP 3/3 | Breath 100/100: "
        replies = ["A different room\n" + prompt,
                   "The route leads toward " + room + ".\n" + prompt,
                   "Please wait 1 more second.\n" + room + "\n" + prompt,
                   "A different room\nPlease wait 1 more second.\n" + prompt,
                   "Please wait 0 more seconds.\n" + prompt,
                   "Please wait 99 more seconds.\n" + prompt,
                   "Please wait 1 more second.\nPlease wait 1 more second.\n" + prompt]
        for reply in replies:
            self.runner.client = Mock()
            self.runner.client.read_until.return_value = reply
            with self.subTest(reply=reply), patch.object(replay.time, "sleep") as pause, self.assertRaises(RuntimeError):
                self.runner.move("north", room)
            self.runner.client.send.assert_called_once_with("north")
            pause.assert_not_called()
        self.runner.client = Mock()
        self.runner.client.read_until.side_effect = replay.telnet.SmokeFailure("connection closed")
        with patch.object(replay.time, "sleep") as pause, self.assertRaises(replay.telnet.SmokeFailure):
            self.runner.move("north", room)
        self.runner.client.send.assert_called_once_with("north")
        pause.assert_not_called()

    def test_movement_cooldown_has_attempt_and_elapsed_time_limits(self):
        prompt = "HP 15/15 | MP 3/3 | Breath 100/100: "
        self.runner.client = Mock()
        self.runner.client.read_until.return_value = "Please wait 1 more second.\n" + prompt
        with patch.object(replay.time, "sleep") as pause, self.assertRaises(RuntimeError):
            self.runner.move("north", "Kista Amphitheater Stage")
        self.assertEqual(self.runner.client.send.call_count, replay.MOVE_MAX_ATTEMPTS)
        self.assertEqual(pause.call_count, replay.MOVE_MAX_ATTEMPTS - 1)
        self.runner.client = Mock()
        self.runner.client.read_until.return_value = "Please wait 1 more second.\n" + prompt
        with patch.object(replay.time, "monotonic", side_effect=[10, 10, 30]), \
                patch.object(replay.time, "sleep") as pause, self.assertRaises(RuntimeError):
            self.runner.move("north", "Kista Amphitheater Stage")
        self.runner.client.send.assert_called_once_with("north")
        pause.assert_not_called()

    def test_success_text_without_socket_close_never_counts_as_completed_remort(self):
        self.runner.client = Mock()
        self.runner.process = SimpleNamespace(poll=lambda: None)
        with patch.object(replay.time, "monotonic", side_effect=[10, 23]), \
                patch.object(self.runner, "barrier") as barrier, self.assertRaises(RuntimeError):
            self.runner.confirm("ab" * 16)
        barrier.assert_not_called()
        self.assertIsNotNone(self.runner.client)

    def test_abrupt_socket_and_server_paths_do_not_issue_an_orderly_quit(self):
        client = Mock()
        self.runner.client = client
        with patch.object(self.runner, "barrier") as barrier:
            self.runner.drop()
        client.close.assert_called_once()
        client.quit.assert_not_called()
        barrier.assert_called_once()
        process = Mock(pid=12345)
        process.poll.return_value = None
        self.runner.process = process
        with patch.object(replay.os, "killpg") as kill, patch.object(replay.isolation, "stop") as stop:
            self.runner.stop(abrupt=True)
        kill.assert_called_once_with(12345, signal.SIGKILL)
        process.wait.assert_called_once_with(timeout=5)
        stop.assert_not_called()

    def test_retention_checks_full_inventory_spell_bits_quests_and_verified_life(self):
        before = self.snapshot()
        self.assertTrue(self.runner.same_advancement(before, dict(before)))
        for field, value in (("inventory_hash", "00000000"), ("keepsakes_hash", "00000000"),
                             ("nested_items", 0), ("quest_receipt", 0), ("quests_hex", "00" * 16),
                             ("spells_hex", "00" * 15 + "80"), ("remorts", 2),
                             ("proficiency", [0] * 5), ("realm", [0] * 4), ("preferences", [0] * 7),
                             ("gold", before["gold"] + 1), ("prayer_cooldown", [0, 0])):
            with self.subTest(field=field):
                self.assertFalse(self.runner.same_advancement(before, {**before, field: value}))

    def test_persistence_allows_native_recovery_but_not_changed_maxima_or_invalid_pools(self):
        before = {**self.snapshot(), "hp": [15, 20], "mp": [3, 7]}
        self.assertTrue(self.runner.same_advancement(before, {**before, "hp": [18, 20], "mp": [5, 7]}))
        for field, value in (("hp", [18, 21]), ("mp", [5, 8]), ("hp", [0, 20]),
                             ("mp", [-1, 7]), ("hp", [21, 20]), ("mp", [8, 7])):
            with self.subTest(field=field, value=value):
                self.assertFalse(self.runner.same_advancement(before, {**before, field: value}))

    def test_reset_requires_class_start_values_zero_spellbook_and_exact_life_increment(self):
        before = self.snapshot()
        seed = {"bard_class": 9, "bard_hp": 15, "bard_mp": 3, "reset_stats": [13, 13, 14, 13, 13]}
        self.assertTrue(self.runner.reset_matches(before, seed, "bard", 1))
        for field, value in (("level", 60), ("experience", 1), ("class", 5), ("remorts", 0),
                             ("hp", [14, 15]), ("mp", [3, 4]), ("room", 2048),
                             ("spells_hex", "01" + "00" * 15), ("stats", [18] * 5), ("blocked", 1)):
            with self.subTest(field=field):
                self.assertFalse(self.runner.reset_matches({**before, field: value}, seed, "bard", 1))

    def test_receipt_requires_every_named_phase_and_exact_provenance(self):
        receipt = self.receipt()
        replay.validate_receipt(receipt, self.config)
        for missing in replay.REQUIRED_CHECKS:
            shortened = [check for check in receipt["checks"] if check["name"] != missing]
            with self.subTest(missing=missing), self.assertRaises(RuntimeError):
                replay.validate_receipt({**receipt, "checks": shortened, "passed": len(shortened)}, self.config)
        changes = [{"status": "failed"}, {"format": "other"}, {"failed": 1}, {"passed": 1},
                   {"checks": [], "passed": 0}, {"checks": [{"passed": False}]},
                   {"checks": receipt["checks"] + receipt["checks"], "passed": len(receipt["checks"]) * 2}]
        changes.extend({key: "0" * len(self.config[key])} for key in replay.PROVENANCE)
        for change in changes:
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                replay.validate_receipt({**receipt, **change}, self.config)

    def test_receipt_requires_unprivileged_chroot_and_fresh_namespace_evidence(self):
        receipt = self.receipt()
        for field, value in (("chroot", False), ("uid", 0), ("gid", 0), ("namespaces", {}),
                             ("namespaces", self.config["host_namespaces"])):
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                replay.validate_receipt({**receipt, "isolation": {**receipt["isolation"], field: value}}, self.config)

    def test_namespace_worker_refuses_inherited_namespaces_before_any_game_execution(self):
        config = self.output / "config.json"
        config.write_text(json.dumps(self.config))
        fresh = {key: "private-" + key for key in ("net", "mnt", "pid")}
        cases = [(1000, 1, fresh), (0, 1000, fresh)]
        for key in fresh:
            cases.append((0, 1, {**fresh, key: self.config["host_namespaces"][key]}))
        for uid, pid, state in cases:
            with self.subTest(uid=uid, pid=pid, state=state), \
                    patch.object(replay.os, "geteuid", return_value=uid), \
                    patch.object(replay.os, "getpid", return_value=pid), \
                    patch.object(replay, "namespaces", return_value=state), \
                    patch.object(replay.subprocess, "run") as command, \
                    patch.object(replay, "Replay") as runner, self.assertRaises(RuntimeError):
                replay.worker(config)
            command.assert_not_called()
            runner.assert_not_called()

    def test_nonroot_preparation_never_builds_or_launches_candidate(self):
        with patch.object(replay.os, "geteuid", return_value=1000), \
                patch.object(replay, "build_fixture") as fixture, \
                patch.object(replay.subprocess, "Popen") as process, self.assertRaises(RuntimeError):
            replay.run(self.candidate, "0" * 64, self.output / "new")
        fixture.assert_not_called()
        process.assert_not_called()


if __name__ == "__main__":
    unittest.main()
