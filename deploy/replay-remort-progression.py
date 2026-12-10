#!/usr/bin/env python3
"""Replay the unchanged remort candidate in a fresh, isolated synthetic world.

The existing class replay supplies the reviewed namespace, ELF-library,
unprivileged chroot and read-only urandom helpers unchanged. Only the exact
candidate Bard stage is copied from world data; its approach rooms and both
characters are synthetic. A separate fixture may change those characters only
while the isolated game is stopped. No test command enters the candidate.
"""
import argparse
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import signal
import socket
import stat
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(__file__).resolve()
FIXTURE = SCRIPT.with_name("remort-progression-fixture.c")
ISOLATION = SCRIPT.with_name("replay-class-progression.py")
CLIENT = ROOT / "engine/tests/test_runtime.py"
CHARACTER, LOW_CHARACTER = "Remortreplay", "Lowreplay"
CHARACTERS = frozenset({CHARACTER, LOW_CHARACTER})
SIGNATURE = b"HOLLOWDEEP_SYNTHETIC_REMORT_REPLAY\n"
MUTATION_SIGNATURE = b"HOLLOWDEEP_STOPPED_SYNTHETIC_REMORT_WORLD\n"
MUTATION_MARKER = ".remort-fixture-mutation-window"
TOKEN_LINE = re.compile(r"(?m)^To confirm: remort confirm ([0-9a-f]{32})[ \t]*$")
REMORT_RESPONSE = re.compile(r"(?i)(?:remort|rebirth|class|level|preview|cancel|confirm|new life)")
MOVE_WAIT = re.compile(r"(?m)^Please wait ([1-9][0-9]*) more seconds?\.[ \t]*$")
MOVE_MAX_ATTEMPTS = 4
MOVE_WAIT_LIMIT = 5
MOVE_TIMEOUT = 20
SUCCESS = "Remort saved. Reconnect to begin your new life."
FORMAT = "hollowdeep-remort-progression-replay-v1"
PROVENANCE = ("candidate_manifest_sha256", "candidate_binary_sha256", "candidate_room_sha256",
              "source_commit", "runner_sha256", "fixture_source_sha256",
              "isolation_helper_sha256", "runtime_client_sha256")
REQUIRED_CHECKS = frozenset({
    "synthetic-seed", "level-security-ready", "level-denial", "first-eligibility",
    "class-denials", "readonly-status", "preview-readonly",
    "cancel-readonly", "canceled-token-denial", "stale-preview-denial", "first-forced-disconnect",
    "first-reset", "first-retention", "first-save-survives-cleanup", "first-kill-restart",
    "first-token-reuse-denial", "first-abrupt-reconnect", "bard-directory", "bard-public-route",
    "standard-training-cost", "native-training", "training-retention", "scroll-preview",
    "native-scroll-learning", "spell-save-abrupt-reconnect", "spell-save-kill-restart",
    "second-eligibility", "second-forced-disconnect", "second-reset", "second-retention", "second-reconnect",
    "second-token-reuse-denial", "candidate-unchanged",
})


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


isolation = module("remort_replay_isolation", ISOLATION)
stage = module("remort_replay_stage", SCRIPT.with_name("stage-remort-progression.py"))
telnet = isolation.telnet
digest, regular, namespaces = isolation.digest, isolation.regular, isolation.namespaces
PROMPT = isolation.PROMPT


def build_fixture(candidate, output):
    source = candidate / "src_3.00"
    regular(source / "main.o")
    fixture_object = output / "fixture.o"
    renamed_main = output / "fixture-native-main.o"
    executable = output / "remort-progression-fixture"
    quote = lambda value: shlex.quote(str(value))
    recipe = output / "fixture.mk"
    recipe.write_text(
        ".PHONY: remort-progression-replay-fixture\n"
        "remort-progression-replay-fixture:\n"
        f"\t$(CC) $(CFLAGS) -DHD_REMORT_PROGRESSION_FIXTURE -I. -c {quote(FIXTURE)} -o {quote(fixture_object)}\n"
        f"\tobjcopy --redefine-sym main=hd_remort_replay_original_main main.o {quote(renamed_main)}\n"
        f"\t$(CC) $(LDFLAGS) $(filter-out main.o,$(OBJECTS)) {quote(renamed_main)} {quote(fixture_object)} -o {quote(executable)} $(LDLIBS)\n"
    )
    with (output / "fixture-build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-C", str(source), "-f", "Makefile", "-f", str(recipe),
                        *(flag + "=1" for flag in stage.party.FLAGS), "remort-progression-replay-fixture"],
                       check=True, stdout=log, stderr=subprocess.STDOUT, timeout=120)
    if not isolation.elf32_header(executable):
        raise RuntimeError("The separate remort fixture is not ELF32/i386.")
    return executable


