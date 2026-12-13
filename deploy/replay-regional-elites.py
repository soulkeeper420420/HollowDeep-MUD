#!/usr/bin/env python3
"""Replay named encounters in the exact candidate's disposable native world."""
import argparse
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import time
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


previous = load("regional_elite_previous_replay", "replay-hunter-services.py")
stage = load("regional_elite_stage", "stage-regional-elites.py")
home, isolation, journal = previous.home, previous.isolation, previous.journal
SUBJECTS = (home.GUEST, home.STRANGER, home.BUYER)
FIXTURE = HERE / "regional-elite-fixture.c"
WORLD = stage.HELP | stage.WORLD_TARGETS
MAX_DEATH_SAMPLES = 120
PROFILES = (
    {"kind": "brood", "name": "Guttermaw Broodmother", "key": "guttermaw", "room": 256,
     "place": "Cramped Sewer Alcove", "direction": "north", "hp": 90, "level": 5, "xp": 110,
     "item": "Gutterfang Knife", "item_key": "gutterfang"},
    {"kind": "captain", "name": "Ironbanner Captain", "key": "ironbanner", "room": 3042,
     "place": "Goblin Meeting Room", "direction": "east", "hp": 160, "level": 8, "xp": 250,
     "item": "Ironbanner Buckler", "item_key": "buckler"},
    {"kind": "moat", "name": "Old Moatback", "key": "moatback", "room": 2058,
     "place": "Moat Around the Kista Towers", "direction": "south", "hp": 210, "level": 10, "xp": 400,
     "item": "Moatscale Boots", "item_key": "moatscale"},
    {"kind": "control", "name": "giant rat", "key": "rat", "room": 200,
     "place": "giant rat", "direction": "west", "hp": 96, "level": 1, "xp": 100},
)
PROFILE_BY_KIND = {row["kind"]: row for row in PROFILES}
TELEGRAPH = "Old Moatback lowers his head and gathers himself for a crushing lunge."
LUNGE = "Old Moatback's crushing lunge lands."
FRENZY = "Guttermaw Broodmother bares her fangs in a desperate frenzy."
GUARD_OPEN = "Ironbanner Captain's shield arm falters, leaving his guard open."
NATIVE_TURN = re.compile(r"Old Moatback (?:hit you for \d+ damage\.|missed you\.)", re.I)
DEATH = re.compile(r"You killed\s+", re.I)


def fixture_arguments(operation, arguments):
    """Bound every fixture call before starting a child inside the jail."""
    arguments = tuple(arguments)
    if operation == "elite-player-state" and len(arguments) == 1 and arguments[0] in (*SUBJECTS, home.OWNER):
        return (operation, *arguments), False
    if operation == "elite-room" and len(arguments) == 1 and arguments[0] in PROFILE_BY_KIND:
        return (operation, *arguments), False
    if operation == "elite-setup" and not arguments:
        return (operation,), True
    if operation == "elite-reset" and len(arguments) == 1 and arguments[0] in (*PROFILE_BY_KIND, "all"):
        return (operation, *arguments), True
    places = ("keep", "hub", *PROFILE_BY_KIND)
    if operation == "elite-witness" and len(arguments) == 1 and arguments[0] in places:
        return (operation, *arguments), True
    if (operation == "elite-player" and len(arguments) == 3 and arguments[0] in SUBJECTS and
            arguments[1] in ("observe", "counter", "fast", "recover") and arguments[2] in places):
        return (operation, *arguments), True
    raise RuntimeError("Unreviewed regional elite fixture operation or identity")


def regional_items(state):
    """Validate the native inspector's stable prefixes and exact item counts."""
    try:
        objects = state["inventory"]
        counts = state["elite_counts"]
        if (not isinstance(objects, list) or len(objects) > 80 or
                len(counts) != 3 or any(type(n) is not int or n < 0 for n in counts)):
            raise ValueError
        observed, nodes, regional = [0, 0, 0], set(), []
        for item in objects:
            kind, node, prefix = item["elite"], item["node"], item["prefix"]
            if (type(kind) is not int or kind not in (-1, 0, 1, 2) or type(node) is not int or
                    node < 1 or node in nodes or not isinstance(prefix, str) or
                    not re.fullmatch(r"[0-9a-f]{672}", prefix)):
                raise ValueError
            nodes.add(node)
            if kind >= 0:
                if (item["name"] != PROFILES[kind]["item"] or item["maximum_durability"] != 100 or
                        type(item["durability"]) is not int or not 0 <= item["durability"] <= 100):
                    raise ValueError
                observed[kind] += 1
                regional.append((kind, prefix))
        if observed != counts or state["object_nodes"] != len(objects):
            raise ValueError
        return tuple(sorted(regional))
    except (KeyError, TypeError, ValueError):
        raise RuntimeError("The regional gear inspector returned an inconsistent native object tree") from None


