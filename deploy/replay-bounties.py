#!/usr/bin/env python3
"""Exercise the exact bounty binary in a disposable, unprivileged native world."""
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


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


previous = load("bounty_previous_replay", "replay-clan-expeditions.py")
stage = load("bounty_stage", "stage-bounties.py")
home, isolation = previous.home, previous.isolation
FIXTURE = HERE / "bounty-fixture.c"
CONTRACTS = (
    ("mansion-rats", "rat", 6, 30, 25), ("sewer-sweep", "rat", 6, 50, 60),
    ("goblin-patrol", "goblin", 6, 50, 60), ("goblin-guards", "guard", 4, 75, 100),
    ("moat-alligators", "alligator", 4, 100, 150), ("moat-crocodiles", "crocodile", 4, 150, 200),
    ("crypt-keeper", "keeper", 1, 150, 200), ("pirate-captain", "captain", 1, 200, 250),
    ("paranoid-wizard", "wizard", 1, 150, 150),
)


class Replay(previous.Replay):
    def bounty_fixture(self, operation, name=None):
        if operation == "bounty-state" and name in (home.GUEST, home.STRANGER, home.BUYER):
            arguments, window = [operation, name], contextlib.nullcontext()
        elif operation in ("bounty-setup", "bounty-reset-spawns", "bounty-standing") and name is None:
            arguments, window = [operation], self.mutation_window()
        else:
            raise RuntimeError("Unknown bounty fixture operation or synthetic identity")
        with window:
            result = subprocess.run(["/bin/ownership-fixture", *arguments], cwd=self.rootfs,
                                    text=True, capture_output=True, timeout=15,
                                    env=isolation.child_environment(), preexec_fn=isolation.jail(self.rootfs))
        if result.returncode:
            raise RuntimeError("Bounty fixture failed: " + result.stderr[-1200:].replace(self.password, "[redacted]"))
        return json.loads(result.stdout)

    def bounty_state(self, name):
        return self.bounty_fixture("bounty-state", name)

    def bounty_move(self, name, direction, expected):
        # Spell recovery also gates travel in the unchanged native movement code.
        pattern = re.compile(re.escape(expected) + r"|Please wait \d+ more seconds?")
        for _ in range(5):
            response = self.command(name, direction, pattern)
            cooldown = re.search(r"Please wait (\d+) more seconds?", response)
            if cooldown:
                seconds = int(cooldown.group(1))
                if seconds > 10:
                    raise RuntimeError("Unexpectedly long native movement cooldown")
                time.sleep(seconds + 0.2)
            else:
                return response
        raise RuntimeError("Native movement cooldown did not clear")

    def cast_harm(self, name, target):
        # Native spell cooldowns remain active in this exact production binary.
        time.sleep(3.1)
        for attempt in range(8):
            response = self.command(name, "cast harm " + target,
                                    re.compile(r"Your harm hits|spell fail|spell fizzle|Please wait|You killed|Choose a hostile|not enough", re.I))
            if "Your harm hits" in response:
                return response
            if "Choose a hostile" in response:
                raise RuntimeError("Synthetic natural target could not be found: " + target)
            time.sleep(3.1)
        raise RuntimeError("Synthetic spell did not land after bounded retries")

    def defeat(self, players, target, contract_id, expected):
        for _ in range(8):
            for name in players:
                response = self.cast_harm(name, target)
                if "You killed" in response:
                    for member in players:
                        state = self.bounty_state(member)
                        if state["active_id"] == contract_id and state["progress"] != expected:
                            raise RuntimeError("Natural death did not grant exactly one personal bounty credit")
                    return
        raise RuntimeError("Synthetic contract target survived the bounded combat replay")

    def run_bounties(self):
        config = self.bounty_fixture("bounty-setup")
        if config.get("persisted_daily") != 1 or config.get("persisted_weekly") != 1:
            raise RuntimeError("The fixture must exercise saved natural monster restoration")
        hero, ally, idle = home.GUEST, home.STRANGER, home.BUYER
        self.start()
        for name in (hero, ally, idle):
            greeting = self.login(name)
            if "bounty board" not in greeting:
                raise RuntimeError("Native room display did not show the board notice")
        if self.hunters:
            self.command(hero, "hquest journal", "QUEST JOURNAL")
            self.command(hero, "hquest journal available", "available")
            self.command(hero, "bounty brownhaven", "Town Square")
            self.command(hero, "bounty oceancrest", "Memorial Fountain")
            self.command(hero, "bounty kista", "Stables and Exercise Yard")
            self.command(hero, "bounty guild", "Applicant")
            self.command(hero, "bounty elite", "ELITE HUNTS")
        board = self.command(hero, "bounty", "WEEKLY ELITE HUNT")
        if not all(word in board for word in ("Brownhaven", "Oceancrest", "Kista")):
            raise RuntimeError("Regional board directory is incomplete")
        self.command(hero, "bounties", "REGIONAL BOUNTY BOARDS")
        self.command(hero, "help search bounty", "bounty")
        self.check("regional boards and native help", True)
        first_id = config["daily_ids"][0]
        first = CONTRACTS[first_id - 1]
        for name in (hero, ally, idle):
            self.command(name, "bounty accept " + first[0], "Bounty accepted")
            self.bounty_move(name, "north", first[1])
        # No party relationship is required; each actual contributor owns their
        # progress. The third character remains in the room without attacking.
        self.defeat((hero, ally), first[1], first_id, 1)
        self.check("contract acceptance and natural target credit",
                   self.bounty_state(hero)["progress"] == 1 and
                   self.bounty_state(ally)["progress"] == 1 and
                   self.bounty_state(idle)["progress"] == 0)
        self.command(hero, "bounty claim", "not ready")
        self.drop()
        self.stop(abrupt=True)
        self.start()
        for name in (hero, ally, idle):
            self.login(name)
        self.check("contract progress survives reconnect and restart",
                   all(self.bounty_state(name)["progress"] == 1 for name in (hero, ally)) and
                   self.bounty_state(idle)["progress"] == 0)
        for number in range(2, first[2] + 1):
            self.defeat((hero, ally), first[1], first_id, number)
        for name in (hero, ally):
            self.command(name, "bounty active", "READY TO CLAIM")
            self.command(name, "bounty claim", "Return to")
            self.bounty_move(name, "south", "bounty board")
        before = self.snapshot(hero)
        self.command(hero, "bounty claim", "Bounty claimed")
        after = self.snapshot(hero)
        self.command(hero, "bounty rank", "Brownhaven standing: 1")
        self.command(hero, "bounty merchant", "Regional outfitters")
        self.command(hero, "bounty redeem lantern", "You need 10 local standing")
        self.command(hero, "bounty claim", "No active bounty")
        self.command(hero, "bounty accept " + first[0], "already claimed")
        self.command(ally, "bounty claim", "Bounty claimed")
        bounty_ids = {"f" * 30 + suffix for suffix in ("8b", "8c", "8d", "8e")}
        preserved = (home.object_index(before) == home.object_index(after) and
                     all(after["receipts"].get(key) == value for key, value in before["receipts"].items()
                         if key not in bounty_ids) and
                     all(before[key] == after[key] for key in ("home", "roster", "quests", "spells", "class", "level")))
        self.check("contract claim pays once and preserves assets",
                   after["gold"] == before["gold"] + first[3] and
                   after["experience"] == before["experience"] + first[4] and preserved)
        # Visit both other real board IDs and prove their natural region hooks.
        for region, direction in ((1, "east"), (2, "south")):
            index = config["daily_ids"][region]
            row = CONTRACTS[index - 1]
            self.bounty_move(hero, direction, "bounty board")
            self.command(hero, "bounty accept " + row[0], "Bounty accepted")
            self.bounty_move(hero, "north", row[1])
            self.defeat((hero,), row[1], index, 1)
            self.command(hero, "bounty abandon", "Bounty abandoned")
            self.bounty_move(hero, "south", "bounty board")
            self.bounty_move(hero, "west", "bounty board")
        weekly_id = config["weekly_id"]
        weekly = CONTRACTS[weekly_id - 1]
        self.command(hero, "bounty accept " + weekly[0], "Bounty accepted")
        self.bounty_move(hero, "west", weekly[1])
        self.defeat((hero,), weekly[1], weekly_id, 1)
        self.bounty_move(hero, "east", "bounty board")
        before = self.snapshot(hero)
        self.command(hero, "bounty claim", "Bounty claimed")
        after = self.snapshot(hero)
        if (after["gold"] != before["gold"] + weekly[3] or
                after["experience"] != before["experience"] + weekly[4]):
            raise RuntimeError("Weekly reward differs from the fixed contract payout")
        self.command(idle, "bounty history", "0 lifetime claims")
        self.command(hero, "bounty history", "2 lifetime claims")
        self.command(hero, "bounty rank", "Contracts claimed: 2")
        self.drop()
        self.stop(abrupt=True)
        self.start()
        self.login(hero)
        self.command(hero, "bounty claim", "No active bounty")
        self.command(hero, "bounty accept " + weekly[0], "already claimed")
        self.command(hero, "bounty history", "2 lifetime claims")
        self.command(hero, "bounty rank", "Brownhaven standing: 1")
        if self.hunters:
            guild = self.command(hero, "bounty guild", "Chartered")
            self.command(hero, "bounty elite", "Trophy earned")
            self.check("quest journal, town boards, charter and weekly trophy", "Elite trophies 1/3" in guild)
        self.check("weekly elite contract and private history", self.bounty_state(hero)["completed"] == 2)
        self.drop()
        self.stop()


    def run_outfitter(self, binary, previous_binary):
        hero = home.GUEST
        self.bounty_fixture("bounty-standing")
        self.start()
        self.login(hero)
        self.command(hero, "bounty rank", "Brownhaven standing: 20")
        self.command(hero, "bounty redeem saltwatch", "Visit Oceancrest")
        before = self.snapshot(hero)
        self.command(hero, "bounty redeem lantern", "You receive Brownhaven Lantern Cloak")
        self.command(hero, "bounty redeem havenring", "You receive Brownhaven Watch Ring")
        self.command(hero, "bounty redeem lantern", "already redeemed")
        self.command(hero, "save", "Player saved.")
        after = self.snapshot(hero)
        key = "f"*30 + "8f"
        if ({obj["id"] for obj in after["inventory"]} - {obj["id"] for obj in before["inventory"]} != {97998, 97999} or
                after["inventory_nodes"] != before["inventory_nodes"]+2 or
                after["receipts"][key][40:48] != "00000003" or
                any(before[k] != after[k] for k in ("gold","experience","home","roster"))):
            raise RuntimeError("Unexpected merchant transaction")
        self.drop()
        self.stop(abrupt=True)
        # A private bind mount changes only the executable inside this worker.
        subprocess.run(["mount","--bind",str(previous_binary),str(binary)],check=True)
        try:
            self.start()
            self.login(hero)
            self.command(hero, "bounty rank", "Contracts claimed: 2")
            self.command(hero, "save", "Player saved.")
            self.drop()
            self.stop()
        finally:
            subprocess.run(["umount",str(binary)],check=True)
        self.start()
        self.login(hero)
        self.command(hero, "bounty redeem havenring", "already redeemed")
        self.command(hero, "bounty redeem lantern", "already redeemed")
        self.command(hero, "equipment", "Brownhaven Lantern Cloak")
        self.command(hero, "equipment", "Brownhaven Watch Ring")
        final = self.snapshot(hero)
        self.check("outfitter delivery and legacy save rollback",
                   final["receipts"][key] == after["receipts"][key] and
                   final["inventory_nodes"] == after["inventory_nodes"])
        self.drop()
        self.stop()


