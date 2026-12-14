#!/usr/bin/env python3
"""Offline guard tests for staging item marks after Hunter Services."""
import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location("successor", Path(__file__).with_name("stage-hunter-item-marks.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
BINARY = "src_3.00/frp.new"
BOUNTY = "src_3.00/hollowdeep_bounty.c"
OBJECT = "src_3.00/object.c"
HELP = "help/help.245"
GUILD_HELP = "help/help.249"
TARGETS = {BINARY, OBJECT, HELP}


class MovementHeaders(unittest.TestCase):
    def test_only_reviewed_native_and_stock_headers_are_accepted(self):
        items = module.load("item_stage", "stage-item-marks.py")
        body = "\nif(ply_ptr->ready[WIELD-1] &&\n\t   !F_ISSET\ngold = obj_ptr->value / 3;\n"
        for name in ("mstruct.h", "hd_player_store.h"):
            head = f'#include "{name}"'
            result = items.native_hooks("command7.c", head + body)
            self.assertTrue(result.startswith(head + '\n#include "hd_item_flags.h"'))
            self.assertIn("HI_FLOOR", result)
            self.assertIn("HI_SELL", result)
        for head in ("", '#include "hd_player_store.h"\n' * 2):
            with self.assertRaises(RuntimeError):
                items.native_hooks("command7.c", head + body)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def hash_at(path, name):
    file = path / name
    return digest(file.read_bytes()) if file.is_file() else None


def write(path, name, raw):
    file = path / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(raw)


def snapshot(path):
    return {"src_3.00/" + file.name: file.read_bytes()
            for file in (path / "src_3.00").glob("*.c")}


def hashes(data):
    return {name: digest(raw) for name, raw in data.items()}


class SuccessorTest(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        root = Path(self.scratch.name)
        self.live, self.hunter_dir, self.output = (root / name for name in ("live", "hunter", "output"))
        for name, raw in ((BINARY, b"hunter"), (BOUNTY, b"guild"), (OBJECT, b"old object"),
                          (HELP, b"old help"), (GUILD_HELP, b"guild help")):
            write(self.live, name, raw)
            write(self.hunter_dir, name, raw)
        self.baseline = {"candidate": {BINARY: hash_at(self.live, BINARY),
                                       BOUNTY: hash_at(self.live, BOUNTY),
                                       GUILD_HELP: hash_at(self.live, GUILD_HELP)},
                         "candidate_source_inputs": hashes(snapshot(self.live)),
                         "replay_world": {HELP: hash_at(self.live, HELP), GUILD_HELP: hash_at(self.live, GUILD_HELP)}}
        raw = json.dumps(self.baseline).encode()
        write(self.hunter_dir, "manifest.json", raw)
        for name, value in (("HUNTER_MANIFEST", digest(raw)), ("HUNTER_BINARY", hash_at(self.live, BINARY))):
            override = patch.object(module, name, value)
            override.start()
            self.addCleanup(override.stop)
        support = SimpleNamespace(regular=lambda p: p.read_bytes(), digest=digest)
        write(root, "engine/extensions/help.245", b"new help")
        self.items = SimpleNamespace(BINARY=BINARY, TARGETS=TARGETS, HELP={HELP}, ROOT=root,
                                     transform=lambda data: {**data, OBJECT: b"new object"},
                                     validate_binary=Mock(),
                                     sources=SimpleNamespace(snapshot_source=snapshot, source_hashes=hashes),
                                     party=SimpleNamespace(support=support, hash_at=hash_at),
                                     fingerprint=lambda p: {name: hash_at(p, name) for name in TARGETS},
                                     stage=Mock(side_effect=self.fake_stage))
        verified = SimpleNamespace(bindings=lambda: {"candidate": {HELP: hash_at(self.hunter_dir, HELP),
                                                                    **self.baseline["candidate"]}})
        self.hunter = SimpleNamespace(BINARY=BINARY, HELP={HELP, GUILD_HELP}, party=self.items.party,
                                      verify_candidate=Mock(return_value=verified),
                                      previous=SimpleNamespace(previous=SimpleNamespace(verify_catalog=Mock())))

    def fake_stage(self, live, output, baseline):
        for name, raw in snapshot(live).items():
            write(output, name, raw)
        for name, raw in ((OBJECT, b"new object"), (HELP, b"new help"), (BINARY, b"new binary")):
            write(output, name, raw)
        manifest = {"item_marks": True, "rooms": {}, "baseline": self.items.fingerprint(live),
                    "candidate": self.items.fingerprint(output), "candidate_source_inputs": hashes(snapshot(output))}
        write(output, "manifest.json", json.dumps(manifest).encode())

    def stage(self):
        return module.stage(self.live, self.output, self.hunter_dir, hunter=self.hunter, items=self.items)

    def test_exact_successor_keeps_hunter_source_and_emits_stage_proof(self):
        proof = self.stage()
        self.assertEqual(hash_at(self.output, BOUNTY), hash_at(self.live, BOUNTY))
        self.assertEqual(proof["item_manifest"], hash_at(self.output, "manifest.json"))
        self.assertIn("activation review required", proof["status"])
        self.assertEqual(self.hunter.verify_candidate.call_count, 2)
        self.assertEqual(proof["replay_world"][GUILD_HELP], hash_at(self.hunter_dir, GUILD_HELP))
        self.assertEqual(proof["replay_world"][HELP], hash_at(self.output, HELP))
        self.assertEqual(hash_at(self.output, GUILD_HELP), hash_at(self.hunter_dir, GUILD_HELP))
        self.hunter.previous.previous.verify_catalog.assert_called_once_with(self.live)

    def test_modified_hunter_manifest_rejected_before_build(self):
        write(self.hunter_dir, "manifest.json", b"{}")
        with self.assertRaises(RuntimeError):
            self.stage()
        self.items.stage.assert_not_called()

    def test_different_live_binary_rejected_before_build(self):
        write(self.live, BINARY, b"flag atlas")
        with self.assertRaises(RuntimeError):
            self.stage()
        self.items.stage.assert_not_called()

    def test_drift_in_inherited_help_rejected(self):
        write(self.live, GUILD_HELP, b"modified")
        with self.assertRaises(RuntimeError):
            self.stage()
        self.items.stage.assert_not_called()

    def test_changed_bounty_source_rejected_even_with_rehashed_manifest(self):
        def changed(live, output, baseline):
            self.fake_stage(live, output, baseline)
            write(output, BOUNTY, b"wrong guild")
            manifest = json.loads((output / "manifest.json").read_bytes())
            manifest["candidate_source_inputs"] = hashes(snapshot(output))
            write(output, "manifest.json", json.dumps(manifest).encode())
        self.items.stage.side_effect = changed
        with self.assertRaises(RuntimeError):
            self.stage()
        self.assertFalse((self.output / "hunter-item-stage.json").exists())

    def test_live_source_drift_during_build_rejected(self):
        def changed(live, output, baseline):
            self.fake_stage(live, output, baseline)
            write(live, BOUNTY, b"changed while building")
        self.items.stage.side_effect = changed
        with self.assertRaises(RuntimeError):
            self.stage()
        self.assertFalse((self.output / "hunter-item-stage.json").exists())

    def test_output_inside_live_through_symlink_rejected(self):
        link = self.output.parent / "linked"
        link.symlink_to(self.live, target_is_directory=True)
        self.output = link / "candidate"
        with self.assertRaises(RuntimeError):
            self.stage()
        self.items.stage.assert_not_called()


    def rehash_candidate(self, name, raw):
        write(self.output, name, raw)
        manifest = json.loads((self.output / "manifest.json").read_bytes())
        manifest["candidate"][name] = hash_at(self.output, name)
        manifest["candidate_source_inputs"] = hashes(snapshot(self.output))
        write(self.output, "manifest.json", json.dumps(manifest).encode())
        proof = json.loads((self.output / "hunter-item-stage.json").read_bytes())
        proof["item_manifest"] = hash_at(self.output, "manifest.json")
        if name in proof["replay_world"]:
            proof["replay_world"][name] = manifest["candidate"][name]
        write(self.output, "hunter-item-stage.json", json.dumps(proof).encode())

    def test_rehashed_item_source_with_unreviewed_change_rejected(self):
        self.stage()
        self.rehash_candidate(OBJECT, b"different item implementation")
        with self.assertRaisesRegex(RuntimeError, "reviewed item transformations"):
            module.verify_replay_candidate(self.output, self.hunter_dir, hunter=self.hunter, items=self.items)

    def test_rehashed_item_help_with_unreviewed_change_rejected(self):
        self.stage()
        self.rehash_candidate(HELP, b"wrong help")
        with self.assertRaisesRegex(RuntimeError, "reviewed source"):
            module.verify_replay_candidate(self.output, self.hunter_dir, hunter=self.hunter, items=self.items)

    def test_replay_revalidates_binary_against_hunter(self):
        self.stage()
        self.items.validate_binary.reset_mock()
        module.verify_replay_candidate(self.output, self.hunter_dir, hunter=self.hunter, items=self.items)
        self.items.validate_binary.assert_called_once_with(self.output / BINARY, self.hunter_dir / BINARY)

    def test_replay_help_tampering_rejected(self):
        self.stage()
        write(self.output, GUILD_HELP, b"wrong inherited help")
        with self.assertRaises(RuntimeError):
            module.verify_replay_candidate(self.output, self.hunter_dir, hunter=self.hunter, items=self.items)

    def test_replay_proof_tampering_rejected(self):
        self.stage()
        proof = json.loads((self.output / "hunter-item-stage.json").read_bytes())
        proof["candidate_binary"] = "0" * 64
        write(self.output, "hunter-item-stage.json", json.dumps(proof).encode())
        with self.assertRaises(RuntimeError):
            module.verify_replay_candidate(self.output, self.hunter_dir, hunter=self.hunter, items=self.items)

    def test_rehashed_manifest_with_wrong_predecessor_rejected(self):
        self.stage()
        manifest = json.loads((self.output / "manifest.json").read_bytes())
        manifest["baseline"][OBJECT] = "0" * 64
        write(self.output, "manifest.json", json.dumps(manifest).encode())
        proof = json.loads((self.output / "hunter-item-stage.json").read_bytes())
        proof["item_manifest"] = hash_at(self.output, "manifest.json")
        write(self.output, "hunter-item-stage.json", json.dumps(proof).encode())
        with self.assertRaises(RuntimeError):
            module.verify_replay_candidate(self.output, self.hunter_dir, hunter=self.hunter, items=self.items)

replay = module.load("combined_replay_test", "replay-hunter-item-marks.py")


class ReceiptTest(unittest.TestCase):
    def setUp(self):
        self.manifest, self.binary = "a" * 64, "b" * 64
        self.hunter_checks = {"hunter discovery", "hunter persistence"}
        self.items = self.record(replay.ITEM_CHECKS)
        self.hunter = self.record(self.hunter_checks)

    def record(self, checks):
        return {"status": "passed", "manifest": self.manifest,
                "binary": self.binary, "checks": sorted(checks)}

    def combine(self):
        return replay.combined_receipt(self.items, self.hunter, self.manifest,
                                       self.binary, self.hunter_checks)

    def test_both_exact_receipts_required(self):
        result = self.combine()
        self.assertEqual(set(result["checks"]), replay.ITEM_CHECKS | self.hunter_checks)
        self.assertIn("not authorized", result["activation"])

    def test_hunter_receipt_for_other_binary_refused(self):
        self.hunter["binary"] = "c" * 64
        with self.assertRaises(RuntimeError):
            self.combine()

    def test_wrong_item_manifest_refused(self):
        self.items["manifest"] = "c" * 64
        with self.assertRaises(RuntimeError):
            self.combine()

    def test_duplicate_and_missing_checks_refused(self):
        self.items["checks"][0] = self.items["checks"][1]
        with self.assertRaises(RuntimeError):
            self.combine()

    def test_incomplete_status_refused(self):
        self.hunter["status"] = "failed"
        with self.assertRaises(RuntimeError):
            self.combine()

    def test_extra_hunter_check_refused(self):
        self.hunter["checks"].append("unreviewed")
        with self.assertRaises(RuntimeError):
            self.combine()


activation = module.load("combined_activation_test", "activate-hunter-item-marks.py")


class ActivationTest(unittest.TestCase):
    fake_stage = SuccessorTest.fake_stage
    stage = SuccessorTest.stage

    def setUp(self):
        SuccessorTest.setUp(self)
        self.stage()
        self.replay_dir = self.output.parent / "replay"
        self.helpers = self.output.parent / "helpers"
        self.manifest_sha = hash_at(self.output, "manifest.json")
        self.binary = hash_at(self.output, BINARY)
        self.hunter.CHECKS = {"hunter discovery", "hunter persistence"}
        self.items.party.support.protected_dir = Mock()
        self.items.party.activate = Mock(side_effect=self.fake_activate)
        self.write_receipts()

    def fake_activate(self, candidate, checksum, helpers, **kwargs):
        kwargs["verify_world"](self.live)

    def write_receipts(self):
        for name, checks in (("items", replay.ITEM_CHECKS), ("hunter", self.hunter.CHECKS)):
            write(self.replay_dir, name + "/replay.json",
                  json.dumps({"status": "passed", "manifest": self.manifest_sha,
                              "binary": self.binary, "checks": sorted(checks)}).encode())
        item = json.loads((self.replay_dir / "items/replay.json").read_bytes())
        hunter = json.loads((self.replay_dir / "hunter/replay.json").read_bytes())
        record = replay.combined_receipt(item, hunter, self.manifest_sha, self.binary, self.hunter.CHECKS)
        write(self.replay_dir, "combined-replay.json", json.dumps(record).encode())
        self.receipt_sha = hash_at(self.replay_dir, "combined-replay.json")

    def apply(self):
        activation.activate(self.output, self.hunter_dir, self.replay_dir, self.helpers,
                            self.manifest_sha, self.receipt_sha,
                            staging=module, replay=replay, hunter=self.hunter, items=self.items)

    def test_verified_successor_delegates_to_existing_guarded_installer(self):
        self.apply()
        args, kwargs = self.items.party.activate.call_args
        self.assertEqual(args, (self.output, self.manifest_sha, self.helpers))
        self.assertEqual(kwargs["targets"], TARGETS)
        self.assertEqual(kwargs["baseline_binary"], module.HUNTER_BINARY)
        self.assertEqual(kwargs["journal"], "hunter-item-marks")
        self.assertTrue(kwargs["allow_existing_clans"])
        self.assertEqual(hash_at(self.live, BINARY), module.HUNTER_BINARY)

    def test_wrong_reviewed_manifest_pin_prevents_install(self):
        self.manifest_sha = "0" * 64
        with self.assertRaises(RuntimeError):
            self.apply()
        self.items.party.activate.assert_not_called()

    def test_wrong_reviewed_receipt_pin_prevents_install(self):
        self.receipt_sha = "0" * 64
        with self.assertRaises(RuntimeError):
            self.apply()
        self.items.party.activate.assert_not_called()

    def test_one_replay_receipt_cannot_authorize_both(self):
        write(self.replay_dir, "hunter/replay.json",
              (self.replay_dir / "items/replay.json").read_bytes())
        with self.assertRaises(RuntimeError):
            self.apply()
        self.items.party.activate.assert_not_called()

    def test_rehashed_combined_receipt_still_requires_exact_checks(self):
        path = self.replay_dir / "combined-replay.json"
        record = json.loads(path.read_bytes())
        record["checks"].pop()
        path.write_bytes(json.dumps(record).encode())
        self.receipt_sha = hash_at(self.replay_dir, "combined-replay.json")
        with self.assertRaises(RuntimeError):
            self.apply()
        self.items.party.activate.assert_not_called()

    def test_locked_guard_rejects_live_drift(self):
        write(self.live, GUILD_HELP, b"modified live help")
        with self.assertRaises(RuntimeError):
            self.apply()
        self.items.party.activate.assert_called_once()


if __name__ == "__main__":
    unittest.main()
