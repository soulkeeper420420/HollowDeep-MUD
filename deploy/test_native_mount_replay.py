#!/usr/bin/env python3
"""Offline tests for the mounted native replay driver, not the private game."""
import importlib.util
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("native_flag_replay", HERE / "replay-native-flag-suite.py")
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)
HOME = SimpleNamespace(GUEST="Homeguest", STRANGER="Homestranger")


class SyntheticTranscript:
    """Small, independent state model used to exercise replay assertions."""
    def __init__(self):
        self.clients = set()
        self.process = None
        self.checks = []
        self.policies = {}
        self.players = {
            name: {"room": 2002, "gold": 1000, "charge": 20, "owned": False,
                   "mounted": False, "revision": 0}
            for name in (HOME.GUEST, HOME.STRANGER)
        }
        self.denied_cost = False
        self.failed_reconnect = False

    def fixture(self, operation):
        assert operation == "seed" and self.process is None

    def start(self):
        assert self.process is None
        self.process = SimpleNamespace(poll=lambda: None)

    def stop(self):
        assert not self.clients
        self.process = None

    def login(self, name):
        assert self.process and name not in self.clients
        self.clients.add(name)
        player = self.players[name]
        if player["mounted"]:
            player["revision"] += 1
            if self.failed_reconnect:
                player["charge"] -= 1

    def drop(self, name=None):
        if name is None:
            self.clients.clear()
        else:
            self.clients.remove(name)

    def seed_policy(self, category, key, bits):
        assert self.process is None and not self.clients
        self.policies[category, key] = bits

    def snapshot(self, name):
        p = self.players[name]
        receipts = {}
        if p["owned"]:
            receipts = {key: f"{p['revision']:064x}" for key in replay.MOUNT_RECEIPTS}
        return {"room": p["room"], "gold": p["gold"], "receipts": receipts}

    def command(self, name, command, expected):
        assert name in self.clients
        p = self.players[name]
        if command == "mount buy":
            assert p["room"] == 2002 and not p["owned"]
            p.update(owned=True, gold=p["gold"] - 500, revision=p["revision"] + 1)
            response = "Purchased Horse"
        elif command == "retrieve 1":
            assert p["owned"]
            response = "Horse retrieved"
        elif command == "mount 1":
            assert p["owned"]
            p.update(mounted=True, revision=p["revision"] + 1)
            response = "You mount Horse"
        elif command == "mount status":
            response = f"Horse: Endurance {p['charge']}/20"
        elif command == "mount list":
            response = "1 Horse" if p["owned"] else "No mounts"
        elif command == "save":
            response = "Player saved."
        elif command == "dismount":
            p.update(mounted=False, revision=p["revision"] + 1)
            response = "You dismount Horse"
        elif command in ("north", "go north", "south"):
            north = command.endswith("north")
            assert p["room"] == (2002 if north else 8910)
            dest = 8910 if north else 2002
            edge = f"{p['room']}-{'north' if north else 'south'}"
            blocked = (self.policies.get(("X", edge), 0) & 2 or
                       self.policies.get(("R", str(dest)), 0) & 4)
            if p["mounted"] and blocked:
                if self.denied_cost:
                    p["charge"] -= 1
                response = "Dismount before travelling along this route."
            else:
                p["room"] = dest
                if p["mounted"]:
                    p["charge"] -= 1
                    p["revision"] += 1
                response = "Kista Stable Lane" if north else "Kista Stables and Exercise Yard"
        else:
            raise AssertionError(f"Unexpected command {command}")
        if isinstance(expected, re.Pattern):
            assert expected.search(response), (command, response, expected)
        else:
            assert expected in response, (command, response, expected)
        return response

    def check(self, name, condition):
        assert condition and name not in self.checks
        self.checks.append(name)


class MountedReplayTest(unittest.TestCase):
    def play(self, model):
        with patch.object(replay, "seed_policy", side_effect=lambda actor, *args: actor.seed_policy(*args)):
            replay.play_mounts(model, HOME)

    def test_complete_transcript_and_reconnect_revision(self):
        model = SyntheticTranscript()
        self.play(model)
        self.assertEqual(set(model.checks), replay.MOUNT_CHECKS)
        self.assertEqual(len(model.checks), 4)
        self.assertEqual(model.players[HOME.GUEST]["room"], 8910)
        self.assertFalse(model.players[HOME.GUEST]["mounted"])
        self.assertTrue(model.players[HOME.GUEST]["owned"])
        self.assertEqual(model.players[HOME.GUEST]["gold"], 500)
        self.assertEqual(model.players[HOME.GUEST]["charge"], 19)
        self.assertIsNone(model.process)

    def test_denied_travel_consuming_endurance_is_rejected(self):
        model = SyntheticTranscript()
        model.denied_cost = True
        with self.assertRaisesRegex(RuntimeError, "Denied exit changed"):
            self.play(model)
        self.assertEqual(model.checks, [])

    def test_reconnect_endurance_loss_is_rejected(self):
        model = SyntheticTranscript()
        model.failed_reconnect = True
        with self.assertRaisesRegex(RuntimeError, "Endurance changed on reconnect"):
            self.play(model)
        self.assertEqual(len(model.checks), 1)

    def test_status_parser(self):
        self.assertEqual(replay.endurance("Horse \x1b[32mEndurance: 19/20\x1b[0m HP 99/100"), (19, 20))
        for invalid in ("HP 19/20 MP 20/20", "Endurance 21/20",
                        "Endurance 0/0", "Endurance 19/20 Endurance 18/20"):
            with self.subTest(invalid=invalid), self.assertRaises(RuntimeError):
                replay.endurance(invalid)

    def test_missing_mount_receipts_rejected(self):
        model = SyntheticTranscript()
        model.start()
        model.login(HOME.GUEST)
        with self.assertRaisesRegex(RuntimeError, "Incomplete authoritative mount snapshot"):
            replay.mount_state(model, HOME.GUEST)

    def test_seed_scope_and_native_record_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "hollowdeep-data").mkdir()
            actor = SimpleNamespace(rootfs=root, clients=set(), process=None)
            with patch.object(replay.os, "chown"), patch.object(replay.os, "fchown"):
                replay.seed_policy(actor, "X", "2002-north", 2)
                path = root / "hollowdeep-data/flags-v1/X-2002-north"
                self.assertEqual(path.read_bytes(), b"HDF1X\x02" + bytes(31))
                with self.assertRaises(RuntimeError):
                    replay.seed_policy(actor, "R", "2002", 7)
                actor.clients.add("Homeguest")
                with self.assertRaises(RuntimeError):
                    replay.seed_policy(actor, "X", "2002-north", 0)
                self.assertEqual(path.read_bytes(), b"HDF1X\x02" + bytes(31))


if __name__ == "__main__":
    unittest.main()