def worker(config_path):
    config = json.loads(home.regular(config_path).read_text())
    if (os.geteuid() != 0 or os.getpid() != 1 or
            any(home.namespaces()[name] == config["host_namespaces"][name] for name in ("net", "mnt", "pid"))):
        raise RuntimeError("Bounty replay requires fresh mount, network and PID namespaces")
    subprocess.run(["mount", "--make-rprivate", "/"], check=True, timeout=5)
    isolation.loopback()
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise RuntimeError("Bounty replay requires loopback-only networking")
    replay = Replay(config, config_path.parent)
    binary = replay.rootfs / "bin/hollowdeep"
    try:
        if (set(config["world"]) != stage.HELP or home.digest(home.regular(binary)) != config["binary"] or
                any(home.digest(home.regular(replay.rootfs / name)) != sha for name, sha in config["world"].items())):
            raise RuntimeError("Bounty replay files differ from the candidate")
        replay.hunters = config.get("hunters", False)
        if replay.hunters:
            stage.CHECKS.add("quest journal, town boards, charter and weekly trophy")
        replay.run_voidrealm(True, True, True, True, True)
        replay.run_bounties()
        old = config_path.parent / "rollback-engine"
        if home.digest(home.regular(old)) != config["previous"]:
            raise RuntimeError("Wrong rollback binary")
        replay.run_outfitter(binary, old)
        replay.check("native bounty store failures and corruption", True)
        replay.check("regional bounty command and rotation boundaries", True)
        if (home.digest(home.regular(binary)) != config["binary"] or
                len(replay.checks) != len(stage.CHECKS) or set(replay.checks) != stage.CHECKS):
            raise RuntimeError("Bounty binary or required check inventory differs")
        (replay.output / "replay.json").write_text(json.dumps({
            "status": "passed", "manifest": config["manifest"], "binary": config["binary"],
            "checks": replay.checks,
        }, indent=2) + "\n")
    finally:
        for client in replay.clients.values():
            client.close()
        isolation.stop(replay.process)


