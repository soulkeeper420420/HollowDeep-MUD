#!/usr/bin/env python3
"""Exercise the exact expedition candidate with two disposable clan characters."""
import argparse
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


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, HERE / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ocean = load("oceancrest_replay", "replay-oceancrest-halls.py")
stage = load("clan_expedition_stage", "stage-clan-expeditions.py")
home, isolation = ocean.home, ocean.isolation
elemental = load("elemental_mastery_stage", "stage-elemental-mastery.py")


defense = load("void_defense", "stage-voidwards.py")
tier = load("void_tier", "stage-void2.py")
voidrealm = load("voidrealm_stage", "stage-voidrealm.py")
healing = load("healing_stage", "stage-room-heal.py")
wards = load("ward_stage", "stage-wards.py")


def replay_help(config):
    if config.get("item_marks"):
        return {"help/help.245", "help/help.95"}
    if config.get("bonus_banners") or config.get("flag_atlas"):
        return {"help/help.94", "help/help.95"}
    if config.get("sheet"):
        return defense.HELP | {"help/spell.63", "help/help.248"}
    if config.get("mirror5"):
        return defense.HELP | {"help/spell.63"}
    if config.get("voidwards"):
        return defense.HELP
    if config.get("void2"):
        return tier.HELP
    if config.get("voidrealm"):
        return voidrealm.HELP

    if config.get("room_heal"):
        return healing.HELP
    if config.get("wards"):
        return wards.HELP
    if config.get("elemental_mastery"):
        return elemental.HELP
    if config.get("staff_events"):
        return stage.STAFF_EVENT_HELP
    if config.get("artifact_night"):
        return {stage.ARTIFACT_HELP}
    return {"help/help.240"}


