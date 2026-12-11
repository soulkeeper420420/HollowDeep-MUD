#!/usr/bin/env python3
"""Independent trust-boundary checks for the reconstructed ownership replay."""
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
spec = importlib.util.spec_from_file_location("tested_home_ownership_replay", ROOT / "deploy/replay-home-ownership.py")
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)


class HomeOwnershipReplayTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="home-ownership-boundary-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.output, self.candidate = self.root / "output", self.root / "candidate"
        self.output.mkdir()
        self.candidate.mkdir()
        self.stage = SimpleNamespace(BINARY="src_3.00/frp.new", ROOM_PATHS=replay.ROOM_PATHS,
                                     HELP_NAMES=("help.244",), party=SimpleNamespace(FLAGS=("NATIVE", "ATOMIC")))
        self.runner = replay.Replay({}, self.output)
        self.config = {key: format(index + 1, "x") * (40 if key == "source_commit" else 64)
                       for index, key in enumerate(replay.PROVENANCE)}
        self.config["host_namespaces"] = {key: "host-" + key for key in ("net", "mnt", "pid")}

    def snapshot(self):
        def item(identity, parent=0, root=None, depth=0, slot=0):
            return {"id": identity, "parent": parent, "root": identity if root is None else root,
                    "depth": depth, "slot": slot, "prefix": format(identity, "08x")}
        return {"name": replay.OWNER, "version": 3, "level": 5, "class": 5, "race": 1,
                "remorts": 0, "blocked": 0, "gold": 245678, "experience": 12345, "room": 8501,
                "poison": 0, "disease": 0, "quests": "a5" * 16, "spells": "01" * 16,
                "proficiency": "12" * 20, "realm": "34" * 16, "prefix_bytes": 4,
                "inventory": [item(97001), item(97004), item(97006, 97004, 97004, 1)],
                "inventory_nodes": 3, "vault": [], "vault_nodes": 0, "roster": "abcd",
                "home": "484448310001", "home_summary": {"plot": 1, "revision": 1, "guests": [], "slots": 0},
                "quest_receipt": 1, "claims": 2,
                "receipts": {replay.LIFE_ID: "0" * 64, "1" * 32: "8" * 64}}

    def deposited(self):
        result = self.snapshot()
        result["vault"] = result["inventory"][1:]
        result["inventory"] = result["inventory"][:1]
        for item in result["vault"]:
            item["slot"] = 1
        result["inventory_nodes"], result["vault_nodes"] = 1, 2
        result["home_summary"].update(revision=2, slots=1)
        result["home"] = "484448310002"
        return result

    def receipt(self):
        checks = [{"name": name, "label": name, "passed": True} for name in sorted(replay.REQUIRED_CHECKS)]
        return {**{key: self.config[key] for key in replay.PROVENANCE}, "format": replay.FORMAT,
                "status": "passed", "checks": checks, "passed": len(checks), "failed": 0,
                "isolation": {"chroot": True, "uid": 65534, "gid": 65534,
                              "namespaces": {key: "fresh-" + key for key in ("net", "mnt", "pid")}}}

    def candidate_files(self):
        binary = self.candidate / self.stage.BINARY
        binary.parent.mkdir()
        binary.write_bytes(b"exact candidate executable")
        fixture = self.root / "fixture"
        fixture.write_bytes(b"separate synthetic fixture")
        for relative in replay.world_paths(self.stage):
            target = self.candidate / relative
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(("reviewed " + relative).encode())
        for directory in ("player", "rooms", "help", "hollowdeep-data", "objmon"):
            (self.candidate / directory).mkdir(exist_ok=True)
            (self.candidate / directory / "unreviewed").write_bytes(b"never copy this")
        return fixture

    def test_exact_room_and_help_set_cannot_expand_or_shrink(self):
        self.assertEqual(len(replay.ROOM_PATHS), 66)
        self.assertEqual(len(replay.world_paths(self.stage)), 67)
        for rooms in (replay.ROOM_PATHS[:-1], (*replay.ROOM_PATHS, "rooms/r00001"),
                      (*replay.ROOM_PATHS[:-1], replay.ROOM_PATHS[0])):
            with self.subTest(rooms=len(rooms)), self.assertRaises(RuntimeError):
                replay.world_paths(SimpleNamespace(ROOM_PATHS=rooms, HELP_NAMES=("help.244",)))
        for helps in ((), ("help.244", "help.244"), ("../player/Homeowner",), ("help.244", "unreviewed")):
            with self.subTest(helps=helps), self.assertRaises(RuntimeError):
                replay.world_paths(SimpleNamespace(ROOM_PATHS=replay.ROOM_PATHS, HELP_NAMES=helps))

    def test_rootfs_copies_only_exact_staged_rooms_help_and_executables(self):
        fixture = self.candidate_files()
        previous = os.umask(0o077)
        try:
            with patch.object(replay.isolation, "runtime_libraries", return_value=[]), \
                    patch.object(replay.os, "chown"), patch.object(replay.isolation, "create_random_device"):
                rootfs = replay.prepare_rootfs(self.candidate, fixture, self.output, self.stage)
        finally:
            os.umask(previous)
        for directory in ("player", "objmon", "hollowdeep-data"):
            self.assertEqual(list((rootfs / directory).iterdir()), [])
        for relative in replay.world_paths(self.stage):
            self.assertEqual((rootfs / relative).read_bytes(), (self.candidate / relative).read_bytes())
        self.assertEqual({path.name for path in (rootfs / "rooms").iterdir()},
                         {Path(path).name for path in replay.ROOM_PATHS})
        self.assertEqual({path.name for path in (rootfs / "help").iterdir()}, {"help.244"})
        marker = rootfs / ".home-ownership-replay"
        self.assertEqual(marker.read_bytes(), replay.SIGNATURE)
        self.assertEqual(marker.stat().st_mode & 0o777, 0o444)
        for relative in ("", "bin", "etc", "var", "var/lib", "var/lib/hollowdeep"):
            self.assertEqual((rootfs / relative).stat().st_mode & 0o777, 0o755)

    def test_symlinked_candidate_world_file_is_never_followed(self):
        fixture = self.candidate_files()
        target = self.candidate / "rooms/r08501"
        target.unlink()
        target.symlink_to(self.candidate / "player/unreviewed")
        with patch.object(replay.isolation, "runtime_libraries", return_value=[]), \
                patch.object(replay.os, "chown"), patch.object(replay.isolation, "create_random_device"), \
                self.assertRaises(RuntimeError):
            replay.prepare_rootfs(self.candidate, fixture, self.output, self.stage)

    def test_fixture_link_preserves_native_main_and_candidate_flags(self):
        source = self.candidate / "src_3.00"
        source.mkdir()
        (source / "main.o").write_bytes(b"original main")

        def build(arguments, **kwargs):
            self.assertTrue(all(flag + "=1" in arguments for flag in self.stage.party.FLAGS))
            header = bytearray(20)
            header[:7] = b"\x7fELF\x01\x01\x01"
            header[18:20] = b"\x03\x00"
            (self.output / "home-ownership-fixture").write_bytes(header)
            return subprocess.CompletedProcess(arguments, 0)

        with patch.object(replay.subprocess, "run", side_effect=build):
            replay.build_fixture(self.candidate, self.output, self.stage)
        self.assertEqual((source / "main.o").read_bytes(), b"original main")
        recipe = (self.output / "fixture.mk").read_text()
        self.assertIn("-DHD_HOME_OWNERSHIP_FIXTURE", recipe)
        self.assertIn("$(filter-out main.o,$(OBJECTS))", recipe)
        self.assertIn("--redefine-sym main=hd_home_ownership_original_main main.o", recipe)
        self.assertNotIn("-o frp.new", recipe)

    def test_mutations_require_every_client_closed_and_server_stopped(self):
        for process, clients in ((SimpleNamespace(poll=lambda: None), {}), (None, {replay.GUEST: object()})):
            self.runner.process, self.runner.clients = process, clients
            for operation in replay.MUTATIONS:
                with self.subTest(operation=operation), patch.object(replay.subprocess, "run") as command, \
                        self.assertRaises(RuntimeError):
                    self.runner.fixture(operation)
                command.assert_not_called()

    def test_fixed_names_and_operations_reject_arbitrary_paths(self):
        for operation, name in (("inspect", "../Homeowner"), ("inspect", "Realplayer"), ("inspect", None),
                                ("seed", replay.OWNER), ("cap-owner", replay.GUEST), ("grant", None)):
            with self.subTest(operation=operation, name=name), patch.object(replay.subprocess, "run") as command, \
                    self.assertRaises(RuntimeError):
                self.runner.fixture(operation, name)
            command.assert_not_called()

    def test_mutation_marker_is_exclusive_protected_and_removed_on_error(self):
        self.runner.rootfs.mkdir()
        marker = self.runner.rootfs / replay.MUTATION_MARKER
        with patch.object(replay.os, "fchown") as owner:
            with self.runner.mutation_window():
                self.assertEqual(marker.read_bytes(), replay.MUTATION_SIGNATURE)
                self.assertEqual(marker.stat().st_mode & 0o777, 0o444)
                with self.assertRaises(FileExistsError):
                    with self.runner.mutation_window():
                        self.fail("nested mutation")
            self.assertEqual(owner.call_args.args[1:], (0, 0))
            self.assertFalse(marker.exists())
            with self.assertRaisesRegex(RuntimeError, "synthetic error"):
                with self.runner.mutation_window():
                    raise RuntimeError("synthetic error")
            self.assertFalse(marker.exists())

    def test_fixture_errors_redact_password_and_close_mutation_window(self):
        self.runner.rootfs.mkdir()
        result = subprocess.CompletedProcess([], 2, "", "Failure " + self.runner.password)
        with patch.object(replay.os, "fchown"), patch.object(replay.subprocess, "run", return_value=result), \
                self.assertRaises(RuntimeError) as caught:
            self.runner.fixture("seed")
        self.assertNotIn(self.runner.password, str(caught.exception))
        self.assertIn("[redacted]", str(caught.exception))
        self.assertFalse((self.runner.rootfs / replay.MUTATION_MARKER).exists())

    def test_start_refuses_regular_or_dangling_mutation_marker(self):
        self.runner.rootfs.mkdir()
        marker = self.runner.rootfs / replay.MUTATION_MARKER
        for symlink in (False, True):
            marker.symlink_to(self.root / "missing") if symlink else marker.write_bytes(b"open")
            with patch.object(replay.subprocess, "Popen") as launch, self.assertRaises(RuntimeError):
                self.runner.start()
            launch.assert_not_called()
            marker.unlink()

    def test_confirmation_tokens_are_exact_one_use_lines_for_each_action(self):
        token = "ab" * 16
        for action, pattern in (("hhome", replay.TOKEN_LINE), ("remort", replay.REMORT_TOKEN)):
            line = "To confirm: " + action + " confirm " + token
            self.assertEqual(replay.confirmation_token(line + "\n", pattern), token)
            for text in ("", line[:-1], line + "f", line + " extra", "prefix " + line,
                         line.replace(token, token.upper()), line + "\n" + line):
                with self.subTest(text=text), self.assertRaises(RuntimeError):
                    replay.confirmation_token(text, pattern)

    def test_object_index_rejects_missing_nodes_invalid_graphs_and_capacity(self):
        sample = self.deposited()
        self.assertEqual(len(replay.object_index(sample)[0]), 3)
        mutations = [
            lambda s: s.pop("prefix_bytes"),
            lambda s: s.update(vault_nodes=3),
            lambda s: s["vault"].append(copy.deepcopy(s["inventory"][0])),
            lambda s: s["vault"][0].update(prefix="bad"),
            lambda s: s["vault"][1].update(parent=98000),
            lambda s: s["vault"][1].update(root=97006),
            lambda s: s["vault"][1].update(depth=8),
            lambda s: s["vault"][1].update(slot=2),
            lambda s: s["home_summary"].update(slots=2),
            lambda s: s["home_summary"].update(guests=[replay.GUEST] * 2),
            lambda s: s["home_summary"].update(plot=65),
            lambda s: s["inventory"][0].update(id=True),
        ]
        for mutate in mutations:
            changed = copy.deepcopy(sample)
            mutate(changed)
            with self.assertRaises((KeyError, ValueError, TypeError)):
                replay.object_index(changed)

    def test_transfer_requires_whole_subtree_exact_scalars_and_revision(self):
        before, after = self.snapshot(), self.deposited()
        self.assertTrue(replay.transferred(before, after, {97004, 97006}, deposit=True))
        returned = self.snapshot()
        returned["home_summary"]["revision"] = 3
        returned["home"] = "484448310003"
        self.assertTrue(replay.transferred(after, returned, {97004, 97006}, deposit=False))
        self.assertFalse(replay.transferred(before, after, {97006}, deposit=True))
        for field, value in (("gold", 0), ("roster", ""), ("quest_receipt", 0), ("class", 9), ("version", 2)):
            self.assertFalse(replay.transferred(before, {**after, field: value}, {97004, 97006}, deposit=True))
        for mutation in (lambda s: s["vault"][0].update(prefix="a" * 8),
                         lambda s: s["home_summary"].update(revision=1),
                         lambda s: s["home_summary"].update(guests=[replay.GUEST]),
                         lambda s: s["receipts"].update({"9" * 32: "a" * 64})):
            changed = copy.deepcopy(after)
            mutation(changed)
            self.assertFalse(replay.transferred(before, changed, {97004, 97006}, deposit=True))

    def test_asset_and_remort_checks_preserve_every_home_byte_and_other_receipt(self):
        before = self.deposited()
        self.assertTrue(replay.assets_preserved(before, copy.deepcopy(before)))
        for field in before:
            if field in {"poison", "disease", "room"}:
                continue
            changed = copy.deepcopy(before)
            del changed[field]
            self.assertFalse(replay.assets_preserved(before, changed), field)
        remorted = copy.deepcopy(before)
        remorted.update(level=1, experience=0, remorts=1, room=1, spells="00" * 16, **{"class": 9})
        remorted["receipts"][replay.LIFE_ID] = "0" * 63 + "1"
        self.assertTrue(replay.assets_preserved(before, remorted, remort=True))
        for field, value in (("home", "changed"), ("roster", ""), ("proficiency", ""), ("realm", ""), ("gold", 0)):
            self.assertFalse(replay.assets_preserved(before, {**remorted, field: value}, remort=True))
        remorted["receipts"]["1" * 32] = "7" * 64
        self.assertFalse(replay.assets_preserved(before, remorted, remort=True))

    def test_only_breath_may_change_during_ordinary_saves(self):
        before = self.snapshot()
        after = copy.deepcopy(before)
        after["claims"] += 1
        after["receipts"][replay.BREATH_ID] = "1" * 64
        self.assertTrue(replay.same_receipts(before, after))
        after["receipts"] = {**before["receipts"], "9" * 32: "1" * 64}
        self.assertFalse(replay.same_receipts(before, after))
        after = copy.deepcopy(before)
        after["receipts"][replay.LIFE_ID] = "1" * 64
        self.assertFalse(replay.same_receipts(before, after))

    def test_guest_change_has_one_revision_and_cannot_alter_objects(self):
        before = self.deposited()
        after = copy.deepcopy(before)
        after["home_summary"].update(revision=3, guests=[replay.GUEST])
        after["home"] = "484448310003"
        self.assertTrue(replay.guest_changed(before, after, {replay.GUEST}))
        after["vault"][0]["prefix"] = "0" * 8
        self.assertFalse(replay.guest_changed(before, after, {replay.GUEST}))

    def test_real_eof_is_required_for_remort_success(self):
        client = Mock()
        client.connection.recv.side_effect = [b"Goodbye.\n", b""]
        self.runner.clients[replay.OWNER] = client
        self.runner.process = SimpleNamespace(poll=lambda: None)
        with patch.object(self.runner, "barrier") as barrier:
            self.runner.remort("ab" * 16)
        client.close.assert_called_once()
        barrier.assert_called_once()
        self.assertNotIn(replay.OWNER, self.runner.clients)
        self.runner.clients[replay.OWNER] = Mock()
        with patch.object(replay.time, "monotonic", side_effect=[10, 23]), \
                patch.object(self.runner, "barrier") as barrier, self.assertRaises(RuntimeError):
            self.runner.remort("ab" * 16)
        barrier.assert_not_called()

    def test_approval_wait_requires_exact_success_and_has_a_deadline(self):
        with patch.object(self.runner, "command", side_effect=["Housing approval is pending. Try again shortly.",
                replay.DENIED_AFFLICTION]), patch.object(replay.time, "sleep") as pause:
            self.runner.action(replay.OWNER, "hhome enter", replay.DENIED_AFFLICTION)
        pause.assert_called_once_with(1)
        with patch.object(self.runner, "command", return_value="Housing approval is pending. Try again shortly."), \
                patch.object(replay.time, "monotonic", side_effect=[1, 37]), \
                patch.object(replay.time, "sleep") as pause, self.assertRaises(RuntimeError):
            self.runner.action(replay.OWNER, "hhome enter", "entered")
        pause.assert_not_called()
        with patch.object(self.runner, "command", return_value="Home record unavailable."), self.assertRaises(RuntimeError):
            self.runner.action(replay.OWNER, "hhome enter", "entered")

    def test_receipt_requires_every_new_phase_no_extras_and_exact_provenance(self):
        receipt = self.receipt()
        replay.validate_receipt(receipt, self.config)
        self.assertEqual(len(replay.REQUIRED_CHECKS), 58)
        for name in replay.REQUIRED_CHECKS:
            checks = [entry for entry in receipt["checks"] if entry["name"] != name]
            with self.subTest(missing=name), self.assertRaises(RuntimeError):
                replay.validate_receipt({**receipt, "checks": checks, "passed": len(checks)}, self.config)
        changes = [{"format": "hollowdeep-home-ownership-replay-v1"}, {"status": "failed"}, {"passed": True},
                   {"failed": False}, {"checks": receipt["checks"] * 2, "passed": len(receipt["checks"]) * 2}]
        extra = receipt["checks"] + [{"name": "guessed-success", "label": "", "passed": True}]
        changes.append({"checks": extra, "passed": len(extra)})
        changes.extend({key: "0" * len(self.config[key])} for key in replay.PROVENANCE)
        for change in changes:
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                replay.validate_receipt({**receipt, **change}, self.config)

    def test_receipt_requires_fresh_namespaces_and_unprivileged_chroot(self):
        receipt = self.receipt()
        for field, value in (("chroot", False), ("uid", 0), ("gid", 0),
                             ("namespaces", {}), ("namespaces", self.config["host_namespaces"])):
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                replay.validate_receipt({**receipt, "isolation": {**receipt["isolation"], field: value}}, self.config)

    def test_world_manifest_rejects_extra_paths_and_any_unreviewed_digest(self):
        files = {path: "1" * 64 for path in replay.world_paths(self.stage)}
        replay.validate_world_manifest(files)
        before = replay.world_digest(files)
        changed = {**files, "rooms/r08501": "2" * 64}
        self.assertNotEqual(before, replay.world_digest(changed))
        for invalid in ({**files, "player/Homeowner": "1" * 64},
                        {key: value for key, value in files.items() if key != "rooms/r08501"},
                        {**files, "rooms/r08501": ""}):
            with self.assertRaises(RuntimeError):
                replay.validate_world_manifest(invalid)

    def test_preparation_timeout_terminates_the_namespace_process_group(self):
        self.stage.tested_manifest = Mock(return_value={"candidate": {
            self.stage.BINARY: "1" * 64, **{path: "2" * 64 for path in replay.world_paths(self.stage)}},
            "source_commit": "3" * 40})
        process = Mock(pid=12345)
        process.wait.side_effect = [subprocess.TimeoutExpired("unshare", 900), 0]
        target = self.output / "fresh"
        with patch.object(replay.os, "geteuid", return_value=0), patch.object(replay.os, "umask"), \
                patch.object(replay, "stage_adapter", return_value=self.stage), \
                patch.object(replay, "build_fixture"), patch.object(replay, "prepare_rootfs"), \
                patch.object(replay, "source_inputs", return_value=()), \
                patch.object(replay.isolation, "safe_output", return_value=target), \
                patch.object(replay.subprocess, "Popen", return_value=process) as launch, \
                patch.object(replay.os, "killpg") as kill, self.assertRaisesRegex(RuntimeError, "bounded runtime"):
            replay.run(self.candidate, "4" * 64, target)
        self.assertTrue(launch.call_args.kwargs["start_new_session"])
        self.assertIn("--kill-child=KILL", launch.call_args.args[0])
        kill.assert_called_once_with(12345, signal.SIGKILL)
        self.assertEqual([call.kwargs for call in process.wait.call_args_list], [{"timeout": 900}, {"timeout": 5}])


if __name__ == "__main__":
    unittest.main()