def prepare_rootfs(candidate, fixture, output):
    rootfs = output / "rootfs"
    rootfs.mkdir(mode=0o755)
    rootfs.chmod(0o755)
    isolation.system_directory(rootfs / "bin", rootfs)
    isolation.system_directory(rootfs / "etc", rootfs)
    for source, name in ((candidate / stage.BINARY, "hollowdeep"), (fixture, "remort-fixture")):
        destination = rootfs / "bin" / name
        shutil.copyfile(regular(source), destination)
        destination.chmod(0o755)
        for library in isolation.runtime_libraries(source):
            isolation.copy_runtime_library(library, rootfs)
    for name in ("player", "rooms", "objmon", "post", "log", "help", "hollowdeep-data",
                 "tmp", "var/lib/hollowdeep/gm-presence"):
        directory = rootfs / name
        isolation.system_directory(directory.parent, rootfs)
        directory.mkdir(mode=0o700, exist_ok=True)
        os.chown(directory, 65534, 65534)
        directory.chmod(0o700)
    for name in stage.HELP_NAMES:
        target = rootfs / "help" / name
        shutil.copyfile(regular(candidate / "help" / name), target)
        target.chmod(0o444)
    # This is the one reviewed public world-data exception. Never traverse or
    # copy a candidate room directory, player save, object template or roster.
    room = rootfs / stage.ROOM_PATH
    shutil.copyfile(regular(candidate / stage.ROOM_PATH), room)
    os.chown(room, 65534, 65534)
    room.chmod(0o600)
    (rootfs / ".remort-progression-replay").write_bytes(SIGNATURE)
    (rootfs / ".remort-progression-replay").chmod(0o444)
    for name, value in {
        "passwd": "nobody:x:65534:65534:Replay:/:/nonexistent\n",
        "group": "nogroup:x:65534:\n", "hosts": "127.0.0.1 localhost\n",
        "nsswitch.conf": "hosts: files\npasswd: files\ngroup: files\n",
    }.items():
        (rootfs / "etc" / name).write_text(value)
        (rootfs / "etc" / name).chmod(0o444)
    isolation.create_random_device(rootfs)
    if (digest(rootfs / "bin/hollowdeep") != digest(candidate / stage.BINARY) or
            digest(room) != digest(candidate / stage.ROOM_PATH)):
        raise RuntimeError("The isolated engine or Bard stage differs from the exact candidate.")
    return rootfs


def confirmation_token(response):
    matches = TOKEN_LINE.findall(response)
    if len(matches) != 1 or response.count("To confirm:") != 1:
        raise RuntimeError("A preview must provide exactly one complete 32-hex confirmation token.")
    return matches[0]


