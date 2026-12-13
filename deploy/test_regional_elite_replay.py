#!/usr/bin/env python3
"""Memory-only checks of the bounded exact-binary replay coordinator."""
import copy
import importlib.util
from pathlib import Path
import re
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("elite_replay_guards", HERE / "replay-regional-elites.py")
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)


def state():
    return {"inventory": [{"elite": kind, "node": kind + 1, "prefix": f"{kind:02x}" * 336,
                            "name": replay.PROFILES[kind]["item"], "durability": 97,
                            "maximum_durability": 100, "worn": 1} for kind in range(3)],
            "elite_counts": [1, 1, 1], "object_nodes": 3}


class Guards(unittest.TestCase):
    def scripted(self, responses):
        instance = object.__new__(replay.Replay)
        pending = iter(responses)
        def command(name, line, expected):
            response = next(pending)
            self.assertIn(name, (*replay.SUBJECTS, replay.home.OWNER))
            if isinstance(expected, re.Pattern):
                self.assertRegex(response, expected)
            else:
                self.assertIn(expected, response)
            return response
        instance.command = command
        return instance

    def test_fixed_fixture_allowlist_and_mutation_classification(self):
        cases = (("elite-setup", (), True), ("elite-reset", ("all",), True),
                 ("elite-player", (replay.home.GUEST, "observe", "hub"), True),
                 ("elite-witness", ("moat",), True),
                 ("elite-player-state", (replay.home.OWNER,), False),
                 ("elite-room", ("captain",), False))
        for operation, arguments, mutation in cases:
            self.assertEqual(replay.fixture_arguments(operation, arguments), ((operation, *arguments), mutation))

    def test_unknown_fixture_identities_paths_and_extra_arguments_refused(self):
        cases = (("elite-setup", ("/srv/hollowdeep/world",)),
                 ("elite-player", (replay.home.OWNER, "fast", "hub")),
                 ("elite-player", ("Someone", "fast", "hub")),
                 ("elite-player", (replay.home.GUEST, "admin", "hub")),
                 ("elite-player", (replay.home.GUEST, "fast", "../player")),
                 ("elite-player-state", (replay.home.GUEST, "edit")),
                 ("elite-room", ("/srv/hollowdeep/world",)), ("spawn", ("800",)))
        for operation, arguments in cases:
            with self.subTest(operation=operation, arguments=arguments), self.assertRaises(RuntimeError):
                replay.fixture_arguments(operation, arguments)

    def test_worn_native_items_keep_their_complete_stable_prefixes(self):
        saved = state()
        result = replay.regional_items(saved)
        self.assertEqual(result, tuple((kind, f"{kind:02x}" * 336) for kind in range(3)))
        saved["inventory"].reverse()
        self.assertEqual(replay.regional_items(saved), result)

    def test_corrupted_gear_counts_nodes_prefixes_and_definitions_refused(self):
        updates = (("elite_counts", [2, 1, 1]), ("object_nodes", 2))
        for key, value in updates:
            saved = state(); saved[key] = value
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                replay.regional_items(saved)
        for key, value in (("prefix", "00" * 335), ("prefix", "x" * 672), ("elite", 3),
                           ("elite", True), ("name", "Some Other Knife"),
                           ("durability", 101), ("maximum_durability", 101), ("node", 2)):
            saved = state(); saved["inventory"][0][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(RuntimeError):
                replay.regional_items(saved)

    def test_fresh_windup_requires_two_real_turns_before_telegraph(self):
        turns = "Old Moatback hit you for 8 damage.\nOld Moatback missed you.\n"
        self.assertTrue(replay.fresh_windup(turns + replay.TELEGRAPH))
        self.assertTrue(replay.fresh_windup((turns + replay.TELEGRAPH).replace(" ", "\n")))
        self.assertFalse(replay.fresh_windup(replay.TELEGRAPH))
        self.assertFalse(replay.fresh_windup("Old Moatback missed you.\n" + replay.TELEGRAPH))
        self.assertFalse(replay.fresh_windup(replay.LUNGE + turns + replay.TELEGRAPH))
        self.assertFalse(replay.fresh_windup(turns))

    def test_cast_accepts_singular_native_cooldown_and_bounds_retries(self):
        instance = self.scripted(("Please wait 1 more second.", "You cast a light spell."))
        with patch.object(replay.time, "sleep") as sleep:
            self.assertIn("You cast", instance.cast_elite(replay.home.GUEST, "light", "You cast a light spell."))
        sleep.assert_called_once_with(1.15)
        instance = self.scripted(("Please wait 11 more seconds.",))
        with self.assertRaisesRegex(RuntimeError, "cooldown"):
            instance.cast_elite(replay.home.GUEST, "light", "You cast a light spell.")

    def test_hit_preserves_missed_turns_and_accepts_singular_cooldown(self):
        instance = self.scripted(("Please wait 1 more second.",
                                  "You missed.\nOld Moatback hit you for 8 damage.",
                                  "Old Moatback missed you.\nYou hit for 6 damage."))
        with patch.object(replay.time, "sleep"):
            response = instance.hit_elite(replay.home.GUEST, "moat")
        self.assertIn("Please wait 1 more second.", response)
        self.assertIn("You missed.", response)
        self.assertEqual(len(replay.NATIVE_TURN.findall(response)), 2)
        self.assertIn("You hit for 6 damage.", response)

    def test_attack_refuses_missing_target_and_unbounded_cooldown(self):
        for response in ("You don't see that here.", "Please wait 40 more seconds."):
            instance = self.scripted((response,))
            with self.subTest(response=response), self.assertRaises(RuntimeError):
                instance.hit_elite(replay.home.GUEST, "moat")

    def test_flee_accepts_failure_and_singular_cooldown_before_real_departure(self):
        instance = self.scripted(("You failed to escape!", "Please wait 1 more second.", "You run like a chicken."))
        instance.locations = {replay.home.GUEST: "moat"}
        with patch.object(replay.time, "sleep"):
            response = instance.flee_elite(replay.home.GUEST)
        self.assertEqual(instance.locations[replay.home.GUEST], "hub")
        self.assertIn("You failed to escape!", response)

    def test_native_corpse_requires_exact_identity_and_one_id(self):
        corpse = "Cramped Sewer Alcove\nThe corpse of Guttermaw Broodmother lies here. [corpse 17]\n"
        instance = self.scripted((corpse, "The corpse crumbles and its loot falls to the ground.",
                                  "No such corpse is here."))
        instance.release_corpse(replay.home.BUYER, "brood")
        for visible in ("Cramped Sewer Alcove\nThe corpse of rat lies here. [corpse 17]\n", corpse * 2):
            instance = self.scripted((visible,))
            with self.subTest(visible=visible), self.assertRaises(RuntimeError):
                instance.release_corpse(replay.home.BUYER, "brood")

    def test_exact_check_inventory_rejects_duplicates_and_unrelated_claims(self):
        instance = object.__new__(replay.Replay)
        instance.checks = []
        with patch("builtins.print"):
            instance.check(replay.stage.LOOT_CHECK, True)
        for name, condition in ((replay.stage.LOOT_CHECK, True), ("invented pass", True),
                                (replay.stage.PERSISTENCE_CHECK, False)):
            with self.subTest(name=name), self.assertRaises(RuntimeError):
                instance.check(name, condition)
        self.assertEqual(instance.checks, [replay.stage.LOOT_CHECK])

    def test_bounty_progress_preserves_every_field_except_native_assets_and_travel(self):
        before = {"room": 2, "gold": 100, "experience": 123, "completed": 2, "reputation": 10,
                  "active_id": 0, "progress": 0, "regional_standing": [10, 0, 0]}
        after = copy.deepcopy(before)
        after.update(room=256, gold=125, experience=233)
        self.assertEqual(replay.stable_bounty(before), replay.stable_bounty(after))
        after["completed"] += 1
        self.assertNotEqual(replay.stable_bounty(before), replay.stable_bounty(after))

    def test_discovery_compares_files_inside_read_window_and_saves_semantic_assets(self):
        instance = object.__new__(replay.Replay)
        events = []
        instance.clients = {name: name for name in replay.SUBJECTS}
        instance.start = lambda: events.append("start")
        instance.login = lambda name: events.append("login:" + name)
        instance.drop = lambda: events.append("drop")
        instance.stop = lambda: events.append("stop")
        instance.command = lambda name, line, expected: events.append(line + ":" + name)
        instance.elite_assets = lambda name: {"gold": 1, "objects": ("same",)}
        instance.bounty_state = lambda name: {"room": 2, "completed": 2}
        def files():
            events.append("files")
            return {"player/fixed-synthetic": "same"}
        instance.hunter_files = files
        instance.check = lambda name, passed: events.append("checked:" + str(passed))
        with patch.object(replay.journal, "wrapped_command", side_effect=lambda *args, **kwargs: events.append("guide")):
            instance.run_elite_discovery()
        first, last = [i for i, event in enumerate(events) if event == "files"]
        self.assertEqual(sum(event.startswith("save:") for event in events[:first]), 3)
        self.assertNotIn("save:" + replay.home.GUEST, events[first:last + 1])
        self.assertEqual(sum(event.startswith("save:") for event in events[last + 1:]), 3)
        self.assertIn("checked:True", events)


if __name__ == "__main__":
    unittest.main()