def stable_bounty(record):
    # Native kills earn XP and ordinary gold; travel changes the saved room.
    return {key: value for key, value in record.items() if key not in ("room", "gold", "experience")}


def fresh_windup(text):
    text = journal.journal_text(text)
    if TELEGRAPH not in text:
        return False
    prefix = text.split(TELEGRAPH, 1)[0]
    return LUNGE not in prefix and len(NATIVE_TURN.findall(prefix)) >= 2


class Replay(previous.Replay):
    def check(self, name, condition):
        if name not in stage.CHECKS or name in self.checks:
            raise RuntimeError("Unexpected or duplicate regional elite check: " + name)
        if not condition:
            raise RuntimeError(name)
        self.checks.append(name)
        print("PASS:", name, flush=True)

    def elite_fixture(self, operation, *arguments):
        command, mutation = fixture_arguments(operation, arguments)
        with self.mutation_window() if mutation else contextlib.nullcontext():
            result = subprocess.run(["/bin/ownership-fixture", *command], cwd=self.rootfs,
                                    text=True, capture_output=True, timeout=15,
                                    env=isolation.child_environment(), preexec_fn=isolation.jail(self.rootfs))
        if result.returncode:
            detail = result.stderr[-1200:].replace(self.password, "[redacted]")
            raise RuntimeError("Regional elite fixture failed: " + detail)
        data = json.loads(result.stdout)
        if not isinstance(data, dict):
            raise RuntimeError("Regional elite fixture returned a non-object")
        return data

    def elite_state(self, name):
        state = self.elite_fixture("elite-player-state", name)
        regional_items(state)
        return state

    def elite_assets(self, name):
        saved = self.elite_state(name)
        keys = ("gold", "experience", "class", "level", "quests", "proficiency", "realm",
                "roster", "home", "claims", "receipts")
        return {**{key: saved[key] for key in keys},
                "objects": sorted(item["prefix"] for item in saved["inventory"])}

    def start_elites(self):
        self.start()
        self.locations = {}
        for name in SUBJECTS:
            self.login(name)
            number = self.elite_state(name)["room"]
            self.locations[name] = next((p["kind"] for p in PROFILES if p["room"] == number), None)
            if number == 2:
                self.locations[name] = "hub"
            if self.locations[name] is None:
                raise RuntimeError("A synthetic elite combatant is outside the reviewed fixture rooms")
        # The native caretaker prompt is intentionally different from a mortal
        # HP prompt. Only the fixed, isolated witness can use this path.
        name = home.OWNER
        prompt = re.compile("(?:" + home.PROMPT.pattern + r")|^: ", re.MULTILINE)
        client = home.telnet.connect(self.port, self.process, [self.password], prompt_pattern=prompt)
        self.clients[name] = client
        client.read_until("Please enter name: ", label="elite witness login")
        client.send(name)
        client.read_until("Please enter password: ", label="elite witness password")
        client.send(self.password)
        client.read_until(prompt, label="elite witness entry")
        number = self.elite_state(name)["room"]
        self.locations[name] = next((p["kind"] for p in PROFILES if p["room"] == number), None)
        if number == 2:
            self.locations[name] = "hub"
        if self.locations[name] is None:
            raise RuntimeError("The synthetic elite witness is outside the reviewed fixture rooms")
        for player in SUBJECTS[:2]:
            self.command(player, "remove all", re.compile(r"You remove |You aren't wearing anything"))
            self.command(player, "save", "Player saved.")
            if any(item["worn"] for item in self.elite_state(player)["inventory"]):
                raise RuntimeError("The controlled barehand combatant still has readied equipment")

    def finish_elites(self):
        for name in tuple(self.clients):
            self.command(name, "save", "Player saved.")
        self.drop()
        self.stop()

    def elite_crash(self):
        # Crash the owned synthetic child before closing sockets. Closing them
        # first would test departure cancellation rather than saved restoration.
        if self.process is None or self.process.poll() is not None:
            raise RuntimeError("The isolated elite server is not running")
        os.killpg(self.process.pid, signal.SIGKILL)
        self.process.wait(timeout=5)
        for client in self.clients.values():
            client.close()
        self.clients.clear()
        self.process = None

    def move_elite(self, name, destination):
        current = self.locations[name]
        if current == destination:
            return ""
        response = ""
        if current != "hub":
            response += self.bounty_move(name, "west", "bounty board")
            self.locations[name] = "hub"
        if destination != "hub":
            profile = PROFILE_BY_KIND[destination]
            response += self.bounty_move(name, profile["direction"], profile["place"])
            self.locations[name] = destination
        return response

    def cast_elite(self, name, spell, expected):
        wanted = journal.wrapped_expectation(expected)
        pattern = re.compile(wanted.pattern + r"|spell fail|spell fizzle|Please wait \d+ more seconds?", re.I)
        for _ in range(12):
            response = self.command(name, "cast " + spell, pattern)
            if wanted.search(response):
                return response
            wait = re.search(r"Please wait (\d+) more seconds?", response)
            delay = int(wait.group(1)) if wait else 3
            if delay > 10:
                raise RuntimeError("Unexpected native casting cooldown")
            time.sleep(delay + 0.15)
        raise RuntimeError("The bounded native spell did not land: " + spell)

    def light_elites(self, *names):
        for name in names:
            self.cast_elite(name, "light", "You cast a light spell.")

    def hit_elite(self, name, kind):
        profile = PROFILE_BY_KIND[kind]
        accepted = re.compile(r"You hit for \d+ damage\.|You missed\.|Please wait \d+ more seconds?|"
                              r"You don't see that here\.|You cannot harm|No killing allowed")
        transcript = ""
        for _ in range(32):
            response = self.command(name, "attack " + profile["key"], accepted)
            transcript += response
            if re.search(r"You hit for \d+ damage\.", response):
                return transcript
            wait = re.search(r"Please wait (\d+) more seconds?", response)
            if wait:
                delay = int(wait.group(1))
                if delay > 10:
                    raise RuntimeError("Unexpected native physical cooldown")
                time.sleep(delay + 0.15)
            elif "You missed." in response:
                time.sleep(3.1)
            else:
                raise RuntimeError("The real encounter could not be attacked: " + response[-500:])
        raise RuntimeError("The native physical attack never hit within its retry bound")

    def room_monster(self, kind, *, full=False):
        self.move_elite(home.OWNER, kind)
        self.command(home.OWNER, "*save", "Ok.")
        saved = self.elite_fixture("elite-room", kind)
        profile = PROFILE_BY_KIND[kind]
        monsters = saved.get("monsters", [])
        if (saved.get("saved_only") is not True or saved.get("room") != profile["room"] or
                len(monsters) != 1 or not monsters[0].get("profile_matches") or
                monsters[0].get("permanent") != 1 or
                any(monsters[0].get(key) != profile[value] for key, value in (
                    ("name", "name"), ("maximum_hp", "hp"), ("level", "level"), ("experience", "xp"))) or
                not 0 < monsters[0].get("hp", 0) <= profile["hp"] or
                (full and monsters[0]["hp"] != profile["hp"])):
            raise RuntimeError("The naturally spawned or restored encounter differs from its real template")
        return monsters[0]

    def wait_notice(self, name, notice, accumulated="", timeout=40):
        if notice in journal.journal_text(accumulated):
            return accumulated
        return accumulated + self.clients[name].read_until(
            journal.wrapped_expectation(notice), label="regional elite phase", timeout=timeout)

    def prepare_combat(self, *, hero_mode="observe", reset="all"):
        if self.clients or self.process is not None:
            raise RuntimeError("Elite setup must follow the completed stopped predecessor replay")
        self.elite_fixture("elite-reset", reset)
        for name in SUBJECTS:
            self.elite_fixture("elite-player", name, hero_mode if name == home.GUEST else "observe", "hub")
        self.elite_fixture("elite-witness", "hub")
        self.start_elites()

    def run_elite_discovery(self):
        self.start()
        for name in SUBJECTS:
            self.login(name)
        # Native login can equip carried armor and normalize ordinary saved
        # fields. Establish a persisted baseline before opening the read-only
        # command window; explicit saves are never part of that window.
        for name in SUBJECTS:
            self.command(name, "save", "Player saved.")
        assets = {name: self.elite_assets(name) for name in SUBJECTS}
        records = {name: self.bounty_state(name) for name in SUBJECTS}
        files = self.hunter_files()
        guide = ("NAMED REGIONAL ELITES", *(p["name"] for p in PROFILES[:3]),
                 *(p["place"] for p in PROFILES[:3]))
        for name in (home.GUEST, home.BUYER):
            for line, expected in (("elites", guide), ("elite", guide),
                                   ("help elites", "ELITES (alias: elite)"),
                                   ("help elite", "ELITES (alias: elite)"),
                                   ("help search elites", "elites"),
                                   ("hcommands", "Regional elite field notes: elites | help elites"),
                                   ("elites claim", "Usage: elites (alias: elite)"),
                                   ("elite " + home.STRANGER, "Usage: elites (alias: elite)")):
                journal.wrapped_command(self.clients[name], line, expected,
                                        paginate=line.startswith("help "), empty_page_eof=True)
        observed_files = self.hunter_files()
        changed_paths = sorted(path for path in set(files) | set(observed_files)
                               if files.get(path) != observed_files.get(path))
        if changed_paths:
            raise RuntimeError("Elite guide reads changed saved files: " + ", ".join(changed_paths))
        for name in SUBJECTS:
            self.command(name, "save", "Player saved.")
        for name in SUBJECTS:
            after_assets, after_record = self.elite_assets(name), self.bounty_state(name)
            changed_assets = sorted(key for key in set(assets[name]) | set(after_assets)
                                    if assets[name].get(key) != after_assets.get(key))
            changed_record = sorted(key for key in set(records[name]) | set(after_record)
                                    if records[name].get(key) != after_record.get(key))
            if changed_assets or changed_record:
                raise RuntimeError("Elite guide save changed " + name + " fields: assets=" +
                                   ",".join(changed_assets) + "; bounty=" + ",".join(changed_record))
        self.check(stage.DISCOVERY_CHECK, True)
        self.drop()
        self.stop()

    def run_elite_thresholds(self):
        hero = home.GUEST
        self.prepare_combat()
        self.move_elite(hero, "brood")
        self.room_monster("brood", full=True)
        transcript = self.cast_elite(hero, "harm guttermaw", "Your harm hits")
        for _ in range(12):
            if self.room_monster("brood")["hp"] <= 45:
                break
            transcript += self.hit_elite(hero, "brood")
            if DEATH.search(transcript):
                raise RuntimeError("The controlled broodmother phase was killed prematurely")
        else:
            raise RuntimeError("The broodmother did not reach her bounded wounded phase")
        self.wait_notice(hero, FRENZY, transcript)
        response = self.clients[hero].read_until(re.compile(r"Guttermaw Broodmother hit you for (\d+) damage\.", re.I),
                                                label="broodmother frenzy bite", timeout=35)
        bite = int(re.findall(r"Guttermaw Broodmother hit you for (\d+) damage\.", response, re.I)[-1])
        if not 4 <= bite <= 11:
            raise RuntimeError("The native frenzy bite exceeded its declared bounded damage")
        self.finish_elites()

        self.prepare_combat()
        self.light_elites(hero)
        self.move_elite(hero, "captain")
        initial = self.room_monster("captain", full=True)["hp"]
        physical = self.hit_elite(hero, "captain")
        match = re.search(r"braces his shield, stopping (\d+) damage", journal.journal_text(physical))
        dealt = int(re.findall(r"You hit for (\d+) damage", physical)[-1])
        if not match or int(match.group(1)) != min(5, (dealt + int(match.group(1))) // 4):
            raise RuntimeError("The captain's physical guard did not absorb its bounded share")
        before_magic = self.room_monster("captain")["hp"]
        if initial - before_magic != dealt or before_magic <= 80:
            raise RuntimeError("The first guarded native hit changed unexpected health")
        magic = self.cast_elite(hero, "harm ironbanner", "Your harm hits")
        harm = re.search(r"Your harm hits .*? for (\d+) damage", journal.journal_text(magic), re.I)
        after_magic = self.room_monster("captain")["hp"]
        if not harm or "braces his shield" in magic or before_magic - after_magic != int(harm.group(1)):
            raise RuntimeError("Native spell damage incorrectly used the physical shield guard")
        transcript = magic
        for _ in range(20):
            if self.room_monster("captain")["hp"] <= 80:
                break
            transcript += self.hit_elite(hero, "captain")
        else:
            raise RuntimeError("The captain did not open his guard after becoming wounded")
        self.wait_notice(hero, GUARD_OPEN, transcript)
        if "braces his shield" in self.hit_elite(hero, "captain"):
            raise RuntimeError("The captain retained his physical guard below half health")
        self.finish_elites()

    def run_elite_wards(self):
        hero = home.GUEST
        self.prepare_combat()
        self.cast_elite(hero, "mana-shield", "You invoke mana-shield")
        self.move_elite(hero, "moat")
        self.room_monster("moat", full=True)
        opened = self.hit_elite(hero, "moat")
        self.wait_notice(hero, TELEGRAPH, opened)
        lunge = self.wait_notice(hero, LUNGE, timeout=55)
        lunge += self.clients[hero].read_until(re.compile(r"Old Moatback hit you for \d+ damage\.", re.I),
                                              label="warded crushing lunge", timeout=12)
        text = journal.journal_text(lunge).split(LUNGE, 1)[1]
        shield = re.search(r"Mana Shield absorbs (\d+) damage for (\d+) MP", text)
        hit = re.search(r"Old Moatback hit you for (\d+) damage", text, re.I)
        if (not shield or not hit or shield.group(1) != shield.group(2) or
                int(shield.group(1)) != (int(shield.group(1)) + int(hit.group(1))) // 3 or
                not 1 <= int(shield.group(1)) <= 6):
            raise RuntimeError("The elite lunge did not pass through the existing Mana Shield")
        self.cast_elite(hero, "mirror-images", "You invoke mirror-images")
        images = self.wait_notice(hero, LUNGE, timeout=55)
        images += self.clients[hero].read_until("A mirror image shatters.", label="elite lunge mirror absorption", timeout=12)
        after = journal.journal_text(images).split(LUNGE, 1)[1]
        if "Mana Shield absorbs" in after or re.search(r"Old Moatback hit you for", after, re.I):
            raise RuntimeError("A mirror-absorbed elite hit reached a later damage layer")
        self.check(stage.SPAWN_CHECK, True)
        self.check(stage.DEFENSE_CHECK, True)
        self.finish_elites()

    def flee_elite(self, name):
        accepted = re.compile(r"You run like a chicken\.|You failed to escape!|Please wait \d+ more seconds?")
        transcript = ""
        for _ in range(12):
            response = self.command(name, "flee", accepted)
            transcript += response
            if "You run like a chicken." in response:
                self.locations[name] = "hub"
                return transcript
            wait = re.search(r"Please wait (\d+) more seconds?", response)
            if wait:
                delay = int(wait.group(1))
                if delay > 10:
                    raise RuntimeError("Unexpected native flee cooldown")
                time.sleep(delay + 0.1)
        raise RuntimeError("The synthetic mortal could not flee through the sole ordinary exit")

    def run_elite_cancellation(self):
        hero, ally, _ = SUBJECTS
        self.prepare_combat()
        self.move_elite(hero, "moat")
        self.room_monster("moat", full=True)
        self.hit_elite(hero, "moat")
        self.wait_notice(hero, TELEGRAPH)
        self.flee_elite(hero)
        self.command(hero, "elites", "Use help elites for combat and drop rules.")
        returned = self.move_elite(hero, "moat")
        # Native enmity can survive a retreat; re-entering itself may restart
        # attacks. No fixture touches its enemy list or pending combat state.
        returned += self.hit_elite(hero, "moat")
        returned = self.wait_notice(hero, TELEGRAPH, returned)
        if not fresh_windup(returned):
            raise RuntimeError("A fled-from windup resumed without two fresh ordinary turns")
        # Native add_enm_crt moves a newly attacking player to the front. Keep
        # the first player present so this tests retargeting independently of
        # the departure hook already exercised above.
        retargeted = self.move_elite(ally, "moat")
        retargeted += self.hit_elite(ally, "moat")
        retargeted = self.wait_notice(ally, TELEGRAPH, retargeted)
        if not fresh_windup(retargeted):
            raise RuntimeError("Retargeting inherited the previous adventurer's windup")
        self.finish_elites()

        self.prepare_combat()
        self.move_elite(hero, "moat")
        self.room_monster("moat", full=True)
        self.command(hero, "save", "Player saved.")
        self.command(home.OWNER, "save", "Player saved.")
        self.hit_elite(hero, "moat")
        self.wait_notice(hero, TELEGRAPH)
        deadline = time.monotonic() + 3
        self.command(home.OWNER, "*save", "Ok.")
        self.elite_crash()
        if time.monotonic() >= deadline:
            raise RuntimeError("The isolated crash missed the observed three-second windup window")
        saved = self.elite_fixture("elite-room", "moat")
        if len(saved["monsters"]) != 1 or not 0 < saved["monsters"][0]["hp"] < 210:
            raise RuntimeError("The native room save did not retain the actual wounded permanent encounter")
        wounded = saved["monsters"][0]["hp"]
        self.start_elites()
        if self.room_monster("moat")["hp"] != wounded:
            raise RuntimeError("The restored permanent encounter did not retain native saved health")
        restarted = self.hit_elite(hero, "moat")
        restarted = self.wait_notice(hero, TELEGRAPH, restarted)
        self.check(stage.CANCELLATION_CHECK, fresh_windup(restarted))
        self.finish_elites()

    def release_corpse(self, name, kind):
        profile = PROFILE_BY_KIND[kind]
        visible = self.command(name, "look", profile["place"])
        pattern = re.compile(r"The corpse of\s+" + re.escape(profile["name"]) +
                             r"\s+lies here\.\s*\[corpse (\d+)\]", re.I)
        corpses = pattern.findall(visible)
        if len(corpses) != 1 or not 0 < int(corpses[0]) < 2147483647:
            raise RuntimeError("The native death did not create exactly one identifiable corpse")
        command = "loot corpse " + corpses[0]
        self.command(name, command, "The corpse crumbles and its loot falls to the ground.")
        self.command(name, command, "No such corpse is here.")

    def collect_regional_drop(self, kind):
        collector = home.BUYER
        index = next(i for i, p in enumerate(PROFILES[:3]) if p["kind"] == kind)
        profile = PROFILES[index]
        before = self.elite_state(collector)["elite_counts"]
        self.release_corpse(collector, kind)
        accepted = re.compile(r"You get |That isn't here\.|You can't carry|You can't see")
        first = self.command(collector, "get " + profile["item_key"], accepted)
        if "You can't" in first:
            raise RuntimeError("The idle adventurer could not collect shared regional loot")
        second = self.command(collector, "get " + profile["item_key"], accepted)
        if "That isn't here." not in second:
            raise RuntimeError("A native death yielded more than one regional gear item")
        self.command(collector, "save", "Player saved.")
        after = self.elite_state(collector)["elite_counts"]
        delta = [end - start for start, end in zip(before, after)]
        expected = int("You get " in first)
        if delta != [expected if i == index else 0 for i in range(3)]:
            raise RuntimeError("Regional loot differs from its native carried-object result")
        return expected

    def run_elite_loot(self):
        hero, ally, collector = SUBJECTS
        self.prepare_combat(hero_mode="fast")
        self.light_elites(*SUBJECTS)
        records = {name: stable_bounty(self.bounty_state(name)) for name in SUBJECTS}
        idle_xp = self.elite_state(collector)["experience"]
        self.death_samples = {}
        for profile in PROFILES[:3]:
            kind = profile["kind"]
            for name in (*SUBJECTS, home.OWNER):
                self.move_elite(name, kind)
            self.room_monster(kind, full=True)
            success = empty = 0
            for count in range(1, MAX_DEATH_SAMPLES + 1):
                # Two actual mortal contributors enter the native XP loop. A
                # third, non-contributing adventurer opens the shared corpse.
                before = {name: self.elite_state(name)["experience"] for name in (hero, ally)}
                low_hit = self.hit_elite(ally, kind)
                if DEATH.search(low_hit):
                    raise RuntimeError("The bounded low-damage contributor unexpectedly killed a fresh elite")
                killed = self.hit_elite(hero, kind)
                if not DEATH.search(killed):
                    raise RuntimeError("The controlled native finishing blow did not kill its fresh elite")
                for name in (hero, ally):
                    self.command(name, "save", "Player saved.")
                    if self.elite_state(name)["experience"] <= before[name]:
                        raise RuntimeError("A positive mortal contributor did not receive ordinary repeatable kill XP")
                dropped = self.collect_regional_drop(kind)
                success += dropped
                empty += 1 - dropped
                if success and empty:
                    self.death_samples[kind] = {"deaths": count, "drops": success, "no_drop": empty}
                    break
                # Re-entry invokes real permanent spawning after the native
                # death timer. The fixture shortened only its isolated interval.
                self.move_elite(hero, "hub")
                self.move_elite(hero, kind)
                self.room_monster(kind, full=True)
            else:
                raise RuntimeError("No successful and empty natural drop sample within the declared 120-death bound")
            for name in (*SUBJECTS, home.OWNER):
                self.move_elite(name, "hub")
        self.check(stage.LOOT_CHECK,
                   len(self.death_samples) == 3 and all(self.elite_state(collector)["elite_counts"]) and
                   self.elite_state(collector)["experience"] == idle_xp)

        # The control is a real ordinary permanent spawn in the unchanged m00
        # fixture template. It must retain ordinary damage/loot behavior.
        for name in (*SUBJECTS, home.OWNER):
            self.move_elite(name, "control")
        self.room_monster("control", full=True)
        gear = regional_items(self.elite_state(collector))
        ordinary = self.hit_elite(hero, "control")
        if (not DEATH.search(ordinary) or any(marker in ordinary for marker in
                (FRENZY, GUARD_OPEN, TELEGRAPH, LUNGE, "braces his shield"))):
            raise RuntimeError("The named elite hooks changed ordinary native combat")
        self.release_corpse(collector, "control")
        for profile in PROFILES[:3]:
            self.command(collector, "get " + profile["item_key"], "That isn't here.")
        self.command(collector, "save", "Player saved.")
        self.check(stage.REGRESSION_CHECK,
                   regional_items(self.elite_state(collector)) == gear and
                   records == {name: stable_bounty(self.bounty_state(name)) for name in SUBJECTS})
        for name in (*SUBJECTS, home.OWNER):
            self.move_elite(name, "hub")
        self.finish_elites()

    def run_elite_persistence(self):
        collector = home.BUYER
        self.start_elites()
        self.command(collector, "remove all", re.compile(r"You remove |You aren't wearing anything"))
        for line, expected in (("wield gutterfang", "You wield"),
                               ("wear buckler", "You wear"), ("wear moatscale", "You wear")):
            self.command(collector, line, expected)
        self.command(collector, "save", "Player saved.")
        before = self.elite_state(collector)
        gear = regional_items(before)
        if not all(any(item["elite"] == i and item["worn"] for item in before["inventory"]) for i in range(3)):
            raise RuntimeError("All three native regional gear types must be legitimately readied")
        self.drop(collector)
        self.login(collector)
        self.command(collector, "save", "Player saved.")
        reconnected = self.elite_state(collector)
        if regional_items(reconnected) != gear:
            raise RuntimeError("Regional native gear changed across save and reconnect")
        self.finish_elites()
        self.start_elites()
        self.command(collector, "save", "Player saved.")
        restarted = self.elite_state(collector)
        self.check(stage.PERSISTENCE_CHECK,
                   regional_items(restarted) == gear and restarted["receipts"] == before["receipts"] and
                   restarted["roster"] == before["roster"] and restarted["home"] == before["home"])
        self.finish_elites()

    def run_regional_elites(self):
        template_hash = home.digest(home.regular(self.rootfs / "objmon/m08"))
        if template_hash != self.config["world"]["objmon/m08"]:
            raise RuntimeError("The encounter templates differ before the isolated scenarios")
        self.run_elite_discovery()
        setup = self.elite_fixture("elite-setup")
        if setup.get("coin_template") != {
                "path": "objmon/o00", "record": 0, "records": 100, "bytes": 35200, "synthetic": True}:
            raise RuntimeError("The isolated corpse replay lacks its declared synthetic coin substrate")
        self.run_elite_thresholds()
        self.run_elite_wards()
        self.run_elite_cancellation()
        self.run_elite_loot()
        self.run_elite_persistence()
        self.check(stage.WORLD_CHECK,
                   self.config.get("elite_guard_tests") is True and
                   home.digest(home.regular(self.rootfs / "objmon/m08")) == template_hash)


def worker(config_path):
    stage.require_baseline()
    config = json.loads(home.regular(config_path).read_text())
    if (os.geteuid() != 0 or os.getpid() != 1 or
            any(home.namespaces()[name] == config["host_namespaces"][name] for name in ("net", "mnt", "pid"))):
        raise RuntimeError("Regional elite replay requires fresh mount, network and PID namespaces")
    if (any(config.get(key) is not True for key in ("hunters", "quest_journal", "hunter_services", "regional_elites")) or
            config.get("predecessor_manifest") != stage.BASELINE):
        raise RuntimeError("Regional elite replay requires the exact reviewed Hunter Services predecessor")
    subprocess.run(["mount", "--make-rprivate", "/"], check=True, timeout=5)
    isolation.loopback()
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise RuntimeError("Regional elite replay requires loopback-only networking")
    replay = Replay(config, config_path.parent)
    binary = replay.rootfs / "bin/hollowdeep"
    try:
        if (set(config["world"]) != WORLD or home.digest(home.regular(binary)) != config["binary"] or
                any(home.digest(home.regular(replay.rootfs / name)) != sha for name, sha in config["world"].items())):
            raise RuntimeError("Regional elite replay files differ from the exact candidate")
        replay.run_voidrealm(True, True, True, True, True)
        replay.run_bounties()
        replay.run_hunter_gate_denials()
        old = config_path.parent / "rollback-engine"
        if home.digest(home.regular(old)) != config["previous"]:
            raise RuntimeError("Wrong Hunter Services rollback binary")
        replay.run_outfitter(binary, old)
        replay.check("native bounty store failures and corruption", True)
        replay.check("regional bounty command and rotation boundaries", True)
        replay.run_journal()
        replay.run_hunter_services()
        replay.run_regional_elites()
        if (home.digest(home.regular(binary)) != config["binary"] or
                len(replay.checks) != len(stage.CHECKS) or set(replay.checks) != stage.CHECKS):
            raise RuntimeError("The regional elite binary or required check inventory differs")
        (replay.output / "replay.json").write_text(json.dumps({
            "status": "passed", "manifest": config["manifest"], "binary": config["binary"],
            "checks": replay.checks, "natural_elite_samples": replay.death_samples,
        }, indent=2) + "\n")
    finally:
        for client in replay.clients.values():
            client.close()
        isolation.stop(replay.process)


def preflight(candidate, output):
    previous.preflight(candidate)
    for name in (*stage.NEW, "help.251"):
        target = candidate / ("help" if name.startswith("help.") else "src_3.00") / name
        if home.regular(target).read_bytes() != home.regular(HERE.parent / "engine/extensions" / name).read_bytes():
            raise RuntimeError("The regional elite module or guide differs from reviewed source")
    subprocess.run([sys.executable, "-B", str(HERE.parent / "engine/tests/test_elite.py"),
                    "--source", str(candidate / "src_3.00"), "--m32"], check=True, timeout=75)
    subprocess.run([sys.executable, "-B", str(HERE.parent / "engine/tests/test_elite_world.py")],
                   check=True, timeout=60)
    subprocess.run([sys.executable, "-B", str(HERE / "test_regional_elite_stage.py")], check=True, timeout=60)
    subprocess.run([sys.executable, "-B", str(HERE / "test_regional_elite_replay.py")], check=True, timeout=60)
    helper = output / "elite-fixture-guards"
    subprocess.run(["cc", "-m32", "-DHD_HOME_OWNERSHIP_FIXTURE", "-DHD74_PRIVATE_NATIVE",
                    "-std=gnu99", "-O2", "-ffunction-sections", "-fdata-sections",
                    "-I", str(candidate / "src_3.00"), "-I", str(HERE.parent / "engine/extensions"),
                    str(HERE / "test-regional-elite-fixture.c"), "-Wl,--gc-sections", "-o", str(helper)],
                   check=True, timeout=60)
    if not home.regular(helper).read_bytes().startswith(b"\x7fELF\x01\x01\x01"):
        raise RuntimeError("The native fixture guard executable is not ELF32")
    subprocess.run([str(helper)], check=True, timeout=30)


def prepare_rollback(output, manifest, rollback_binary=None):
    predecessor_binary = rollback_binary or Path("/srv/hollowdeep/world") / stage.BINARY
    data = home.regular(predecessor_binary).read_bytes()
    if stage.party.support.digest(data) != manifest["baseline"][stage.BINARY]:
        raise RuntimeError("The rollback binary differs from the reviewed Hunter Services predecessor")
    old = output / "rollback-engine"
    if old.exists() or old.is_symlink():
        raise RuntimeError("The private rollback copy must not already exist")
    old.write_bytes(data)
    old.chmod(0o755)


def run(candidate, output, rollback_binary=None):
    stage.require_baseline()
    if os.geteuid() != 0 or any(candidate == root or root in candidate.parents for root in isolation.FORBIDDEN_ROOTS):
        raise RuntimeError("Use the isolated staged candidate on the native build host")
    os.umask(0o077)
    raw = home.regular(candidate / "manifest.json")
    manifest = json.loads(raw.read_text())
    stage.verify_candidate(candidate, manifest)
    output = isolation.safe_output(output, candidate)
    output.mkdir(mode=0o700)
    preflight(candidate, output)
    home.FIXTURE = FIXTURE
    adapter = SimpleNamespace(party=stage.party, BINARY=stage.BINARY)
    defines = ("HD_OCEANCREST_REPLAY", "HD_VOID_REALM_REPLAY", "HD_VOID2_REPLAY", "HD_VOIDWARDS_REPLAY")
    fixture = home.build_fixture(candidate, output, adapter, defines)
    home.prepare_rootfs(candidate, fixture, output, adapter, sorted(WORLD))
    prepare_rollback(output, manifest, rollback_binary)
    config = output / "replay-config.json"
    config.write_text(json.dumps({
        "hunters": True, "quest_journal": True, "hunter_services": True, "regional_elites": True,
        "elite_guard_tests": True, "predecessor_manifest": stage.BASELINE,
        "previous": manifest["baseline"][stage.BINARY], "host_namespaces": home.namespaces(),
        "binary": manifest["candidate"][stage.BINARY], "manifest": home.digest(raw),
        "world": {**manifest["replay_world"], **{name: manifest["candidate"][name] for name in stage.WORLD_TARGETS}},
    }) + "\n")
    with (output / "replay.log").open("wb") as log:
        process = subprocess.Popen([
            "unshare", "--mount", "--net", "--pid", "--fork", "--kill-child=KILL", "--mount-proc",
            sys.executable, "-B", str(Path(__file__).resolve()), "--worker", str(config),
        ], stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            if process.wait(timeout=2400):
                raise RuntimeError(f"Review {output / 'replay.log'} for the failed regional elite scenario")
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=5)
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path, nargs="?")
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--worker", type=Path)
    parser.add_argument("--rollback-binary", type=Path,
                        help="Reviewed Hunter Services predecessor binary, bound to the candidate manifest")
    args = parser.parse_args()
    if args.worker:
        worker(args.worker)
    elif args.candidate and args.output:
        run(args.candidate.resolve(strict=True), args.output,
            args.rollback_binary.resolve(strict=True) if args.rollback_binary else None)
    else:
        parser.error("Supply the candidate and a fresh replay directory")