class Replay:
    def __init__(self, config, output):
        self.config, self.output = config, output
        self.rootfs = output / "rootfs"
        self.password = secrets.token_hex(6)
        self.process = self.client = self.port = None
        self.checks = []

    def check(self, name, condition, label):
        if name in {check["name"] for check in self.checks}:
            raise RuntimeError("Duplicate replay check identifier: " + name)
        self.checks.append({"name": name, "label": label, "passed": bool(condition)})
        print(("PASS: " if condition else "FAIL: ") + label, flush=True)
        if not condition:
            raise RuntimeError(label)

    @contextlib.contextmanager
    def mutation_window(self):
        if self.client is not None or (self.process is not None and self.process.poll() is None):
            raise RuntimeError("Synthetic fixture mutations require the isolated server to be stopped.")
        marker = self.rootfs / MUTATION_MARKER
        descriptor = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o444)
        try:
            os.fchmod(descriptor, 0o444)
            os.fchown(descriptor, 0, 0)
            with os.fdopen(descriptor, "wb") as stream:
                descriptor = -1
                stream.write(MUTATION_SIGNATURE)
                stream.flush()
                os.fsync(stream.fileno())
            yield
        finally:
            if descriptor >= 0:
                os.close(descriptor)
            marker.unlink()

    def fixture(self, operation, name=None):
        if operation == "inspect":
            if name not in CHARACTERS:
                raise RuntimeError("Only the two fixed synthetic characters may be inspected.")
            arguments = [operation, name]
            window = contextlib.nullcontext()
        elif operation in {"seed", "fund-training", "advance-bard"} and name is None:
            arguments = [operation]
            window = self.mutation_window()
        else:
            raise RuntimeError("Unknown synthetic remort fixture operation.")
        with window:
            result = subprocess.run(["/bin/remort-fixture", *arguments], cwd=self.rootfs,
                                    input=self.password + "\n" if operation == "seed" else "",
                                    text=True, capture_output=True, timeout=15,
                                    env=isolation.child_environment(), preexec_fn=isolation.jail(self.rootfs))
        if result.returncode:
            detail = result.stderr[-1200:].replace(self.password, "[redacted]")
            raise RuntimeError(f"Synthetic fixture {operation} failed ({result.returncode}): {detail}")
        data = json.loads(result.stdout)
        if not isinstance(data, dict):
            raise RuntimeError("Synthetic fixture returned an invalid snapshot.")
        return data

    def start(self):
        if self.process is not None and self.process.poll() is None:
            raise RuntimeError("The isolated server is already running.")
        if ((self.rootfs / MUTATION_MARKER).exists() or
                (self.rootfs / MUTATION_MARKER).is_symlink()):
            raise RuntimeError("The fixture mutation window is still open.")
        self.port = telnet.available_port(None)
        with (self.output / "server.log").open("ab") as log:
            self.process = subprocess.Popen(["/bin/hollowdeep", str(self.port)], cwd=self.rootfs,
                                            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                            env=isolation.child_environment(),
                                            preexec_fn=isolation.jail(self.rootfs))
        self.barrier()

    def barrier(self):
        telnet.wait_for_completed_quit(self.port, self.process, [self.password])

    def login(self, name=CHARACTER):
        if name not in CHARACTERS or self.client is not None:
            raise RuntimeError("Unexpected synthetic login or active client.")
        self.client = telnet.connect(self.port, self.process, [self.password], prompt_pattern=PROMPT)
        self.client.read_until("Please enter name: ", label="synthetic remort login")
        self.client.send(name)
        self.client.read_until("Please enter password: ", label="synthetic password prompt")
        self.client.send(self.password)
        self.client.read_until(PROMPT, label="synthetic character entry")

    def command(self, line, expected):
        return self.client.command(line, expected)

    def move(self, direction, room):
        destination = re.compile(r"(?m)^" + re.escape(room) + r"[ \t]*$")
        expected = re.compile(destination.pattern + "|" + MOVE_WAIT.pattern.replace("(?m)", ""))
        deadline = time.monotonic() + MOVE_TIMEOUT
        for attempt in range(MOVE_MAX_ATTEMPTS):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError("Native movement exceeded its bounded replay window.")
            self.client.send(direction)
            response = self.client.read_until(expected, prompt=True,
                                              label="native movement to " + room,
                                              timeout=min(12, remaining))
            arrived = destination.search(response)
            waits = list(MOVE_WAIT.finditer(response))
            if arrived and not waits:
                return response
            # Retry only a complete native no-move response. A wrong room,
            # unrelated output, ambiguous result, timeout or disconnect must
            # fail instead of risking another movement after an unseen move.
            remainder = MOVE_WAIT.sub("", PROMPT.sub("", response)).strip()
            if arrived or len(waits) != 1 or remainder:
                raise RuntimeError("Native movement did not confirm its destination or an unambiguous wait.")
            delay = int(waits[0].group(1))
            if (delay > MOVE_WAIT_LIMIT or attempt + 1 == MOVE_MAX_ATTEMPTS or
                    delay >= deadline - time.monotonic()):
                raise RuntimeError("Native movement cooldown exceeded its bounded replay allowance.")
            time.sleep(delay)
        raise RuntimeError("Native movement did not reach its expected room.")

    def snapshot(self, name=CHARACTER):
        return self.fixture("inspect", name)

    def record_hash(self, name=CHARACTER):
        if name not in CHARACTERS:
            raise RuntimeError("Unexpected synthetic record path.")
        return digest(regular(self.rootfs / "player" / name))

    def drop(self):
        if self.client is None:
            raise RuntimeError("An actual socket drop requires a connected character.")
        self.client.close()
        self.client = None
        self.barrier()

    def stop(self, *, abrupt=False):
        if self.client is not None:
            raise RuntimeError("Close the synthetic client before stopping its server.")
        if self.process is not None and self.process.poll() is None and abrupt:
            os.killpg(self.process.pid, signal.SIGKILL)
            self.process.wait(timeout=5)
        else:
            isolation.stop(self.process)
        self.process = None

    def preview(self, class_name, stats=""):
        response = self.command("remort preview " + class_name + (" " + stats if stats else ""), TOKEN_LINE)
        return confirmation_token(response), response

    def wait_preview(self, class_name, stats=""):
        # Native init_ply clears PSECOK. Poll the actual eligible-preview path
        # until it mints a valid token; never set its security flag in memory.
        deadline = time.monotonic() + 35
        line = "remort preview " + class_name + (" " + stats if stats else "")
        while True:
            response = self.command(line, REMORT_RESPONSE)
            if "To confirm:" in response:
                return confirmation_token(response), response
            if time.monotonic() >= deadline:
                raise RuntimeError("The native remort eligibility gate did not become ready within 35 seconds.")
            time.sleep(1)

    def confirm(self, token):
        if not re.fullmatch(r"[0-9a-f]{32}", token):
            raise RuntimeError("Unexpected remort token supplied to replay.")
        self.client.send("remort confirm " + token)
        self.client.read_until(SUCCESS, label="confirmed remort and reconnect notice")
        deadline = time.monotonic() + 12
        received = 0
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError("The isolated engine exited instead of disconnecting the remort client.")
            try:
                data = self.client.connection.recv(8192)
            except socket.timeout:
                continue
            if not data:
                self.client.close()
                self.client = None
                self.barrier()
                return
            received += len(data)
            if received > 128 * 1024:
                raise RuntimeError("The remort disconnect emitted excessive data.")
        raise RuntimeError("A confirmed remort did not close its socket within the bounded window.")

    def denied(self, line, name=CHARACTER):
        before = self.record_hash(name)
        response = self.command(line, REMORT_RESPONSE)
        return ("To confirm:" not in response and SUCCESS not in response and
                self.record_hash(name) == before)

    def retained(self, before, after, *, inventory=True):
        fields = ["race", "gold", "alignment", "proficiency", "realm", "quests_hex", "quest_receipt",
                  "preferences", "enchant_uses"]
        if inventory:
            fields.extend(("total_items", "top_items", "nested_items", "lesson", "equipped",
                           "inventory_hash", "keepsakes_hash"))
        # Login advances cooldown timestamps by offline time in this native
        # engine. Its duration and nonzero deadline must survive; reset-builder
        # unit tests separately assert exact in-memory timer preservation.
        cooldown = (after["prayer_cooldown"][1] == before["prayer_cooldown"][1] == 7200 and
                    before["prayer_cooldown"][0] <= after["prayer_cooldown"][0] <= int(time.time()) + 1)
        return cooldown and all(before[key] == after[key] for key in fields)

    def same_advancement(self, before, after):
        # The native train command raises HP/MP maxima without refilling the
        # pools. Ordinary reconnect cleanup may then commit natural recovery.
        # Reset transactions are checked separately for exact full starting
        # pools; persistence checks preserve maxima and valid current values.
        vitals = all(before[key][1] == after[key][1] and
                     (1 if key == "hp" else 0) <= after[key][0] <= after[key][1]
                     for key in ("hp", "mp"))
        return vitals and self.retained(before, after) and all(before[key] == after[key] for key in
            ("level", "class", "remorts", "experience", "stats", "spells_hex", "blocked"))

    def reset_matches(self, snapshot, seed, class_name, life):
        return (snapshot["level"] == 1 and snapshot["experience"] == 0 and
                snapshot["class"] == seed[class_name + "_class"] and snapshot["remorts"] == life and
                snapshot["blocked"] == 0 and snapshot["room"] == 1 and snapshot["stats"] == seed["reset_stats"] and
                snapshot["hp"] == [seed[class_name + "_hp"]] * 2 and
                snapshot["mp"] == [seed[class_name + "_mp"]] * 2 and
                snapshot["spells_hex"] == "00" * 16 and snapshot["equipped"] == 0)

    def run(self):
        seed = self.fixture("seed")
        initial = self.snapshot()
        self.check("synthetic-seed", initial["level"] == seed["level_cap"] == 60 and
                   initial["class"] == seed["mage_class"] and initial["remorts"] == 0 and
                   initial["total_items"] == 4 and initial["nested_items"] == 1 and initial["lesson"] == 1 and
                   initial["light"] == initial["fortune"] == 1 and initial["quest_receipt"] == 1,
                   "Fresh synthetic level-cap Mage has a verified life, nested possessions and a quest receipt")
        self.start()
        self.login(LOW_CHARACTER)
        deadline = time.monotonic() + 35
        progress = self.command("hclass progress", "TRAINING PROGRESS")
        while "Training approval is pending." in progress and time.monotonic() < deadline:
            time.sleep(1)
            progress = self.command("hclass progress", "TRAINING PROGRESS")
        self.check("level-security-ready", "Training approval is pending." not in progress and
                   "Mage level 59" in progress,
                   "The lower-level denial character passes the real native login security gate first")
        self.check("level-denial", self.denied("remort preview bard", LOW_CHARACTER),
                   "A level-59 character cannot preview remort and its saved bytes remain unchanged")
        self.drop()
        self.login()
        self.wait_preview("bard")
        self.command("remort cancel", REMORT_RESPONSE)
        self.check("first-eligibility", True,
                   "The level-cap Mage passes native security checks before read-only remort scenarios")
        self.check("class-denials", self.denied("remort preview mage") and self.denied("remort preview invalid"),
                   "Current and invalid classes are denied without changing the saved character")
        before_status = self.record_hash()
        for line in ("remort", "rebirth status", "hprogress"):
            self.command(line, REMORT_RESPONSE)
        self.check("readonly-status", self.record_hash() == before_status,
                   "Remort, rebirth and progression status leave the saved record byte-for-byte unchanged")
        before_preview = self.record_hash()
        canceled, _ = self.preview("bard")
        self.check("preview-readonly", self.record_hash() == before_preview,
                   "A complete token preview leaves the saved character unchanged")
        self.command("remort cancel", REMORT_RESPONSE)
        self.check("cancel-readonly", self.record_hash() == before_preview,
                   "Cancel leaves the saved character byte-for-byte unchanged")
        self.check("canceled-token-denial", self.denied("remort confirm " + canceled),
                   "A canceled preview token cannot be confirmed")
        stale, _ = self.preview("bard")
        self.move("south", "Remort Replay Arrival")
        self.check("stale-preview-denial", self.denied("remort confirm " + stale),
                   "Leaving the current class trainer invalidates a preview without a saved change")
        self.move("north", "Replay Mage Training Hall")
        first_token, _ = self.preview("bard")
        before_first = self.snapshot()
        self.confirm(first_token)
        self.check("first-forced-disconnect", self.client is None,
                   "Successful Mage-to-Bard remort flushes its notice and closes the actual socket")
        first = self.snapshot()
        self.check("first-reset", self.reset_matches(first, seed, "bard", 1),
                   "The atomic record has Bard level 1, XP 0, life 1, class starting HP/MP and no spells")
        self.check("first-retention", self.retained(before_first, first),
                   "Remort retains gold, nested items, quest receipt, proficiencies, preferences and cooldowns")
        self.barrier()
        self.check("first-save-survives-cleanup", self.snapshot() == first,
                   "Completed disconnect cleanup cannot overwrite the committed new-life record")
        self.stop(abrupt=True)
        self.start()
        self.login()
        self.check("first-kill-restart", self.same_advancement(first, self.snapshot()),
                   "The first remort survives SIGKILL, server restart and password-authenticated login")
        self.check("first-token-reuse-denial", self.denied("remort confirm " + first_token) and
                   self.snapshot()["remorts"] == 1,
                   "The prior connection's confirmation token cannot duplicate a remort")
        self.drop()
        self.login()
        self.check("first-abrupt-reconnect", self.same_advancement(first, self.snapshot()),
                   "An actual dropped socket and reconnect preserve the first saved new life")
        self.drop()
        self.stop()
        funded = self.fixture("fund-training")
        self.start()
        self.login()
        directory = self.command("hclass trainer", "LISTED CLASS TRAINING HALLS")
        self.check("bard-directory", "Kista Amphitheater Stage" in directory,
                   "The class directory lists the exact candidate public Bard trainer")
        for direction, room in (("east", "Replay Approach Gate"),
                                ("east", "Tower Lane/Ivory Way Intersection"),
                                ("east", "Kista Amphitheater Main Seating"),
                                ("north", "Kista Amphitheater Stage")):
            self.move(direction, room)
        self.check("bard-public-route", "Kista Amphitheater Stage" in self.command("look", "Kista Amphitheater Stage"),
                   "Ordinary movement reaches the exact Bard stage through its reviewed public approach")
        deadline = time.monotonic() + 35
        progress = self.command("hclass progress", "TRAINING PROGRESS")
        while "Ready: use train here" not in progress and time.monotonic() < deadline:
            time.sleep(1)
            progress = self.command("hclass progress", "TRAINING PROGRESS")
        gold = re.search(r"Gold: (\d+) / (\d+) cost; (\d+) more needed", progress)
        xp = re.search(r"XP: (\d+) / (\d+) required; (\d+) more needed", progress)
        self.check("standard-training-cost", "Ready: use train here" in progress and gold and xp and
                   tuple(map(int, gold.groups())) == (funded["gold"], 525, 0) and
                   tuple(map(int, xp.groups())) == (1050, 1050, 0),
                   "The first new-life level requires native standard XP 1050 and gold 525")
        self.command("train", "Congratulations, you made a level!")
        trained = self.snapshot()
        self.check("native-training", trained["level"] == 2 and trained["class"] == seed["bard_class"] and
                   trained["remorts"] == 1 and trained["gold"] == funded["gold"] - 525 and trained["experience"] == 1050,
                   "Actual native Bard training advances once and immediately saves the exact standard fee")
        adjusted = {**funded, "gold": trained["gold"]}
        self.check("training-retention", self.retained(adjusted, trained) and trained["spells_hex"] == "00" * 16,
                   "Bard training preserves the retained assets, verified life and empty new-life spellbook")
        scrolls = self.command("spells scrolls", "YOUR CARRIED SCROLLS")
        self.check("scroll-preview", "lesson -> light [available to learn]" in scrolls,
                   "A retained learning scroll is available again after remort")
        self.command("study lesson", "You learn the light spell.")
        learned = self.snapshot()
        self.check("native-scroll-learning", learned["light"] == 1 and learned["fortune"] == 0 and
                   learned["spells_hex"] == isolation.add_spell_bit("00" * 16, seed["light_spell_id"]) and
                   learned["lesson"] == 0 and learned["total_items"] == trained["total_items"] - 1 and
                   learned["nested_items"] == 1 and learned["keepsakes_hash"] == trained["keepsakes_hash"] and
                   self.retained(trained, learned, inventory=False),
                   "Actual study saves the new-life spell and consumes only its one learning scroll")
        self.drop()
        self.login()
        self.check("spell-save-abrupt-reconnect", self.same_advancement(learned, self.snapshot()),
                   "Training and scroll learning survive an actual socket drop and reconnect")
        self.drop()
        self.stop(abrupt=True)
        self.start()
        self.login()
        self.check("spell-save-kill-restart", self.same_advancement(learned, self.snapshot()) and
                   "light" in self.command("spells", "YOUR KNOWN SPELLS"),
                   "The trained level, learned spell and one consumption survive SIGKILL and restart")
        self.drop()
        self.stop()
        self.fixture("advance-bard")
        self.start()
        self.login()
        second_token, _ = self.wait_preview("mage", "13 13 13 13 13")
        self.check("second-eligibility", True,
                   "The second cap-life Bard passes its new connection's real eligibility checks")
        before_second = self.snapshot()
        self.confirm(second_token)
        self.check("second-forced-disconnect", self.client is None,
                   "Bard-to-Mage remort at the exact public stage also forces a clean no-save reconnect")
        second = self.snapshot()
        self.check("second-reset", self.reset_matches(second, seed, "mage", 2),
                   "A second remort increments life exactly once and resets the learned spell and advancement")
        self.check("second-retention", self.retained(before_second, second) and second["lesson"] == 0,
                   "Second remort retains the already-earned assets without restoring the consumed scroll or training fee")
        self.login()
        self.check("second-reconnect", self.same_advancement(second, self.snapshot()),
                   "The second new life reloads through ordinary password-authenticated login")
        self.check("second-token-reuse-denial", self.denied("remort confirm " + second_token) and
                   self.snapshot()["remorts"] == 2,
                   "Second-remort token reuse cannot increment the verified life again")
        self.drop()
        self.stop()
        self.check("candidate-unchanged", digest(self.rootfs / "bin/hollowdeep") == self.config["candidate_binary_sha256"],
                   "Every replay scenario used the unchanged candidate executable")
        return {"seed": seed, "first_remort": first, "after_learning": learned, "final": second,
                "fixture_setup": ["Fresh cap-level Mage and level-59 denial character",
                                  "Set earned XP to 1050 with the isolated game stopped",
                                  "Set trained Bard to level 60 with the isolated game stopped"]}