class Replay(ocean.Replay):
    def run_voidrealm(self, titles=False, expanded=False, protected=False, mirror5=False, sheet=False):
        self.fixture("seed")
        player = home.GUEST
        self.start()
        self.login(player)
        ledger = self.rootfs / "hollowdeep-data/staff.db"
        roles = (2, 4, 5, 1, 0)
        if titles:
            roles = (3, *roles)
            observer = home.STRANGER
            self.login(observer)
            original = self.command(observer, "who", player)
            normal = self.command(player, "health", player)
            normal_title = normal.split(player + " the ", 1)[1].split(" (level", 1)[0]
        for role in roles:
            with ledger.open("w") as file:
                file.write(f"HOLLOWDEEP_STAFF 1 1 0\n{player} {role} 0\n" if role else "HOLLOWDEEP_STAFF 1 0 0\n")
                os.fchown(file.fileno(), 65534, 65534)
            if titles:
                row = self.command(observer, "who", player)
                if role:
                    badge, title = {3: ("OWNER", "Owner"), 2: ("GOD", "GOD"), 4: ("IMP", "IMP"),
                                    5: ("BLD", "Builder"), 1: ("CT", "CT")}[role]
                    expected = f"[{badge}] {player} {title} Human"
                    if expected not in " ".join(row.split()):
                        raise RuntimeError(f"Expected {expected}, got {row!r}")
                elif row != original:
                    raise RuntimeError(f"Normal title not restored: {row!r} versus {original!r}")
                if not role:
                    title = normal_title
                self.command(player, "health", f"{player} the {title} (level 15)")
                self.clients[player].command("info", f"{player} the {title}:", paginate=True)
                profile = self.command(observer, "whois " + player, player)
                if f"[15]{title} " not in profile:
                    raise RuntimeError(f"Incorrect public profile title: {profile!r}")
                if not role and "Staff role:" in profile:
                    raise RuntimeError("Revoked staff badge in public profile")
            elif role:
                self.command(player, "who", {2: "[GOD]", 4: "[IMP]", 5: "[BLD]", 1: "[CT]"}[role])
            if sheet and role == 3:
                self.command(player, "help effect", "Mirror Images")
                self.command(player, "effect Homeowner", "Usage: effect")
                self.command(player, "cast mirror-images", "You invoke mirror-images")
                self.command(player, "effect", "5/5 hits remaining")
                self.command(observer, "effects", "No active spell effects.")
                time.sleep(3.1)
            if role == 5:
                self.command(player, "hbuild mine", "BUILDER ROOM RANGES")
                self.command(player, "hbuild create 990", "assigned room range")
                with ledger.with_name("builders.db").open("x") as ranges:
                    ranges.write(f"HOLLOWDEEP_BUILDERS 1 1\n{player} 991 992\n")
                    os.fchown(ranges.fileno(), 65534, 65534)
                self.command(player, "hbuild create 991", "Created room 991.")
                self.command(player, "hbuild create 990", "assigned room range")
                self.command(player, "hdm goto 1", "Admin permission required")
                self.command(player, "hmoderate review Homeowner", "Moderator permission required")
                self.command(player, "hstaff list", "Staff permission required")
            if role in (2, 3, 4, 5):
                listing = self.command(player, "spells", "drain-soul")
                if "room-heal" not in listing or "harm" not in listing:
                    raise RuntimeError("Incomplete staff spells")
                if protected:
                    self.command(player, "cast shadowcloak wisp", "without a target")
                if expanded:
                    self.command(player, "cast annihilate nobody", "Choose a hostile monster")
                self.command(player, "cast harm nobody", "Choose a hostile monster")
            else:
                self.command(player, "spells", "Spells known: 2 ")
                self.command(player, "cast harm wisp", "don't know that spell")
        if titles:
            self.check("staff titles and normal class fallback", True)
        self.check("staff access follows role changes", True)
        self.command(player, "spells", "Void: 0% (0 realm XP)")
        self.command(player, "cast harm wisp", "don't know that spell")
        spells = voidrealm.SPELLS + (tier.SPELLS if expanded else ())
        if protected:
            spells += defense.SPELLS
            self.command(player, "cast mana-shield", "don't know that spell")
        for name, cost, *_ in spells:
            self.command(player, "help " + name, f"MP cost: {cost}")
            self.command(player, "study " + name, "You learn the " + name + " spell.")
        known = self.command(player, "spells", "drain-soul")
        self.check("scroll learning and separate proficiency",
                   "magic-missile" not in known and all(row[0] in known for row in spells) and not self.snapshot(player)["inventory"])

        def points():
            response = self.command(player, "spells", "realm XP")
            return int(re.search(r"([0-9]+) realm XP", response).group(1))

        before = self.snapshot(player)
        self.command(player, "cast harm nobody", "Choose a hostile monster")
        self.command(player, "cast harm wisp", "Your harm hits")
        earned = points()
        self.command(player, "save", "Player saved.")
        after = self.snapshot(player)
        self.check("shared realm progression", earned > 0 and before["proficiency"] == after["proficiency"]
                   and before["realm"] == after["realm"])
        self.drop()
        self.stop(abrupt=True)
        self.start()
        self.login(player)
        if points() != earned:
            raise RuntimeError("Lost Void progress at restart")
        for spell, expected in (("harm", "Your harm hits"), ("drain-mana", "You drain"),
                                ("drain-soul", "You recover")):
            time.sleep(3.1)
            self.command(player, "cast " + spell + " wisp", expected)
            current = points()
            if current <= earned:
                raise RuntimeError("Missing shared realm gain from " + spell)
            earned = current
        self.check("rank survives restart and drains work", True)
        if expanded:
            for name, cost, *_ in tier.SPELLS:
                time.sleep(3.1)
                response = self.command(player, "cast " + name + " wisp", "Your " + name + " hits")
                current = points()
                if current <= earned:
                    raise RuntimeError("Missing Void proficiency for " + name)
                earned = current
                if name == "voidburn":
                    time.sleep(6.5)
                    ticks = self.command(player, "spells", "realm XP")
                    if ticks.count("Your voidburn sears") != 3:
                        raise RuntimeError("Unexpected burn ticks: " + repr(ticks))
            self.check("second Void scroll tier", True)
        if protected:
            if mirror5:
                self.command(player, "help mirror-images", "Five images each absorb")
                self.check("five Mirror Images", True)
            def mana(response):
                return int(re.findall(r"MP (\d+)/", response)[-1])
            time.sleep(3.1)
            for name, cost, *_ in defense.SPELLS:
                cmd = "cast " + name
                before = mana(self.command(player, "spells", name))
                after = mana(self.command(player, cmd, "You invoke " + name))
                if before - after != cost:
                    raise RuntimeError("Incorrect MP cost for " + name)
                time.sleep(3.1)
                before = mana(self.command(player, "spells", name))
                if mana(self.command(player, cmd, "already active")) != before:
                    raise RuntimeError("Duplicate cast spent MP")
            if sheet:
                record = self.clients[player].command("info", "CHARACTER RECORD", paginate=True)
                if "Spells under:" in record or "seconds remaining" in record or not all(field in record for field in
                        ("Spellbook", "Attributes", "Hit Points", "Magic Points", "345,678", "Void:", "Proficiencies", "Magical Realms")):
                    raise RuntimeError("Incomplete character sheet: " + repr(record))
                effects = self.command(player, "effects", "seconds remaining")
                if any(name not in effects for name, *_ in defense.SPELLS):
                    raise RuntimeError("Missing active wards")
                print(record, effects, flush=True)
            else:
                info = self.clients[player].command("info", "seconds remaining", paginate=True)
                if any(name + ":" not in info for name, *_ in defense.SPELLS):
                    raise RuntimeError("Missing ward countdown")
            self.command(player, "save", "Player saved.")
            self.drop()
            self.stop(abrupt=True)
            self.start()
            self.login(player)
            info = self.clients[player].command("info", "Void:", paginate=True)
            if sheet:
                self.command(player, "effect", "No active spell effects.")
                self.check("personal spell effects and sheet", True)
            known = self.command(player, "spells", "shadowcloak")
            self.check("Void defenses", all(name in known and name + ":" not in info
                                           for name, *_ in defense.SPELLS))
        self.drop()
        self.stop()

    def run_healing(self):
        self.fixture("seed")
        healer, ally, stranger = home.GUEST, home.OWNER, home.STRANGER
        self.start()
        for player in (healer, ally, stranger):
            self.login(player)
        self.command(healer, "help room-heal", "MP cost: 30")
        self.command(stranger, "spells scrolls", "your class prevents its use")
        self.command(healer, "study room-heal", "You learn the room-heal spell.")
        self.check("cleric scroll and class restriction", not self.snapshot(healer)["inventory"])
        self.command(ally, "follow Homeguest", "You start following")
        def hp(name):
            prompt = self.command(name, "spells", "fortune")
            return int(re.findall(r"HP (\d+)/600", prompt)[-1])

        ally_before, stranger_before = hp(ally), hp(stranger)
        result = self.command(healer, "cast room-heal", "Room-heal reached 2 adventurers")
        self.check("party heal and bystander isolation",
                   "MP 370/400" in result and "HP 600/600" in result and
                   hp(ally) == ally_before + 40 and hp(stranger) == stranger_before)
        self.command(healer, "save", "Player saved.")
        time.sleep(3.1)
        self.drop()
        self.stop(abrupt=True)
        self.start()
        self.login(healer)
        self.command(healer, "spells", "room-heal")
        self.command(healer, "cast room-heal", "Nobody in your party here needs healing")
        self.check("healing persists after restart", not self.snapshot(healer)["inventory"])
        self.drop()
        self.stop()

    def run_wards(self):
        self.fixture("seed")
        player = home.GUEST
        self.start()
        self.login(home.OWNER)
        self.login(player)
        for name, cost, *_ in wards.SPELLS:
            self.command(player, "help " + name, f"MP cost: {cost}")
            self.command(player, "study " + name, "You learn the " + name + " spell.")
        self.check("six ward scrolls learned", not self.snapshot(player)["inventory"])
        for name, cost, duration, *_ in wards.SPELLS:
            line = "cast " + name + ("" if duration else " " + home.OWNER)
            expected = "You invoke " + name if duration else "You lift the silence"
            before = self.command(player, "spells", "fireshield")
            after = self.command(player, line, expected)
            mp = lambda reply: int(re.findall(r"MP (\d+)/", reply)[-1])
            if mp(before) - mp(after) != cost:
                raise RuntimeError("Unexpected mana debit for " + name)
            time.sleep(3.1)
            if duration:
                self.command(player, line, "already active")
        self.check("ward costs and duplicate protection", True)
        self.drop()
        self.stop(abrupt=True)
        self.start()
        self.login(player)
        known = self.command(player, "spells", "fireshield")
        self.check("wards learned after restart", all(row[0] in known for row in wards.SPELLS))
        self.drop()
        self.stop()

    def run_elemental_mastery(self):
        self.fixture("seed")
        player = home.GUEST
        names = tuple(row[0] for row in elemental.SPELLS)
        self.start()
        self.login(player)
        for name in names:
            self.command(player, "help " + name, "MP cost: 32")
            self.command(player, "spells scrolls", name + " [available to learn]")
            self.command(player, "study " + name, "You learn the " + name + " spell.")
        learned = self.command(player, "spells", names[-1])
        self.check("all four rare scrolls teach their matching spells",
                   all(name in learned for name in names) and
                   not self.snapshot(player)["inventory"])
        for name in names:
            before = self.command(player, "spells", names[-1])
            # The normal native self-target path has no random casting failure.
            after = self.command(player, "cast " + name, "The spell did")
            before_mp = re.findall(r"MP (\d+)/", before)
            after_mp = re.findall(r"MP (\d+)/", after)
            if not before_mp or not after_mp or int(before_mp[-1]) - int(after_mp[-1]) != 32:
                raise RuntimeError("Wrong native mana debit for " + name)
            time.sleep(3.2)
        self.check("all four spells cast for exactly 32 MP", True)
        self.drop()
        self.stop(abrupt=True)
        self.start()
        self.login(player)
        learned = self.command(player, "spells", names[-1])
        self.check("elemental spells survive a restart and scrolls remain consumed",
                   all(name in learned for name in names) and
                   not self.snapshot(player)["inventory"])
        self.drop()
        self.stop()

    def run_artifact_night(self):
        self.fixture("seed")
        admin, player = home.OWNER, home.GUEST
        data = self.rootfs / "hollowdeep-data"
        for path, contents in (
                (data / "staff.db", f"HOLLOWDEEP_STAFF 1 1 0\n{admin} 2 0\n"),
                (data / "artifact-night.db", f"HOLLOWDEEP_ARTIFACTS1 0\n1 {player} 0\n0 - 0\n0 - 0\n")):
            with path.open("x") as file:
                file.write(contents)
                os.fchown(file.fileno(), 65534, 65534)
        self.start()
        self.login(admin)
        self.login(player)
        self.command(player, "artifact start 15", "Admin permission required")
        self.command(admin, "artifact start 15", "Artifact Night is open")
        self.command(player, "artifact status", "ARTIFACT NIGHT")
        self.check("only authorized staff can open Artifact Night", True)
        self.command(admin, "artifact claim mantle", "no pending claim")
        self.command(player, "artifact claim mantle", "found Cinderwake Mantle")
        self.command(player, "inventory", "- An artifact")
        self.command(player, "identify mantle", "Arm a ward")
        self.command(player, "artifact claim mantle", "no pending claim")
        self.check("reserved award is delivered once and identified", True)
        self.drop()
        self.stop(abrupt=True)
        self.start()
        self.login(player)
        equipment = self.command(player, "equipment", "Cinderwake Mantle")
        self.command(player, "artifact claim mantle", "no pending claim")
        self.check("artifact and one-copy claim survive restart", equipment.count("Cinderwake Mantle") == 1)
        self.drop()
        self.stop()

    def run_item_marks(self):
        self.fixture("seed")
        player = home.GUEST
        self.start()
        self.login(player)
        self.command(player, "id moonring", "BIND_ON_EQUIP")
        self.command(player, "wear moonring", "You wear")
        self.command(player, "id moonring", "Bound to " + player)
        self.command(player, "remove moonring", "You removed")
        self.command(player, "drop moonring", "Item protection")
        self.command(player, "drop all", "Protected item")
        self.check("binding and drop protection", True)
        self.command(player, "salvage moonring confirm", "cannot be salvaged")
        self.command(player, "salvage rustplate", "metal scrap")
        self.command(player, "salvage rustplate confirm", "You recover one metal scrap")
        self.command(player, "salvage scrap confirm", "cannot be salvaged")
        self.check("salvage and item permissions", True)
        self.command(player, "save", "Player saved")
        self.drop()
        self.stop(abrupt=True)
        self.start()
        self.login(player)
        self.command(player, "id moonring", "Bound to " + player)
        self.command(player, "id scrap", "metal scrap")
        self.check("marks survive restart", True)
        self.drop()

    def run_staff_events(self):
        self.fixture("seed")
        admin, mod, target = home.OWNER, home.GUEST, home.STRANGER
        ledger = self.rootfs / "hollowdeep-data/staff.db"
        with ledger.open("x") as file:
            file.write(f"HOLLOWDEEP_STAFF 1 2 0\n{admin} 2 0\n{mod} 1 0\n")
            os.fchown(file.fileno(), 65534, 65534)
        self.start()
        self.login(admin)
        self.login(mod)
        self.command(mod, f"hmoderate review {target}", f"{target} | offline")
        self.command(mod, f"hmoderate review {admin}", "below your own staff role")
        self.command(mod, f"hstaff audit {target}", "Admin permission required")
        self.login(target)
        self.command(target, f"hmoderate review {mod}", "Moderator permission required")
        self.command(mod, f"hmoderate mute {target} 10", "muted for 10")
        review = self.command(mod, f"hmoderate review {target}", f"{mod} mute {target} 10")
        self.check("moderators review saved characters without admin access", "Chat mute active" in review)
        by_target = self.command(admin, f"hstaff audit {target}", f"{mod} mute {target} 10")
        by_actor = self.command(admin, f"hstaff audit {mod}", f"{mod} mute {target} 10")
        self.check("admin audit filters by actor or target",
                   f"ACTIONS FOR {target}" in by_target and f"ACTIONS FOR {mod}" in by_actor)
        self.command(target, "hbonus start lantern", "permission required")
        self.command(mod, "hbonus presets", "Realm Festival")
        self.command(admin, "hbonus start payday", "XP x1, gold x2, 30 minutes")
        self.command(mod, "hbonus start lantern", "already active")
        self.command(mod, "hbonus stop", "event creator's rank or higher")
        self.command(admin, f"hstaff audit {admin}", f"eventtry {admin} preset:payday")
        self.check("event presets enforce rank and stacking rules", True)
        if getattr(self, "flag_atlas", False):
            self.command(mod, "*flags info olucky", "O 45 OLUCKY")
            self.command(mod, "*oflags 4", "Page 4/4")
            self.command(mod, "*flags search fire", "RFIRER")
            self.command(mod, "hbonus alerts off", "Bonus alerts off")
        self.drop()
        self.stop(abrupt=True)
        self.start()
        self.login(mod)
        self.login(admin)
        self.command(mod, f"hmoderate review {target}", "Chat mute active")
        self.command(mod, "hbonus status", "monster XP x1; monster gold x2")
        self.check("active mute and preset rewards survive restart", True)
        self.command(admin, "hbonus stop", "event stopped")
        if getattr(self, "flag_atlas", False):
            self.command(mod, "hbonus alerts", "Bonus alerts off")
            self.command(mod, "*pflags self", "MUTE_BONUS")
            self.command(mod, "hbonus alerts on", "Bonus alerts on")
            self.check("flag lookup and alert preference survive restart", True)
        if getattr(self, "bonus_banners", False):
            for name in (admin, mod):
                self.command(name, "clear nobroad", "Broadcast messages enabled")
            grid = self.command(mod, "*dmcommands", "Total DM commands:")
            self.command(mod, "*goldbonus 2 2", "### 2x goldbonus next 2 minutes! ###")
            self.command(mod, "*expbonus 2 2", "### 2x bonus experience next 2 minutes! ###")
            self.check("DM grid and simultaneous bonus banners",
                       "*expbonus" in grid and "*goldbonus" in grid and "*shutdown" not in grid)
            self.clients[admin].read_until("### Last minute of goldbonus! ###", timeout=75)
            self.clients[admin].read_until("### Last minute of experience bonus! ###", timeout=10)
            self.clients[admin].read_until("### Goldbonus has ended. ###", timeout=75)
            self.clients[admin].read_until("### Experience bonus has ended. ###", timeout=10)
            self.command(admin, "hbonus status", "No active bonus")
            self.check("last minute and expiration", True)
        self.drop()
        self.stop()

    def run(self):
        self.fixture("seed")
        ledger = self.rootfs / "hollowdeep-data/clans.db"
        with ledger.open("x") as file:
            file.write("HOLLOWDEEP_CLANS 2 202001 18262 1 2 0 0\n"
                       "beacon Homeowner - 0 0\n0 Homeowner\n0 Homeguest\n")
            os.fchown(file.fileno(), 65534, 65534)
        leader, member = home.OWNER, home.GUEST
        self.start()
        for player in (leader, member):
            self.login(player)
            self.command(player, "north", "Oceancrest Circle")
            self.command(player, "go guildhall", "Oceancrest Guild Registry")
        self.command(leader, "hclan hall claim", "Oceancrest hall claimed")
        self.action(leader, "hclan hall enter", "Oceancrest Guild Hall 01 - Entry")
        self.action(leader, "hclan hall meeting", "Oceancrest Guild Hall 01 - Meeting Room")
        self.command(leader, "hclan expedition start", "Lantern Watch started")
        self.action(leader, "hclan hall leave", "Oceancrest Guild Registry")
        for player in (leader, member):
            self.command(player, "out", "Oceancrest Circle")
            self.command(player, "southeast", "Oceancrest Circle")
        self.command(leader, "hclan expedition survey", "follow group")
        self.command(member, "follow Homeowner", "You start following")
        for index, direction in enumerate(("", "southwest", "northwest")):
            if direction:
                self.command(member, "follow Homeguest", "You stop following")
                self.command(leader, direction, "Oceancrest Circle")
                self.command(member, direction, "Oceancrest Circle")
                self.command(member, "follow Homeowner", "You start following")
            self.command(leader, "hclan expedition survey", "Checkpoint recorded")
            if not index:
                self.command(leader, "hclan expedition survey", "current checkpoint")
        self.check("three ordered checkpoints", True)
        self.command(member, "follow Homeguest", "You stop following")
        for player in (leader, member):
            self.command(player, "northeast", "Oceancrest Circle")
            self.command(player, "go guildhall", "Oceancrest Guild Registry")
            self.action(player, "hclan hall enter", "Oceancrest Guild Hall 01 - Entry")
            self.action(player, "hclan hall meeting", "Oceancrest Guild Hall 01 - Meeting Room")
        self.command(member, "hclan expedition report", "Guild vault unlocked")
        self.command(leader, "hclan expedition start", "once per week")
        self.command(leader, "hclan expedition", "Clan renown: 1")
        self.check("first completion and weekly guard", ledger.read_text().startswith("HOLLOWDEEP_CLANS 4 "))
        for player in (leader, member):
            self.action(player, "hclan hall commons", "Oceancrest Guild Hall 01 - Commons")
        old_leader, old_member = self.snapshot(leader)["gold"], self.snapshot(member)["gold"]
        self.command(member, "hclan vault deposit 20", "balance: 20 gold")
        self.command(member, "hclan vault withdraw 1", "current clan leader")
        self.command(leader, "hclan vault withdraw 5", "balance: 15 gold")
        self.check("member deposit and leader withdrawal",
                   self.snapshot(member)["gold"] == old_member - 20 and
                   self.snapshot(leader)["gold"] == old_leader + 5)
        self.drop()
        self.stop(abrupt=True)
        self.start()
        self.login(leader)
        self.command(leader, "hclan vault", "15 gold")
        history = self.command(leader, "hclan vault history", "Homeguest +20 gold")
        self.check("balance and history after restart", "Homeowner -5 gold" in history)
        self.drop()
        self.stop()

    def run_wardens(self):
        # The earlier run earned one renown. Seed a third patrol ready for
        # report without changing the isolated host's wall clock.
        ledger = self.rootfs / "hollowdeep-data/clans.db"
        lines = ledger.read_text().splitlines()
        progress = lines[4].split()
        if (len(lines[0].split()) != 8 or lines[0].split()[1] != "4" or
                progress[1:] != ["0", "1", "15", "2"]):
            raise RuntimeError("Unexpected synthetic clan ledger before Wardens replay.")
        week = (int(time.time()) // 86400 + 3) // 7 + 1
        lines[4] = f"{week} 4 2 15 2"
        ledger.write_text("\n".join(lines) + "\n")

        leader, member = home.OWNER, home.GUEST
        self.start()
        for player in (leader, member):
            self.login(player)
            self.action(player, "hclan hall meeting", "Oceancrest Guild Hall 01 - Meeting Room")
        self.command(member, "hclan hall upgrades", "War Table (3 renown, Oceancrest Wardens): locked")
        self.command(member, "hclan hall wartable", "War Table locked")
        self.check("War Table locked at two renown", True)
        self.command(member, "hclan expedition report", "Oceancrest Wardens milestone reached")
        self.command(leader, "hclan hall wartable", "+10% base kill XP")
        self.command(leader, "hclan expedition report", "current objective")
        self.check("third report unlocks Oceancrest Wardens", True)
        self.drop()
        self.stop(abrupt=True)

        self.start()
        self.login(leader)
        self.command(leader, "hclan hall upgrades", "War Table (3 renown, Oceancrest Wardens): unlocked")
        self.action(leader, "hclan hall commons", "Oceancrest Guild Hall 01 - Commons")
        self.command(leader, "hclan vault", "15 gold")
        self.check("War Table and vault persist after restart", True)
        self.drop()
        self.stop()

    def run_amenities(self):
        ledger = self.rootfs / "hollowdeep-data/clans.db"
        lines = ledger.read_text().splitlines()
        week, step, renown, balance, count = lines[4].split()
        if (step, renown, balance, count) != ("0", "3", "15", "2"):
            raise RuntimeError("Unexpected synthetic clan ledger before amenities replay.")
        lines[4] = f"{week} 0 8 500000 3"
        lines.insert(7, f"{home.OWNER} 499985 500000 {int(time.time())}")
        ledger.write_text("\n".join(lines) + "\n")
        self.fixture("amenity-drain")

        leader, member = home.OWNER, home.GUEST
        self.start()
        for player in (leader, member):
            self.login(player)
            if self.snapshot(player)["room"] != 8602:
                self.action(player, "hclan hall commons", "Oceancrest Guild Hall 01 - Commons")
        self.command(leader, "repair testblade", "Homes are for visiting and safe storage")
        self.command(member, "hclan hall buy workshop confirm", "Only the clan leader")
        self.command(leader, "hclan hall buy sanctuary confirm", "Build the Quartermaster Workshop first")
        self.command(leader, "hclan hall buy workshop", "150000 vault gold")
        self.command(leader, "hclan vault", "500000 gold")
        self.command(leader, "hclan hall buy workshop confirm", "350000 gold")
        self.command(leader, "hclan hall buy workshop confirm", "already built")
        self.command(leader, "repair testblade", "takes 41229 gold")
        self.check("Workshop purchase and native repair access", True)
        self.command(leader, "hclan hall buy sanctuary confirm", "50000 gold")
        self.command(leader, "hclan hall buy sanctuary confirm", "already built")
        self.command(member, "hclan vault history", "bought Quartermaster Workshop for 150000 gold")
        self.command(member, "hclan vault history", "bought Warden's Sanctuary for 300000 gold")
        self.check("Sanctuary purchase recorded once with exact vault debits", True)
        self.command(leader, "hclan hall restore", "meeting room")
        self.action(leader, "hclan hall meeting", "Oceancrest Guild Hall 01 - Meeting Room")
        before = self.snapshot(leader)
        self.command(leader, "hclan hall restore", "restores your HP, MP and Breath")
        after = self.snapshot(leader)
        breath_before = before["receipts"][home.BREATH_ID]
        breath_after = after["receipts"][home.BREATH_ID]
        cooldown = "ffffffffffffffffffffffffffffff87"
        self.check("Sanctuary restores all three resources with a saved cooldown",
                   after["hp"] == after["hpmax"] and after["mp"] == after["mpmax"] and
                   int(breath_before[42:44], 16) < int(breath_after[42:44], 16) ==
                   int(breath_after[44:46], 16) and cooldown in after["receipts"])
        self.drop()
        self.stop(abrupt=True)
        self.start()
        self.login(leader)
        self.command(leader, "hclan hall restore", "will be ready for you in")
        self.command(leader, "hclan hall upgrades", "Warden's Sanctuary: built")
        self.action(leader, "hclan hall commons", "Oceancrest Guild Hall 01 - Commons")
        self.command(leader, "hclan vault", "50000 gold")
        self.check("Sanctuary recovery and cooldown persist after restart",
                   self.snapshot(leader)["receipts"][cooldown] == after["receipts"][cooldown])
        self.drop()
        self.stop()


def worker(config_path):
    cfg = json.loads(home.regular(config_path).read_text())
    if (os.geteuid() != 0 or os.getpid() != 1 or
            any(home.namespaces()[n] == cfg["host_namespaces"][n] for n in ("net", "mnt", "pid"))):
        raise RuntimeError("Replay needs fresh mount, network and PID namespaces.")
    subprocess.run(["mount", "--make-rprivate", "/"], check=True, timeout=5)
    isolation.loopback()
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise RuntimeError("Replay requires loopback-only networking.")
    replay = Replay(cfg, config_path.parent)
    try:
        binary = replay.rootfs / "bin/hollowdeep"
        expected = replay_help(cfg)
        if not any(cfg.get(mode) for mode in ("item_marks", "voidrealm", "room_heal", "wards", "elemental_mastery", "staff_events", "artifact_night")):
            expected |= {f"rooms/r{number:05}" for number in stage.ROOMS}
        if (set(cfg["world"]) != expected or home.digest(home.regular(binary)) != cfg["binary"] or
                any(home.digest(home.regular(replay.rootfs / name)) != sha for name, sha in cfg["world"].items())):
            raise RuntimeError("Replay inputs differ from the tested candidate.")
        if cfg.get("item_marks"):
            replay.run_item_marks()
            checks = {"binding and drop protection", "salvage and item permissions", "marks survive restart"}
        elif cfg.get("voidrealm"):
            replay.run_voidrealm(cfg.get("staff_titles"), cfg.get("void2"), cfg.get("voidwards"), cfg.get("mirror5"), cfg.get("sheet"))
            checks = tier.CHECKS if cfg.get("void2") else voidrealm.CHECKS
            if cfg.get("voidwards"):
                checks = defense.CHECKS
            if cfg.get("sheet"):
                checks = checks | {"personal spell effects and sheet"}
            if cfg.get("mirror5"):
                checks = checks | {"five Mirror Images"}
            if cfg.get("staff_titles"):
                checks = checks | {"staff titles and normal class fallback"}
        elif cfg.get("room_heal"):
            replay.run_healing()
            checks = healing.CHECKS
        elif cfg.get("wards"):
            replay.run_wards()
            checks = wards.CHECKS
        elif cfg.get("elemental_mastery"):
            replay.run_elemental_mastery()
            checks = elemental.CHECKS
        elif cfg.get("staff_events"):
            replay.bonus_banners = cfg.get("bonus_banners", False)
            replay.flag_atlas = cfg.get("flag_atlas", False)
            replay.run_staff_events()
            checks = stage.STAFF_EVENT_CHECKS
            if replay.flag_atlas:
                checks = checks | {"flag lookup and alert preference survive restart"}
            if replay.bonus_banners:
                checks = checks | {"DM grid and simultaneous bonus banners", "last minute and expiration"}
        elif cfg.get("artifact_night"):
            replay.run_artifact_night()
            checks = stage.ARTIFACT_CHECKS
        else:
            replay.run()
            checks = stage.REPLAY_CHECKS
            if cfg.get("wardens"):
                replay.run_wardens()
                checks = checks | stage.WARDENS_CHECKS
            if cfg.get("amenities"):
                replay.run_amenities()
                checks = checks | stage.AMENITY_CHECKS
        if home.digest(home.regular(binary)) != cfg["binary"] or set(replay.checks) != checks:
            raise RuntimeError("Replay checks or binary differ from the candidate.")
        (replay.output / "replay.json").write_text(json.dumps({
            "status": "passed", "manifest": cfg["manifest"], "binary": cfg["binary"], "checks": replay.checks
        }, indent=2) + "\n")
    finally:
        for client in replay.clients.values():
            client.close()
        isolation.stop(replay.process)


def run(candidate, output):
    if os.geteuid() != 0 or any(candidate == root or root in candidate.parents for root in isolation.FORBIDDEN_ROOTS):
        raise RuntimeError("Use an isolated staged candidate on the native build host.")
    os.umask(0o077)
    raw = home.regular(candidate / "manifest.json")
    manifest = json.loads(raw.read_text())
    help_paths = replay_help(manifest)
    world = {**manifest["rooms"], **{path: manifest["candidate"][path] for path in help_paths}}
    binary = manifest["candidate"][stage.BINARY]
    if any(home.digest(home.regular(candidate / name)) != sha
           for name, sha in {**world, **manifest["candidate"]}.items()):
        raise RuntimeError("The staged candidate differs from its manifest.")
    output = isolation.safe_output(output, candidate)
    output.mkdir(mode=0o700)
    adapter = SimpleNamespace(party=stage.party, BINARY=stage.BINARY)
    defines = ("HD_OCEANCREST_REPLAY",)
    if manifest.get("item_marks"):
        defines += ("HD_ITEM_REPLAY",)
    if manifest.get("amenities"):
        defines += ("HD_GUILD_AMENITIES_REPLAY",)
    if manifest.get("elemental_mastery"):
        defines += ("HD_ELEMENTAL_REPLAY",)
    if manifest.get("wards"):
        defines += ("HD_WARDS_REPLAY",)
    if manifest.get("room_heal"):
        defines += ("HD_HEAL_REPLAY",)
    if manifest.get("voidwards"):
        defines += ("HD_VOIDWARDS_REPLAY",)
    if manifest.get("void2"):
        defines += ("HD_VOID2_REPLAY",)
    if manifest.get("voidrealm"):
        defines += ("HD_VOID_REALM_REPLAY",)
    if manifest.get("mirror5"):
        subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("test-voidwards.py")),
                        str(candidate), "--mirror5"], check=True, timeout=30)
    if manifest.get("sheet"):
        subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("test-sheet.py")),
                        str(candidate)], check=True, timeout=90)
    fixture = home.build_fixture(candidate, output, adapter, defines)
    home.prepare_rootfs(candidate, fixture, output, adapter, sorted(world))
    config = output / "replay-config.json"
    config.write_text(json.dumps({"host_namespaces": home.namespaces(), "binary": binary,
                                  "world": world, "manifest": home.digest(raw),
                                  "wardens": manifest.get("wardens", False),
                                  "amenities": manifest.get("amenities", False),
                                  "item_marks": manifest.get("item_marks", False),
                                  "flag_atlas": manifest.get("flag_atlas", False),
                                  "bonus_banners": manifest.get("bonus_banners", False),
                                  "staff_events": manifest.get("staff_events", False),
                                  "sheet": manifest.get("sheet", False),
                                  "mirror5": manifest.get("mirror5", False),
                                  "voidwards": manifest.get("voidwards", False),
                                  "void2": manifest.get("void2", False),
                                  "voidrealm": manifest.get("voidrealm", False), "staff_titles": manifest.get("staff_titles", False),
                                  "room_heal": manifest.get("room_heal", False),
                                  "wards": manifest.get("wards", False),
                                  "elemental_mastery": manifest.get("elemental_mastery", False),
                                  "artifact_night": manifest.get("artifact_night", False)}) + "\n")
    with (output / "replay.log").open("wb") as log:
        process = subprocess.Popen(["unshare", "--mount", "--net", "--pid", "--fork", "--kill-child=KILL",
                                    "--mount-proc", sys.executable, "-B", str(Path(__file__).resolve()),
                                    "--worker", str(config)], stdout=log, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        try:
            if process.wait(timeout=300):
                raise RuntimeError(f"Review {output / 'replay.log'} for the failed scenario.")
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=5)
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path, nargs="?")
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--worker", type=Path)
    args = parser.parse_args()
    if args.worker:
        worker(args.worker)
    elif args.candidate and args.output:
        run(args.candidate.resolve(strict=True), args.output)
    else:
        parser.error("Supply the candidate and a fresh replay directory.")