def run(candidate, output):
    if os.geteuid() != 0 or any(candidate == root or root in candidate.parents for root in isolation.FORBIDDEN_ROOTS):
        raise RuntimeError("Use the isolated staged candidate on the native build host")
    os.umask(0o077)
    raw = home.regular(candidate / "manifest.json")
    manifest = json.loads(raw.read_text())
    if (manifest.get("bounties") is not True or
            any(home.digest(home.regular(candidate / name)) != sha for name, sha in manifest["candidate"].items()) or
            stage.sources.source_hashes(stage.sources.snapshot_source(candidate)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("The bounty candidate differs from its manifest")
    output = isolation.safe_output(output, candidate)
    output.mkdir(mode=0o700)
    for name in stage.NEW:
        if (candidate / "src_3.00" / name).read_bytes() != (HERE.parent / "engine/extensions" / name).read_bytes():
            raise RuntimeError("Bounty test source differs from the built candidate")
    for script, arguments in (
        (HERE.parent / "engine/tests/test_bounty.py", ["--source", str(candidate / "src_3.00"), "--m32"]),
        (HERE.parent / "engine/tests/test_bounty_store.py", ["--source", str(candidate / "src_3.00")]),
        (HERE / "test-voidwards.py", [str(candidate), "--mirror5"]),
        (HERE / "test-sheet.py", [str(candidate)]),
    ):
        subprocess.run([sys.executable, "-B", str(script), *arguments], check=True, timeout=90)
    home.FIXTURE = FIXTURE
    adapter = SimpleNamespace(party=stage.party, BINARY=stage.BINARY)
    defines = ("HD_OCEANCREST_REPLAY", "HD_VOID_REALM_REPLAY", "HD_VOID2_REPLAY", "HD_VOIDWARDS_REPLAY")
    fixture = home.build_fixture(candidate, output, adapter, defines)
    home.prepare_rootfs(candidate, fixture, output, adapter, sorted(stage.HELP))
    old = output / "rollback-engine"
    old.write_bytes(home.regular(Path("/srv/hollowdeep/world") / stage.BINARY).read_bytes())
    old.chmod(0o755)
    config = output / "replay-config.json"
    config.write_text(json.dumps({"hunters":manifest.get("hunters", False), "previous": manifest["baseline"][stage.BINARY], "host_namespaces": home.namespaces(), "binary": manifest["candidate"][stage.BINARY],
                                  "world": {name: manifest["candidate"][name] for name in stage.HELP},
                                  "manifest": home.digest(raw)}) + "\n")
    with (output / "replay.log").open("wb") as log:
        process = subprocess.Popen(["unshare", "--mount", "--net", "--pid", "--fork", "--kill-child=KILL",
                                    "--mount-proc", sys.executable, "-B", str(Path(__file__).resolve()),
                                    "--worker", str(config)], stdout=log, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        try:
            if process.wait(timeout=600):
                raise RuntimeError(f"Review {output / 'replay.log'} for the failed bounty scenario")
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
        parser.error("Supply the candidate and a fresh replay directory")