def worker(config_path):
    config = json.loads(regular(config_path).read_text())
    if (os.geteuid() != 0 or os.getpid() != 1 or
            any(namespaces()[key] == config["host_namespaces"][key] for key in ("net", "mnt", "pid"))):
        raise RuntimeError("Replay execution requires fresh mount, network and PID namespaces.")
    subprocess.run(["mount", "--make-rprivate", "/"], check=True, timeout=5)
    isolation.loopback()
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise RuntimeError("The replay network namespace contains an unexpected interface.")
    output = config_path.parent
    for path, key in ((output / "rootfs/bin/hollowdeep", "candidate_binary_sha256"),
                      (output / "rootfs" / stage.ROOM_PATH, "candidate_room_sha256"),
                      (SCRIPT, "runner_sha256"), (FIXTURE, "fixture_source_sha256"),
                      (ISOLATION, "isolation_helper_sha256"), (CLIENT, "runtime_client_sha256")):
        if digest(regular(path)) != config[key]:
            raise RuntimeError("An isolated replay input differs from its prepared provenance.")
    replay = Replay(config, output)
    receipt = {"format": FORMAT, "status": "failed", **{key: config[key] for key in PROVENANCE},
               "isolation": {"namespaces": namespaces(), "chroot": True, "uid": 65534, "gid": 65534}}
    try:
        receipt.update(replay.run())
        receipt["status"] = "passed"
    finally:
        if replay.client:
            replay.client.close()
        isolation.stop(replay.process)
        receipt["checks"] = replay.checks
        receipt["passed"] = sum(item["passed"] for item in replay.checks)
        receipt["failed"] = sum(not item["passed"] for item in replay.checks)
        (output / "replay.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    validate_receipt(receipt, config)
    print(f"REMORT PROGRESSION PRIVATE REPLAY: {receipt['passed']} passed, 0 failed", flush=True)


def validate_receipt(receipt, config):
    checks = receipt.get("checks")
    if (receipt.get("format") != FORMAT or receipt.get("status") != "passed" or
            receipt.get("failed") != 0 or not isinstance(checks, list) or not checks or
            receipt.get("passed") != len(checks) or
            any(not isinstance(check, dict) or check.get("passed") is not True or
                not isinstance(check.get("name"), str) for check in checks) or
            len({check["name"] for check in checks}) != len(checks) or
            not REQUIRED_CHECKS <= {check["name"] for check in checks} or
            any(receipt.get(field) != config[field] for field in PROVENANCE)):
        raise RuntimeError("The private remort replay did not produce every required passed check with exact provenance.")
    isolated = receipt.get("isolation", {})
    if (isolated.get("chroot") is not True or isolated.get("uid") != 65534 or isolated.get("gid") != 65534 or
            set(isolated.get("namespaces", {})) != {"net", "mnt", "pid"} or
            any(isolated["namespaces"][key] == config["host_namespaces"][key] for key in ("net", "mnt", "pid"))):
        raise RuntimeError("The replay receipt does not confirm fresh namespaces and the unprivileged chroot.")


def run(candidate, checksum, output):
    if os.geteuid() != 0:
        raise RuntimeError("Prepare this isolated native replay as root on the reviewed build host.")
    os.umask(0o077)
    candidate = candidate.resolve(strict=True)
    if any(candidate == root or root in candidate.parents for root in isolation.FORBIDDEN_ROOTS):
        raise RuntimeError("Use the private staged candidate, never a production world.")
    manifest = stage.tested_manifest(candidate, checksum)
    output = isolation.safe_output(output, candidate)
    output.mkdir(mode=0o700)
    fixture = build_fixture(candidate, output)
    prepare_rootfs(candidate, fixture, output)
    config = {"host_namespaces": namespaces(), "candidate_manifest_sha256": checksum,
              "candidate_binary_sha256": manifest["candidate"][stage.BINARY],
              "candidate_room_sha256": manifest["candidate"][stage.ROOM_PATH],
              "source_commit": manifest["source_commit"], "runner_sha256": digest(SCRIPT),
              "fixture_source_sha256": digest(FIXTURE), "isolation_helper_sha256": digest(ISOLATION),
              "runtime_client_sha256": digest(CLIENT)}
    config_path = output / "replay-config.json"
    config_path.write_text(json.dumps(config, indent=2) + "\n")
    with (output / "replay.log").open("wb") as log:
        process = subprocess.Popen(["unshare", "--mount", "--net", "--pid", "--fork", "--kill-child=KILL",
                                    "--mount-proc", sys.executable, "-B", str(SCRIPT), "--worker", str(config_path)],
                                   stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            result = process.wait(timeout=360)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=5)
            raise RuntimeError("Private remort replay exceeded its bounded runtime; the namespace was terminated.")
    stage.tested_manifest(candidate, checksum)
    for path, key in ((SCRIPT, "runner_sha256"), (FIXTURE, "fixture_source_sha256"),
                      (ISOLATION, "isolation_helper_sha256"), (CLIENT, "runtime_client_sha256")):
        if digest(regular(path)) != config[key]:
            raise RuntimeError("A replay source changed while the native scenarios were running.")
    if result:
        raise RuntimeError(f"Private remort replay failed; inspect {output / 'replay.log'} and fixture-build.log.")
    receipt = json.loads(regular(output / "replay.json").read_text())
    validate_receipt(receipt, config)
    print(f"REMORT PROGRESSION PRIVATE REPLAY PASSED: {receipt['passed']} checks", flush=True)
    print(f"Tested candidate manifest: {checksum}", flush=True)
    print(f"Private receipt: {output / 'replay.json'}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path, nargs="?")
    parser.add_argument("checksum", nargs="?")
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        if any((args.candidate, args.checksum, args.output)):
            parser.error("The namespace worker does not take replay preparation arguments.")
        worker(args.worker)
    elif args.candidate and args.checksum and args.output:
        run(args.candidate, args.checksum, args.output)
    else:
        parser.error("Supply CANDIDATE TESTED_MANIFEST_SHA256 NEW_PRIVATE_OUTPUT.")


if __name__ == "__main__":
    main()
