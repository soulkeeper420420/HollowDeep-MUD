#!/usr/bin/env python3
"""Test replay isolation gates without launching a native game or namespace."""
import importlib.util
import json
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("class_replay_isolation", ROOT / "deploy/replay-class-progression.py")
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)


class ClassReplayIsolationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="replay-isolation-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.candidate = self.root / "candidate"
        self.candidate.mkdir()

    def test_replay_output_never_overlaps_candidate_or_production(self):
        existing = self.root / "existing"
        existing.mkdir()
        for output in (existing, self.candidate / "nested", Path("/srv/hollowdeep/world/new-replay"),
                       Path("/var/www/new-replay"), Path("/etc/new-replay"), Path("/var/lib/hollowdeep/new-replay")):
            with self.subTest(output=output), self.assertRaises(RuntimeError):
                replay.safe_output(output, self.candidate)
        new = self.root / "new-replay"
        self.assertEqual(replay.safe_output(new, self.candidate), new)

    def test_output_symlinks_cannot_redirect_replay_into_candidate(self):
        alias = self.root / "alias"
        alias.symlink_to(self.candidate, target_is_directory=True)
        with self.assertRaises(RuntimeError):
            replay.safe_output(alias / "nested", self.candidate)
        dangling = self.root / "dangling"
        dangling.symlink_to(self.root / "missing")
        with self.assertRaises(RuntimeError):
            replay.safe_output(dangling, self.candidate)

    def test_namespace_worker_refuses_host_pid_or_any_inherited_namespace(self):
        host = {key: "host-" + key for key in ("net", "mnt", "pid")}
        isolated = {key: "private-" + key for key in host}
        config = self.root / "config.json"
        config.write_text(json.dumps({"host_namespaces": host}))
        cases = [(1000, 1, isolated), (0, 123, isolated)]
        for key in host:
            inherited = dict(isolated)
            inherited[key] = host[key]
            cases.append((0, 1, inherited))
        for uid, pid, state in cases:
            with self.subTest(uid=uid, pid=pid, state=state), \
                    patch.object(replay.os, "geteuid", return_value=uid), \
                    patch.object(replay.os, "getpid", return_value=pid), \
                    patch.object(replay, "namespaces", return_value=state), \
                    patch.object(replay.subprocess, "run") as run, \
                    patch.object(replay, "Replay") as runner, self.assertRaises(RuntimeError):
                replay.worker(config)
            run.assert_not_called()
            runner.assert_not_called()

    def test_runtime_library_sources_are_limited_to_system_libraries(self):
        rootfs = self.root / "rootfs"
        rootfs.mkdir()
        for source in (Path("/root/private-data"), Path("/srv/hollowdeep/world/player/Someone"), Path("relative-library"),
                       Path("/lib/../../root/private-data"), Path("/usr/lib/../private-data")):
            with self.subTest(source=source), self.assertRaises(RuntimeError):
                replay.copy_runtime_library(source, rootfs)
        self.assertEqual(list(rootfs.iterdir()), [])

    def test_resolved_library_and_destination_cannot_escape_approved_roots(self):
        rootfs = self.root / "rootfs"
        rootfs.mkdir()
        approved = self.root / "approved"
        approved.mkdir()
        outside = self.root / "outside.so"
        outside.write_bytes(b"outside library")
        alias = approved / "library.so"
        alias.symlink_to(outside)
        with patch.object(replay, "LIBRARY_ROOTS", (approved,)), self.assertRaises(RuntimeError):
            replay.copy_runtime_library(alias, rootfs)
        outside_directory = self.root / "private"
        outside_directory.mkdir(mode=0o700)
        (rootfs / "alias").symlink_to(outside_directory, target_is_directory=True)
        for destination in (rootfs / ".." / "private", rootfs / "alias" / "new"):
            with self.subTest(destination=destination), self.assertRaises(RuntimeError):
                replay.system_directory(destination, rootfs)
        self.assertEqual(outside_directory.stat().st_mode & 0o777, 0o700)
        self.assertFalse((outside_directory / "new").exists())

    def test_dependency_inspection_never_executes_target_or_loader(self):
        executable = self.root / "engine"
        header = bytearray(20)
        header[:7] = b"\x7fELF\x01\x01\x01"
        header[18:20] = b"\x03\x00"
        executable.write_bytes(header)
        programs = "[Requesting program interpreter: /lib/ld-linux.so.2]\n"
        dynamic = " 0x00000001 (NEEDED) Shared library: [libc.so.6]\n"
        with patch.object(replay.subprocess, "check_output", side_effect=[programs, dynamic]) as inspect:
            self.assertEqual(replay.elf_dependencies(executable), (Path("/lib/ld-linux.so.2"), ["libc.so.6"]))
        self.assertTrue(all(call.args[0][0] == "readelf" for call in inspect.call_args_list))
        for changed_programs, changed_dynamic in (
                ("[Requesting program interpreter: /tmp/custom-loader]\n", dynamic),
                (programs, "0x1 (NEEDED) Shared library: [../../outside.so]\n"),
                *((programs, f"0x1 ({tag}) Library path: [/tmp]\n")
                  for tag in ("RPATH", "RUNPATH", "AUDIT", "DEPAUDIT", "FILTER", "AUXILIARY"))):
            with self.subTest(dynamic=changed_dynamic), \
                    patch.object(replay.subprocess, "check_output", side_effect=[changed_programs, changed_dynamic]), \
                    self.assertRaises(RuntimeError):
                replay.elf_dependencies(executable)

    def test_complete_spell_snapshots_preserve_every_unrelated_bit(self):
        before = bytes([0x25] * 16).hex()
        changed = replay.add_spell_bit(before, 127)
        expected = bytearray.fromhex(before)
        expected[15] |= 0x80
        self.assertEqual(changed, expected.hex())
        self.assertNotEqual(changed, before)
        self.assertEqual(replay.add_spell_bit("00" * 16, 55), "00" * 6 + "80" + "00" * 9)
        for encoded, number in (("00" * 15, 0), ("gg" * 16, 0), ("00" * 16, 128), ("00" * 16, -1)):
            with self.subTest(number=number), self.assertRaises(RuntimeError):
                replay.add_spell_bit(encoded, number)

    def test_prompt_recognizes_current_numeric_hud_and_legacy_format(self):
        for prompt in ("HP 30/30 | MP 30/30 | Breath 100/100: ",
                       "HP -2/300 | MP 0/130 | Breath 0/100: ", "(30 H 30 M): "):
            with self.subTest(prompt=prompt):
                self.assertIsNotNone(replay.PROMPT.fullmatch(prompt))
        for prompt in ("HP 30/30 | MP 30/30 | Breath 100/100:",
                       "HP 30/30 | MP 30/30 | Breath 100/",
                       "HP 30/30 | MP 30/30: ",
                       "HP 30/max | MP 30/30 | Breath 100/100: "):
            with self.subTest(prompt=prompt):
                self.assertIsNone(replay.PROMPT.search(prompt))

    def test_command_waits_past_a_buffered_prompt_for_its_own_response(self):
        class Connection:
            def __init__(self, prompt):
                self.prompt = prompt
                self.received = False
                self.sent = []
            def settimeout(self, timeout):
                pass
            def sendall(self, data):
                self.sent.append(data)
            def recv(self, size):
                if self.received:
                    raise AssertionError("Command response was not recognized")
                self.received = True
                return ("TRAINING PROGRESS - Mage level 1\n" + self.prompt).encode("ascii")
        class Process:
            def poll(self):
                return None
        for prompt in ("(30 H 30 M): ", "HP 30/30 | MP 30/30 | Breath 100/100: "):
            with self.subTest(prompt=prompt):
                connection = Connection(prompt)
                runner = replay.Replay({}, self.root)
                runner.client = replay.telnet.Client(connection, Process(), [], prompt_pattern=replay.PROMPT)
                runner.client.pending = "An unrelated message.\n" + prompt
                response = runner.command("hclass progress", "TRAINING PROGRESS")
                self.assertIn("TRAINING PROGRESS - Mage level 1", response)
                self.assertTrue(connection.received)
                self.assertEqual(connection.sent, [b"hclass progress\r\n"])

    def test_final_receipt_requires_complete_pass_and_exact_provenance(self):
        config = {"candidate_manifest_sha256": "1" * 64, "candidate_binary_sha256": "2" * 64,
                  "source_commit": "3" * 40, "runner_sha256": "4" * 64, "fixture_source_sha256": "5" * 64}
        receipt = {**config, "format": "hollowdeep-class-progression-replay-v1", "status": "passed",
                   "checks": [{"name": "synthetic replay completed", "passed": True}], "passed": 1, "failed": 0}
        replay.validate_receipt(receipt, config)
        for change in ({"status": "failed"}, {"format": "other"}, {"failed": 1}, {"passed": 2},
                       {"checks": [], "passed": 0}, {"checks": [{"passed": False}]},
                       *({field: "0" * len(value)} for field, value in config.items())):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                replay.validate_receipt({**receipt, **change}, config)

    def test_rootfs_modes_work_under_private_umask_and_no_existing_world_is_copied(self):
        binary = self.candidate / replay.stage.BINARY
        binary.parent.mkdir()
        binary.write_bytes(b"synthetic candidate bytes")
        (self.candidate / "help").mkdir()
        for name in replay.stage.HELP_NAMES:
            (self.candidate / "help" / name).write_text("reviewed synthetic help\n")
        fixture = self.root / "fixture"
        fixture.write_bytes(b"synthetic fixture bytes")
        output = self.root / "output"
        output.mkdir()
        previous = os.umask(0o077)
        try:
            with patch.object(replay, "runtime_libraries", return_value=[]), \
                    patch.object(replay.os, "chown") as ownership, \
                    patch.object(replay, "create_random_device") as entropy:
                rootfs = replay.prepare_rootfs(self.candidate, fixture, output)
        finally:
            os.umask(previous)
        self.assertEqual((rootfs / "bin/hollowdeep").read_bytes(), binary.read_bytes())
        for name in ("", "bin", "etc", "var", "var/lib", "var/lib/hollowdeep"):
            self.assertEqual((rootfs / name).stat().st_mode & 0o777, 0o755)
        for name in ("player", "rooms", "hollowdeep-data", "var/lib/hollowdeep/gm-presence"):
            self.assertEqual(list((rootfs / name).iterdir()), [])
            self.assertEqual((rootfs / name).stat().st_mode & 0o777, 0o700)
        for name in ("passwd", "group", "hosts", "nsswitch.conf"):
            self.assertEqual((rootfs / "etc" / name).stat().st_mode & 0o777, 0o444)
        self.assertEqual((rootfs / ".class-progression-replay").read_bytes(), replay.SIGNATURE)
        self.assertTrue(all(call.args[1:] == (65534, 65534) for call in ownership.call_args_list))
        entropy.assert_called_once_with(rootfs)

    def test_only_root_owned_readonly_urandom_character_node_is_created(self):
        rootfs = self.root / "rootfs"
        rootfs.mkdir()
        destination = rootfs / "dev/urandom"
        host = Path("/dev/urandom")
        device = os.makedev(1, 9)
        metadata = SimpleNamespace(st_mode=stat.S_IFCHR | 0o444, st_rdev=device, st_uid=0, st_gid=0)
        original_lstat = Path.lstat

        def lstat(path, *args, **kwargs):
            if path == host or (path == destination and path.exists()):
                return metadata
            return original_lstat(path, *args, **kwargs)

        def mknod(path, mode, dev):
            self.assertEqual((path, mode, dev), (destination, stat.S_IFCHR | 0o444, device))
            path.touch(exist_ok=False)  # No real device is created by this test.

        with patch.object(Path, "lstat", new=lstat), \
                patch.object(replay.os, "mknod", side_effect=mknod) as create, \
                patch.object(replay.os, "chown") as owner:
            replay.create_random_device(rootfs)
        create.assert_called_once()
        owner.assert_called_once_with(destination, 0, 0, follow_symlinks=False)
        self.assertEqual(destination.stat().st_mode & 0o777, 0o444)
        self.assertEqual([path.name for path in destination.parent.iterdir()], ["urandom"])

    def test_urandom_setup_rejects_wrong_host_device_and_existing_target(self):
        rootfs = self.root / "rootfs"
        rootfs.mkdir()
        host = Path("/dev/urandom")
        original_lstat = Path.lstat
        cases = ((stat.S_IFLNK | 0o777, 0, 0, os.makedev(1, 9)),
                 (stat.S_IFCHR | 0o666, 65534, 0, os.makedev(1, 9)),
                 (stat.S_IFCHR | 0o666, 0, 0, os.makedev(1, 8)))
        for mode, uid, gid, device in cases:
            metadata = SimpleNamespace(st_mode=mode, st_uid=uid, st_gid=gid, st_rdev=device)
            def lstat(path, *args, **kwargs):
                return metadata if path == host else original_lstat(path, *args, **kwargs)
            with self.subTest(mode=mode, uid=uid, device=device), patch.object(Path, "lstat", new=lstat), \
                    patch.object(replay.os, "mknod") as create, self.assertRaises(RuntimeError):
                replay.create_random_device(rootfs)
            create.assert_not_called()
        (rootfs / "dev").mkdir()
        destination = rootfs / "dev/urandom"
        destination.write_text("existing entry")
        metadata = SimpleNamespace(st_mode=stat.S_IFCHR | 0o666, st_uid=0, st_gid=0, st_rdev=os.makedev(1, 9))
        def lstat(path, *args, **kwargs):
            return metadata if path == host else original_lstat(path, *args, **kwargs)
        with patch.object(Path, "lstat", new=lstat), patch.object(replay.os, "mknod") as create, self.assertRaises(RuntimeError):
            replay.create_random_device(rootfs)
        create.assert_not_called()
        self.assertEqual(destination.read_text(), "existing entry")

    def test_nonroot_replay_cannot_build_fixture_or_launch_anything(self):
        with patch.object(replay.os, "geteuid", return_value=1000), \
                patch.object(replay, "build_fixture") as fixture, \
                patch.object(replay.subprocess, "Popen") as process, self.assertRaises(RuntimeError):
            replay.run(self.candidate, "0" * 64, self.root / "output")
        fixture.assert_not_called()
        process.assert_not_called()


if __name__ == "__main__":
    unittest.main()
