#!/usr/bin/env python3
"""Offline tests for exact targeted Mirror Images source and activation gates."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


replay = load("mirror_replay", "replay-mirror-target.py")
activation = load("mirror_activation", "activate-mirror-target.py")
ward = load("mirror_patch", "mirror-target.py")
fixtures = load("ward_fixture", "test-mirror-target.py")
BINARY = "src_3.00/frp.new"
MAGIC = "src_3.00/magic1.c"
OTHER = "src_3.00/combat.c"
HELP = replay.HELP
TARGETS = {BINARY, MAGIC, HELP}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write(directory, name, data):
    path = directory / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def hash_at(directory, name):
    path = directory / name
    return digest(path.read_bytes()) if path.is_file() else None


def snapshot(directory):
    return {path.name: path.read_bytes() for path in (directory / "src_3.00").glob("*.c")}


def hashes(data):
    return {"src_3.00/" + name: digest(raw) for name, raw in data.items()}


def inventory(directory):
    return {name: hash_at(directory, name) for name in TARGETS}


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        root = Path(scratch.name)
        self.old, self.new, self.live, self.receipts, self.helpers = (
            root / name for name in ("old", "new", "live", "receipts", "helpers"))
        old_help = (b"Five images each absorb one monster melee hit.\nMP cost: 30\n"
                    b"Syntax: cast mirror-images\nDuration: 60 seconds. Ends on death or disconnect.\n")
        for directory in (self.old, self.live):
            for name, raw in ((MAGIC, fixtures.fixture().encode("latin-1")),
                              (OTHER, b"unchanged combat"), (BINARY, b"old ELF"),
                              (HELP, old_help)):
                write(directory, name, raw)
        self.baseline = {"candidate": inventory(self.old),
                         "candidate_source_inputs": hashes(snapshot(self.old))}
        raw = json.dumps(self.baseline).encode()
        write(self.old, "manifest.json", raw)
        self.old_pin = digest(raw)
        for name, raw in ward.transform(snapshot(self.old)).items():
            write(self.new, "src_3.00/" + name, raw)
        write(self.new, BINARY, b"new ELF")
        write(self.new, HELP, ward.transform_help(old_help.decode("latin-1")).encode("latin-1"))
        self.manifest = {"baseline": inventory(self.old), "candidate": inventory(self.new),
                         "candidate_source_inputs": hashes(snapshot(self.new)),
                         "mirror_target": True, "mirror5": True, "rooms": {},
                         "predecessor_manifest": self.old_pin}
        self.save_manifest()
        self.receipt = {"status": "passed", "manifest": self.new_pin,
                        "binary": hash_at(self.new, BINARY), "checks": sorted(replay.CHECKS),
                        "activation": "separate review required"}
        self.save_receipt()
        self.native = SimpleNamespace(
            BINARY=BINARY, validate_binary=Mock(),
            sources=SimpleNamespace(snapshot_source=snapshot, source_hashes=hashes),
            party=SimpleNamespace(hash_at=hash_at,
                                  support=SimpleNamespace(digest=digest, regular=lambda path: path.read_bytes(),
                                                          protected_dir=Mock()),
                                  activate=Mock(side_effect=self.fake_activate)))
        original = replay.load
        override = patch.object(replay, "load", side_effect=lambda name, filename:
                                self.native if filename == "stage-item-marks.py" else original(name, filename))
        override.start()
        self.addCleanup(override.stop)

    def save_manifest(self):
        raw = json.dumps(self.manifest).encode()
        write(self.new, "manifest.json", raw)
        self.new_pin = digest(raw)

    def save_receipt(self):
        raw = json.dumps(self.receipt).encode()
        write(self.receipts, "mirror-target-replay.json", raw)
        self.receipt_pin = digest(raw)

    def verify(self):
        return activation.verify_release(self.new, self.old, self.receipts, self.new_pin,
                                         self.old_pin, self.receipt_pin, replay=replay, native=self.native)

    def fake_activate(self, candidate, checksum, helpers, **kwargs):
        kwargs["verify_world"](self.live)

    def apply(self):
        activation.activate(self.new, self.old, self.receipts, self.helpers, self.new_pin,
                            self.old_pin, self.receipt_pin, replay=replay, native=self.native)

    def test_exact_proofs_verify_without_installing(self):
        self.assertEqual(self.verify(), (self.manifest, self.baseline))
        self.native.party.activate.assert_not_called()
        self.native.validate_binary.assert_called_once_with(self.new / BINARY, self.old / BINARY)

    def test_exact_proofs_delegate_to_locked_installer(self):
        self.apply()
        args, kwargs = self.native.party.activate.call_args
        self.assertEqual(args, (self.new, self.new_pin, self.helpers))
        self.assertEqual(kwargs["targets"], TARGETS)
        self.assertEqual(kwargs["baseline_binary"], self.baseline["candidate"][BINARY])
        self.assertEqual(kwargs["journal"], "mirror-target")
        self.assertTrue(kwargs["allow_existing_clans"])
        self.assertEqual(hash_at(self.live, BINARY), self.baseline["candidate"][BINARY])

    def test_bad_pin_blocks_activation(self):
        for field in ("old_pin", "new_pin", "receipt_pin"):
            original = getattr(self, field)
            with self.subTest(field=field):
                setattr(self, field, "0" * 64)
                with self.assertRaises(RuntimeError):
                    self.apply()
                self.native.party.activate.assert_not_called()
                setattr(self, field, original)

    def test_missing_duplicate_or_wrong_receipt_checks_rejected(self):
        original = self.receipt["checks"]
        for checks in (original[:-1], original + original[:1], ["unreviewed"] * len(original)):
            with self.subTest(checks=checks):
                self.receipt["checks"] = checks
                self.save_receipt()
                with self.assertRaisesRegex(RuntimeError, "every required check"):
                    self.apply()
                self.native.party.activate.assert_not_called()

    def test_wrong_executable_receipt_rejected(self):
        self.receipt["binary"] = "0" * 64
        self.save_receipt()
        with self.assertRaisesRegex(RuntimeError, "exact candidate"):
            self.apply()
        self.native.party.activate.assert_not_called()

    def test_rehashed_unreviewed_source_rejected(self):
        write(self.new, MAGIC, (self.new / MAGIC).read_bytes() + b"\n/* unauthorized */")
        self.manifest["candidate"] = inventory(self.new)
        self.manifest["candidate_source_inputs"] = hashes(snapshot(self.new))
        self.save_manifest()
        self.receipt["manifest"] = self.new_pin
        self.save_receipt()
        with self.assertRaisesRegex(RuntimeError, "reviewed ward transformation"):
            self.apply()
        self.native.party.activate.assert_not_called()

    def test_rehashed_unreviewed_spell_help_rejected(self):
        write(self.new, HELP, b"wrong spell help")
        self.manifest["candidate"] = inventory(self.new)
        self.save_manifest()
        self.receipt["manifest"] = self.new_pin
        self.save_receipt()
        with self.assertRaisesRegex(RuntimeError, "reviewed ward transformation"):
            self.apply()
        self.native.party.activate.assert_not_called()

    def test_locked_live_source_drift_rejected(self):
        write(self.live, OTHER, b"changed combat")
        with self.assertRaisesRegex(RuntimeError, "Live source inventory"):
            self.apply()
        self.native.party.activate.assert_called_once()

    def test_locked_live_help_drift_rejected(self):
        write(self.live, HELP, b"changed live help")
        with self.assertRaisesRegex(RuntimeError, "reviewed world files"):
            self.apply()
        self.native.party.activate.assert_called_once()

    def test_locked_receipt_drift_rejected(self):
        def changed_receipt(*args, **kwargs):
            self.receipt["status"] = "failed"
            self.save_receipt()
            kwargs["verify_world"](self.live)
        self.native.party.activate.side_effect = changed_receipt
        # The closure has retained the original reviewed receipt pin.
        with self.assertRaisesRegex(RuntimeError, "reviewed checksum"):
            self.apply()


if __name__ == "__main__":
    unittest.main()
