#!/usr/bin/env python3
"""Replay the exact housing candidate with disposable synthetic characters.

The unchanged candidate runs as nobody in fresh mount/network/PID namespaces
and a chroot. Only the 66 reviewed district/approach rooms and bounded help
files are copied. A separate, marker-protected ELF32 fixture seeds ten fixed
identities and mutates only stopped synthetic records. No production character
or save is used. Passing counts from earlier reconstructed bytes are invalid.
"""
import argparse
import contextlib
import hashlib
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
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(__file__).resolve()
FIXTURE = SCRIPT.with_name("home-ownership-fixture.c")
ISOLATION = SCRIPT.with_name("replay-class-progression.py")
ADAPTER = SCRIPT.with_name("stage-home-ownership.py")
CLIENT = ROOT / "engine/tests/test_runtime.py"
OWNER, GUEST, STRANGER, BUYER = "Homeowner", "Homeguest", "Homestranger", "Homebuyer"
CHARACTERS = (OWNER, GUEST, STRANGER, BUYER, "Homelow", "Homepoor",
              "Homealpha", "Homebeta", "Homegamma", "Homedelta")
INVITEES = (GUEST, BUYER, "Homelow", "Homepoor", "Homealpha", "Homebeta", "Homegamma", "Homedelta")
MUTATIONS = frozenset({"seed", "owner-arrival", "cap-owner", "poison-entry", "disease-entry",
                       "poison-login", "disease-login", "clear-affliction", "amenity-drain"})
ROOM_PATHS = ("rooms/r02034", *(f"rooms/r{number:05d}" for number in range(8500, 8565)))
ALLOWED_HELP = frozenset({"help.244", "help.243", "help.201", "help.84", "help.85", "help.46"})
SIGNATURE = b"HOLLOWDEEP_SYNTHETIC_HOME_OWNERSHIP\n"
MUTATION_SIGNATURE = b"HOLLOWDEEP_STOPPED_SYNTHETIC_HOME_OWNERSHIP\n"
MUTATION_MARKER = ".home-ownership-mutation-window"
BREATH_ID = "ffffffffffffffffffffffffffffff79"
LIFE_ID = "ffffffffffffffffffffffffffffff74"
TOKEN_LINE = re.compile(r"^To confirm: hhome confirm ([0-9a-f]{32})[ \t]*$", re.MULTILINE)
REMORT_TOKEN = re.compile(r"^To confirm: remort confirm ([0-9a-f]{32})[ \t]*$", re.MULTILINE)
HOME_RESPONSE = re.compile(r"(?i)(home|housing|guest|storage|permission|stored|retrieved|recover|choose)")
REMORT_RESPONSE = re.compile(r"(?i)(remort|rebirth|class|level|preview|cancel|confirm|new life)")
BUY_SUCCESS = "Home purchased for 100,000 gold. Ownership saved."
STORE_SUCCESS = "Item stored. Your inventory and home storage were saved together."
TAKE_SUCCESS = "Item retrieved. Your inventory and home storage were saved together."
FAILURE = "Housing action was not saved. Your character and belongings are unchanged."
DENIED_AFFLICTION = "Recover from poison or disease before entering a home."
REMORT_SUCCESS = "Remort saved. Reconnect to begin your new life."
FORMAT = "hollowdeep-home-ownership-replay-v2"
PROVENANCE = ("candidate_manifest_sha256", "candidate_binary_sha256", "source_commit",
              "runner_sha256", "fixture_source_sha256", "isolation_helper_sha256",
              "runtime_client_sha256", "stage_adapter_sha256", "world_manifest_sha256")
REQUIRED_CHECKS = frozenset({
    "native-help", "synthetic-characters", "synthetic-objects", "login-preserves-assets", "public-registry-route",
    "purchase-low-level", "purchase-low-gold", "purchase-location", "purchase-preview-readonly",
    "purchase-cross-socket", "purchase-cancel", "purchase-stale-location", "purchase-owner",
    "purchase-occupied-quote", "purchase-second-owner", "home-directory", "purchase-one-per-character", "purchase-one-use",
    "owner-entry", "storage-away-denied", "storage-readonly", "store-single", "store-occurrence",
    "store-nested", "take-nested", "storage-restricted", "guest-unknown", "guest-self",
    "guest-duplicate", "guest-limit", "guest-management-away", "guest-permissions", "stranger-entry-denied",
    "guest-private-storage", "guest-online-revocation", "guest-offline-owner", "guest-offline-revocation",
    "owner-login-home", "owner-ordinary-entry-denied", "stranger-ordinary-entry-denied",
    "native-home-command-guards", "storage-capacity", "storage-overflow", "storage-bad-slot",
    "world-restart", "filesystem-failure-unchanged", "filesystem-recovery",
    "poison-entry", "poison-login", "disease-entry", "disease-login",
    "remort-preview-readonly", "remort-disconnect", "remort-retains-property",
    "remort-owner-reentry", "remort-owner-storage", "remort-restart", "candidate-unchanged",
})

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


isolation = module("home_ownership_isolation", ISOLATION)
telnet = isolation.telnet
digest, regular, namespaces = isolation.digest, isolation.regular, isolation.namespaces
PROMPT = isolation.PROMPT


def stage_adapter():
    # Boundary tests can import the replay before the separately owned staging
    # adapter exists. A real run still requires its exact regular file.
    return module("home_ownership_stage", regular(ADAPTER))


def build_fixture(candidate, output, stage, fixture_defines=()):
    source = candidate / "src_3.00"
    original = regular(source / "main.o")
    original_hash = digest(original)
    fixture_object = output / "fixture.o"
    renamed_main = output / "fixture-native-main.o"
    executable = output / "home-ownership-fixture"
    quote = lambda value: shlex.quote(str(value))
    recipe = output / "fixture.mk"
    defines = " ".join(quote("-D" + name) for name in fixture_defines)
    recipe.write_text(
        ".PHONY: home-ownership-replay-fixture\n"
        "home-ownership-replay-fixture:\n"
        f"\t$(CC) $(CFLAGS) -DHD_HOME_OWNERSHIP_FIXTURE {defines} -I. -c {quote(FIXTURE)} -o {quote(fixture_object)}\n"
        f"\tobjcopy --redefine-sym main=hd_home_ownership_original_main main.o {quote(renamed_main)}\n"
        f"\t$(CC) $(LDFLAGS) $(filter-out main.o,$(OBJECTS)) {quote(renamed_main)} {quote(fixture_object)} -o {quote(executable)} $(LDLIBS)\n"
    )
    with (output / "fixture-build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-C", str(source), "-f", "Makefile", "-f", str(recipe),
                        *(flag + "=1" for flag in stage.party.FLAGS), "home-ownership-replay-fixture"],
                       check=True, stdout=log, stderr=subprocess.STDOUT, timeout=120)
    if digest(original) != original_hash or not isolation.elf32_header(executable):
        raise RuntimeError("The separate ownership fixture changed native main or is not ELF32/i386.")
    return executable


def world_paths(stage):
    rooms, helps = tuple(stage.ROOM_PATHS), tuple(stage.HELP_NAMES)
    if (len(rooms) != len(ROOM_PATHS) or set(rooms) != set(ROOM_PATHS) or
            len(helps) != len(set(helps)) or "help.244" not in helps or
            not set(helps) <= ALLOWED_HELP):
        raise RuntimeError("Housing replay requires exactly the reviewed 66 rooms and bounded help files.")
    return tuple(sorted(rooms)) + tuple("help/" + name for name in sorted(helps))


def prepare_rootfs(candidate, fixture, output, stage, paths=None):
    rootfs = output / "rootfs"
    rootfs.mkdir(mode=0o755)
    rootfs.chmod(0o755)
    isolation.system_directory(rootfs / "bin", rootfs)
    isolation.system_directory(rootfs / "etc", rootfs)
    for source, name in ((candidate / stage.BINARY, "hollowdeep"), (fixture, "ownership-fixture")):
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
    # Only this bounded candidate room/help allowlist is copied. Existing
    # player, object, journal and staff files are never copied into the jail.
    for relative in world_paths(stage) if paths is None else paths:
        source, target = regular(candidate / relative), rootfs / relative
        shutil.copyfile(source, target)
        os.chown(target, 65534, 65534)
        target.chmod(0o600)
        if digest(target) != digest(source):
            raise RuntimeError("A copied reviewed world file differs from the candidate.")
    marker = rootfs / ".home-ownership-replay"
    marker.write_bytes(SIGNATURE)
    marker.chmod(0o444)
    for name, value in {
        "passwd": "nobody:x:65534:65534:Replay:/:/nonexistent\n",
        "group": "nogroup:x:65534:\n", "hosts": "127.0.0.1 localhost\n",
        "nsswitch.conf": "hosts: files\npasswd: files\ngroup: files\n",
    }.items():
        (rootfs / "etc" / name).write_text(value)
        (rootfs / "etc" / name).chmod(0o444)
    isolation.create_random_device(rootfs)
    if digest(rootfs / "bin/hollowdeep") != digest(candidate / stage.BINARY):
        raise RuntimeError("The isolated reader differs from the exact candidate.")
    return rootfs



def confirmation_token(response, pattern=TOKEN_LINE):
    matches = pattern.findall(response)
    if len(matches) != 1 or response.count("To confirm:") != 1:
        raise RuntimeError("A preview must contain one exact complete confirmation token.")
    return matches[0]


def object_index(snapshot):
    """Independently validate and index every carried/stored object node."""
    if not isinstance(snapshot, dict):
        raise ValueError("Missing snapshot.")
    size = snapshot["prefix_bytes"]
    if type(size) is not int or not 1 <= size <= 4096:
        raise ValueError("Invalid object fingerprint width.")
    home = snapshot["home_summary"]
    result, locations = {}, {}
    for location, count_key in (("inventory", "inventory_nodes"), ("vault", "vault_nodes")):
        entries = snapshot[location]
        if (not isinstance(entries, list) or type(snapshot[count_key]) is not int or
                snapshot[count_key] != len(entries) or len(entries) > (20 if location == "vault" else 80)):
            raise ValueError("Object capacity or count differs.")
        group = {}
        for item in entries:
            if not isinstance(item, dict) or set(item) != {"id", "root", "parent", "depth", "slot", "prefix"}:
                raise ValueError("Incomplete object fingerprint.")
            identity = item["id"]
            if (any(type(item[key]) is not int for key in ("id", "root", "parent", "depth", "slot")) or
                    not 97001 <= identity <= 98004 or identity in result or
                    not 0 <= item["depth"] <= 7 or not isinstance(item["prefix"], str) or
                    not re.fullmatch(r"[0-9a-f]{" + str(size * 2) + "}", item["prefix"])):
                raise ValueError("Invalid or duplicate synthetic object.")
            if location == "inventory" and item["slot"] != 0:
                raise ValueError("Carried objects cannot name a vault slot.")
            if location == "vault" and (not isinstance(home, dict) or
                    type(home.get("slots")) is not int or not 1 <= item["slot"] <= home["slots"]):
                raise ValueError("Stored object has an invalid slot.")
            group[identity] = item
            result[identity] = (item["prefix"], item["root"], item["parent"], item["depth"])
            locations[identity] = location
        for identity, item in group.items():
            if item["parent"] == 0:
                if item["root"] != identity or item["depth"] != 0:
                    raise ValueError("Invalid subtree root.")
            else:
                parent = group.get(item["parent"])
                if (not parent or parent["root"] != item["root"] or
                        parent["slot"] != item["slot"] or parent["depth"] + 1 != item["depth"]):
                    raise ValueError("Missing or mis-parented object.")
            root = group.get(item["root"])
            if not root or root["parent"] != 0:
                raise ValueError("Missing object root.")
        if location == "vault":
            roots = [item for item in entries if item["parent"] == 0]
            if home is None:
                if entries or snapshot["home"] != "":
                    raise ValueError("Vault exists without ownership.")
            elif (not isinstance(home, dict) or set(home) != {"plot", "revision", "guests", "slots"} or
                  type(home["plot"]) is not int or not 1 <= home["plot"] <= 64 or
                  type(home["revision"]) is not int or home["revision"] < 1 or
                  type(home["slots"]) is not int or home["slots"] != len(roots) or
                  sorted(item["slot"] for item in roots) != list(range(1, len(roots) + 1)) or
                  not isinstance(home["guests"], list) or len(home["guests"]) > 8 or
                  len(set(home["guests"])) != len(home["guests"]) or
                  any(not isinstance(name, str) or not re.fullmatch(r"[A-Z][a-z]{2,18}", name)
                      for name in home["guests"]) or not snapshot["home"]):
                raise ValueError("Malformed home metadata.")
    return result, locations


def same_receipts(before, after, *, remort=False):
    try:
        old, new = before["receipts"], after["receipts"]
        if (not isinstance(old, dict) or not isinstance(new, dict) or
                before["claims"] != len(old) or after["claims"] != len(new) or
                not set(old) <= set(new) or set(new) - set(old) - {BREATH_ID} or
                any(not re.fullmatch(r"[0-9a-f]{32}", key) or not re.fullmatch(r"[0-9a-f]{64}", value)
                    for key, value in new.items())):
            return False
        for key, value in old.items():
            if key == BREATH_ID:
                continue
            if remort and key == LIFE_ID:
                if value[:56] != new[key][:56] or int(new[key][56:], 16) != int(value[56:], 16) + 1:
                    return False
            elif new[key] != value:
                return False
        return not remort or LIFE_ID in old
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


def assets_preserved(before, after, *, room=None, remort=False):
    try:
        fields = ("name", "race", "gold", "quests", "proficiency", "realm", "roster", "home",
                  "home_summary", "quest_receipt", "prefix_bytes")
        if not remort:
            fields += ("class", "level", "experience", "remorts", "blocked", "spells", "version")
        return (all(before[key] == after[key] for key in fields) and
                object_index(before) == object_index(after) and same_receipts(before, after, remort=remort) and
                (room is None or after["room"] == room))
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


def transferred(before, after, ids, *, deposit):
    try:
        old, old_locations = object_index(before)
        new, new_locations = object_index(after)
        ids = set(ids)
        source, destination = ("inventory", "vault") if deposit else ("vault", "inventory")
        if not ids or old != new or any(old_locations.get(key) != source or new_locations.get(key) != destination for key in ids):
            return False
        if any(old_locations[key] != new_locations[key] for key in old if key not in ids):
            return False
        first, last = before["home_summary"], after["home_summary"]
        return (last["plot"] == first["plot"] and last["guests"] == first["guests"] and
                last["revision"] == first["revision"] + 1 and
                last["slots"] == first["slots"] + (1 if deposit else -1) and
                all(before[key] == after[key] for key in ("name", "class", "level", "race", "gold",
                    "experience", "remorts", "blocked", "room", "quests", "spells", "proficiency", "realm",
                    "roster", "quest_receipt", "version", "prefix_bytes")) and
                same_receipts(before, after))
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


def guest_changed(before, after, guests):
    try:
        first, last = before["home_summary"], after["home_summary"]
        return (last["plot"] == first["plot"] and last["revision"] == first["revision"] + 1 and
                set(last["guests"]) == set(guests) and len(last["guests"]) == len(guests) and
                last["slots"] == first["slots"] and object_index(before) == object_index(after) and
                all(before[key] == after[key] for key in ("name", "class", "level", "race", "gold",
                    "experience", "remorts", "blocked", "quests", "spells", "proficiency", "realm",
                    "roster", "quest_receipt", "version", "prefix_bytes")) and same_receipts(before, after))
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


class Replay:
    def __init__(self, config, output):
        self.config, self.output = config, output
        self.rootfs = output / "rootfs"
        self.password = secrets.token_hex(6)
        self.process = self.port = None
        self.clients = {}
        self.checks = []

    def check(self, name, condition, label):
        if name not in REQUIRED_CHECKS or name in {check["name"] for check in self.checks}:
            raise RuntimeError("Unexpected or duplicate replay phase: " + name)
        self.checks.append({"name": name, "label": label, "passed": bool(condition)})
        print(("PASS: " if condition else "FAIL: ") + label, flush=True)
        if not condition:
            raise RuntimeError(label)

    @contextlib.contextmanager
    def mutation_window(self):
        if self.clients or (self.process is not None and self.process.poll() is None):
            raise RuntimeError("Fixture mutations require every client closed and the synthetic server stopped.")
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
        if operation == "inspect" and name in CHARACTERS:
            arguments, window = [operation, name], contextlib.nullcontext()
        elif operation in MUTATIONS and name is None:
            arguments, window = [operation], self.mutation_window()
        else:
            raise RuntimeError("Unknown fixed synthetic fixture operation or character.")
        with window:
            result = subprocess.run(["/bin/ownership-fixture", *arguments], cwd=self.rootfs,
                                    input=self.password + "\n" if operation == "seed" else "",
                                    text=True, capture_output=True, timeout=15,
                                    env=isolation.child_environment(), preexec_fn=isolation.jail(self.rootfs))
        if result.returncode:
            detail = result.stderr[-1200:].replace(self.password, "[redacted]")
            raise RuntimeError(f"Synthetic fixture {operation} failed ({result.returncode}): {detail}")
        data = json.loads(result.stdout)
        if not isinstance(data, dict):
            raise RuntimeError("Synthetic fixture did not return an object.")
        return data

    def snapshot(self, name=OWNER):
        data = self.fixture("inspect", name)
        object_index(data)
        return data

    def record_hash(self, name=OWNER):
        if name not in CHARACTERS:
            raise RuntimeError("Unknown synthetic record.")
        return digest(regular(self.rootfs / "player" / name))

    def start(self):
        if self.process is not None and self.process.poll() is None:
            raise RuntimeError("Synthetic server is already running.")
        marker = self.rootfs / MUTATION_MARKER
        if marker.exists() or marker.is_symlink():
            raise RuntimeError("Synthetic mutation marker is still open.")
        self.port = telnet.available_port(None)
        with (self.output / "server.log").open("ab") as log:
            self.process = subprocess.Popen(["/bin/hollowdeep", str(self.port)], cwd=self.rootfs,
                                            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                            env=isolation.child_environment(),
                                            preexec_fn=isolation.jail(self.rootfs))
        self.barrier()

    def barrier(self):
        telnet.wait_for_completed_quit(self.port, self.process, [self.password])

    def login(self, name):
        if name not in CHARACTERS or name in self.clients:
            raise RuntimeError("Unknown or already connected synthetic player.")
        client = telnet.connect(self.port, self.process, [self.password], prompt_pattern=PROMPT)
        self.clients[name] = client
        client.read_until("Please enter name: ", label="synthetic housing login")
        client.send(name)
        client.read_until("Please enter password: ", label="synthetic housing password")
        client.send(self.password)
        return client.read_until(PROMPT, label="synthetic housing entry")

    def command(self, name, line, expected):
        if name not in self.clients:
            raise RuntimeError("The synthetic character is not connected.")
        return self.clients[name].command(line, expected)

    def action(self, name, line, expected):
        deadline = time.monotonic() + 35
        # Do not mistake an asynchronous arrival or revocation notice (which
        # can contain a character's Home-prefixed name) for this command's reply.
        body = expected.pattern if isinstance(expected, re.Pattern) else re.escape(expected)
        flags = expected.flags if isinstance(expected, re.Pattern) else 0
        accepted = re.compile("(?:" + body + ")|Housing approval is pending\\. Try again shortly\\.", flags)
        while True:
            response = self.command(name, line, accepted)
            if "Housing approval is pending. Try again shortly." in response:
                if time.monotonic() >= deadline:
                    raise RuntimeError("Housing approval did not become ready in 35 seconds.")
                time.sleep(1)
                continue
            matched = expected.search(response) if isinstance(expected, re.Pattern) else expected in response
            if not matched:
                raise RuntimeError("Unexpected housing response for " + line + ": " + response[-700:])
            return response

    def quote(self, name):
        return confirmation_token(self.action(name, "hhome buy", TOKEN_LINE))

    def route(self, name):
        self.command(name, "north", "Tower Lane/Ivory Way Intersection")
        self.command(name, "go residences", "Housing Registry")
        self.command(name, "save", "Player saved.")
        if self.snapshot(name)["room"] != 8500:
            raise RuntimeError("The named public approach did not reach the Registry.")

    def drop(self, name=None):
        names = tuple(self.clients) if name is None else (name,)
        for current in names:
            if current not in self.clients:
                raise RuntimeError("Cannot drop an unconnected synthetic character.")
            self.clients.pop(current).close()
        self.barrier()

    def stop(self, *, abrupt=False):
        if self.clients:
            raise RuntimeError("Close every synthetic client before stopping the server.")
        if self.process is not None and self.process.poll() is None and abrupt:
            os.killpg(self.process.pid, signal.SIGKILL)
            self.process.wait(timeout=5)
        else:
            isolation.stop(self.process)
        self.process = None

    def entered(self, name, owner=OWNER):
        command = "hhome enter" if name == owner else "hhome enter " + owner
        self.action(name, command, f"You entered {owner}'s home.")
        return self.snapshot(name)

    def leave(self, name):
        self.action(name, "hhome leave", "You returned to the Housing Registry.")
        return self.snapshot(name)

    def store(self, keyword, ids, *, occurrence=None):
        before = self.snapshot()
        command = "hhome store " + keyword + ("" if occurrence is None else " " + str(occurrence))
        self.action(OWNER, command, STORE_SUCCESS)
        after = self.snapshot()
        if not transferred(before, after, ids, deposit=True):
            raise RuntimeError("A native deposit failed exact object conservation: " + keyword)
        return after

    def take(self, identity):
        before = self.snapshot()
        root = next(item for item in before["vault"] if item["id"] == identity and item["parent"] == 0)
        ids = {item["id"] for item in before["vault"] if item["root"] == identity}
        self.action(OWNER, "hhome take " + str(root["slot"]), TAKE_SUCCESS)
        after = self.snapshot()
        if not transferred(before, after, ids, deposit=False):
            raise RuntimeError("A native withdrawal failed exact subtree conservation.")
        return after

    def acl(self, name, allow=True):
        before = self.snapshot()
        guests = set(before["home_summary"]["guests"])
        guests.add(name) if allow else guests.remove(name)
        self.action(OWNER, "hhome " + ("allow " if allow else "revoke ") + name,
                    "Guest permission saved." if allow else "Guest permission revoked.")
        after = self.snapshot()
        if not guest_changed(before, after, guests):
            raise RuntimeError("Guest change did not preserve exact property and character assets.")
        return after

    def wait_remort(self):
        deadline = time.monotonic() + 35
        while True:
            response = self.command(OWNER, "remort preview bard", REMORT_RESPONSE)
            if "To confirm:" in response:
                return confirmation_token(response, REMORT_TOKEN)
            if time.monotonic() >= deadline:
                raise RuntimeError("Remort approval did not become ready in 35 seconds.")
            time.sleep(1)

    def remort(self, token):
        if not re.fullmatch(r"[0-9a-f]{32}", token):
            raise RuntimeError("Invalid replay remort token.")
        client = self.clients[OWNER]
        client.send("remort confirm " + token)
        client.read_until(REMORT_SUCCESS, label="confirmed remort")
        deadline, received = time.monotonic() + 12, 0
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError("The engine exited instead of disconnecting the remorted character.")
            try:
                data = client.connection.recv(8192)
            except socket.timeout:
                continue
            if not data:
                client.close()
                del self.clients[OWNER]
                self.barrier()
                return
            received += len(data)
            if received > 128 * 1024:
                raise RuntimeError("Excessive remort disconnect output.")
        raise RuntimeError("Remort did not actually close its socket.")

    def run(self):
        seed = self.fixture("seed")
        initial = {name: self.snapshot(name) for name in CHARACTERS}
        self.check("synthetic-characters", seed["characters"] == 10 and seed["level_cap"] == 60 and
                   all(initial[name]["home"] == "" and initial[name]["home_summary"] is None and
                       initial[name]["remorts"] == 0 and initial[name]["quest_receipt"] == 1
                       for name in CHARACTERS),
                   "Ten fixed synthetic characters start with verified life/quest records and no property")
        self.check("synthetic-objects", initial[OWNER]["inventory_nodes"] == 21 and
                   initial[BUYER]["inventory_nodes"] == 4 and initial[OWNER]["roster"] != "" and
                   set(object_index(initial[OWNER])[0]) == set(range(97001, 97008)) | set(range(97101, 97115)),
                   "Independent inventory parsing recognizes 21 unique owner nodes and four restricted buyer objects")
        self.start()
        for name in (OWNER, GUEST, STRANGER, BUYER, "Homelow", "Homepoor"):
            self.login(name)
        self.check("login-preserves-assets",
                   all(assets_preserved(initial[name], self.snapshot(name)) for name in self.clients),
                   "Native password logins preserve exact synthetic possessions, receipts and roster")
        for name in (OWNER, GUEST, BUYER, "Homelow", "Homepoor"):
            self.route(name)
        self.check("public-registry-route",
                   all(self.snapshot(name)["room"] == 8500 for name in (OWNER, GUEST, BUYER, "Homelow", "Homepoor")),
                   "Ordinary north and residences movement reach the actual staged Registry")
        self.quote(OWNER)
        self.action(OWNER, "hhome cancel", "Home purchase quote canceled")
        for name, phase, expected in (("Homelow", "purchase-low-level", "require level 5"),
                                      ("Homepoor", "purchase-low-gold", "need 100,000 gold")):
            before = self.snapshot(name)
            self.action(name, "hhome buy", expected)
            self.check(phase, assets_preserved(before, self.snapshot(name)), name + " cannot buy and loses no assets")
        self.command(OWNER, "out", "Tower Lane/Ivory Way Intersection")
        self.command(OWNER, "save", "Player saved.")
        before = self.snapshot()
        self.action(OWNER, "hhome buy", "require level 5 at the Housing Registry")
        self.check("purchase-location", assets_preserved(before, self.snapshot(), room=2034),
                   "A qualified character cannot buy away from the Registry")
        self.command(OWNER, "go residences", "Housing Registry")
        self.command(OWNER, "save", "Player saved.")
        before_hash = self.record_hash()
        first = self.quote(OWNER)
        self.check("purchase-preview-readonly", self.record_hash() == before_hash,
                   "A price/plot preview does not write the player's record")
        before_buyer = self.snapshot(BUYER)
        self.action(BUYER, "hhome confirm " + first, "no active home purchase quote")
        self.check("purchase-cross-socket", assets_preserved(before_buyer, self.snapshot(BUYER)),
                   "Another character cannot use the owner's confirmation code")
        self.action(OWNER, "hhome cancel", "Home purchase quote canceled")
        self.action(OWNER, "hhome confirm " + first, "no active home purchase quote")
        self.check("purchase-cancel", self.record_hash() == before_hash,
                   "Cancel consumes the quote without spending or saving")
        stale = self.quote(OWNER)
        before_stale = self.snapshot()
        self.command(OWNER, "out", "Tower Lane/Ivory Way Intersection")
        self.action(OWNER, "hhome confirm " + stale, "Home confirmation is invalid")
        self.command(OWNER, "go residences", "Housing Registry")
        self.check("purchase-stale-location", assets_preserved(before_stale, self.snapshot(), room=8500),
                   "Leaving the quoted location invalidates confirmation without a purchase")
        owner_quote, buyer_quote = self.quote(OWNER), self.quote(BUYER)
        before_owner, before_buyer = self.snapshot(), self.snapshot(BUYER)
        self.action(OWNER, "hhome confirm " + owner_quote, BUY_SUCCESS)
        purchased = self.snapshot()
        self.check("purchase-owner", purchased["version"] == 3 and purchased["gold"] == before_owner["gold"] - 100000 and
                   purchased["home_summary"] == {"plot": 1, "revision": 1, "guests": [], "slots": 0} and
                   object_index(before_owner) == object_index(purchased) and
                   before_owner["roster"] == purchased["roster"] and same_receipts(before_owner, purchased),
                   "One confirmed purchase debits exactly 100000 gold and atomically creates plot1")
        self.action(BUYER, "hhome confirm " + buyer_quote, FAILURE)
        self.check("purchase-occupied-quote", assets_preserved(before_buyer, self.snapshot(BUYER)) and
                   "HOLLOWDEEP HOMES" in self.action(BUYER, "hhome status", "HOLLOWDEEP HOMES"),
                   "A competing stale plot quote fails without charging or disconnecting its buyer")
        self.action(BUYER, "hhome confirm " + self.quote(BUYER), BUY_SUCCESS)
        bought = self.snapshot(BUYER)
        self.check("purchase-second-owner", bought["home_summary"]["plot"] == 2 and
                   bought["gold"] == before_buyer["gold"] - 100000 and
                   self.snapshot()["home_summary"]["plot"] == 1,
                   "The second purchaser receives a distinct plot and one exact charge")
        directory = self.action(OWNER, "hhome list", "Available plots: 62 of 64.")
        self.check("home-directory", "Plot 1: Homeowner" in directory and "Plot 2: Homebuyer" in directory,
                   "The public directory reports both exact owners and the remaining finite plot count")
        before = self.snapshot()
        self.action(OWNER, "hhome buy", "You already own a home")
        self.check("purchase-one-per-character", assets_preserved(before, self.snapshot()),
                   "Existing ownership prevents a second purchase")
        self.action(OWNER, "hhome confirm " + owner_quote, "no active home purchase quote")
        self.check("purchase-one-use", assets_preserved(before, self.snapshot()),
                   "A successful purchase confirmation cannot be reused")
        help_text = self.clients[OWNER].command("help hhome", "PERSONAL HOMES", paginate=True, empty_page_eof=True)
        self.check("native-help", "hhome store" in help_text and "hhome revoke" in help_text,
                   "The staged in-game home help exposes real storage and guest commands")
        before = self.snapshot()
        self.action(OWNER, "hhome storage", "YOUR HOME STORAGE:")
        self.action(OWNER, "hhome store keepsake", "inside their own home")
        self.check("storage-away-denied", assets_preserved(before, self.snapshot()),
                   "A storage mutation away from the owner's home leaves every item unchanged")
        entered = self.entered(OWNER)
        self.check("owner-entry", entered["room"] == 8501 and assets_preserved(before, entered),
                   "Only the explicit owner entry reaches and checkpoints plot1")
        before_hash = self.record_hash()
        self.action(OWNER, "hhome status", "Storage:")
        self.action(OWNER, "home status", "HOLLOWDEEP HOMES")
        self.action(OWNER, "hhome storage", "YOUR HOME STORAGE:")
        self.action(OWNER, "hhome guests", "YOUR HOME GUESTS:")
        self.check("storage-readonly", self.record_hash() == before_hash,
                   "Property, storage and guest inspection do not write the character")
        self.check("store-single", self.store("keepsake", {97001})["vault_nodes"] == 1,
                   "A single item is conserved across an atomic inventory-to-vault transfer")
        # Native inventory sorting determines occurrence order. Resolve it from
        # the actual independent snapshot rather than assuming insertion order.
        tokens = [entry for entry in self.snapshot()["inventory"] if entry["id"] in (97002, 97003)]
        selected = tokens[1]["id"]
        self.check("store-occurrence", self.store("token", {selected}, occurrence=2)["vault_nodes"] == 2,
                   "The second matching keyword selects exactly one intended token")
        self.check("store-nested", self.store("satchel", {97004, 97005, 97006})["vault_nodes"] == 5,
                   "Nested container contents count separately and retain their exact scalar fields")
        self.check("take-nested", self.take(97004)["vault_nodes"] == 2,
                   "A withdrawal restores the whole nested subtree and native parent pointers")
        self.entered(BUYER, BUYER)
        restricted = self.snapshot(BUYER)
        for word in ("questmark", "temporary", "permanent", "coins"):
            self.action(BUYER, "hhome store " + word, FAILURE)
        self.check("storage-restricted", assets_preserved(restricted, self.snapshot(BUYER)),
                   "Quest, temporary, permanent and money objects cannot enter the vault")
        self.leave(BUYER)
        before = self.snapshot()
        self.action(OWNER, "hhome allow Nobodyhere", FAILURE)
        self.check("guest-unknown", assets_preserved(before, self.snapshot()),
                   "A nonexistent named character does not consume a guest slot")
        self.action(OWNER, "hhome allow Homeowner", "Choose another saved character")
        self.check("guest-self", assets_preserved(before, self.snapshot()),
                   "An owner cannot add their own name as a guest")
        self.leave(OWNER)
        away = self.acl(GUEST)
        self.check("guest-management-away", away["room"] == 8500 and GUEST in away["home_summary"]["guests"],
                   "An owner can save an explicit guest invitation while away from the home")
        before = self.snapshot()
        self.action(OWNER, "hhome allow Homeguest", FAILURE)
        self.check("guest-duplicate", assets_preserved(before, self.snapshot()),
                   "Duplicate invitation does not change revision or capacity")
        for name in INVITEES[1:]:
            self.acl(name)
        before = self.snapshot()
        self.action(OWNER, "hhome allow Homestranger", FAILURE)
        self.check("guest-limit", len(before["home_summary"]["guests"]) == 8 and assets_preserved(before, self.snapshot()),
                   "Eight named guests fill the list and a ninth is rejected unchanged")
        self.entered(OWNER)
        self.check("guest-permissions", self.entered(GUEST)["room"] == 8501,
                   "An explicitly invited character can enter from the Registry")
        # The deliberately hostile synthetic ordinary exit must not bypass the
        # central home-insertion guard even when the destination room is valid.
        before_stranger = self.snapshot(STRANGER)
        self.command(STRANGER, "go private", "Enter homes with hhome enter")
        self.command(STRANGER, "save", "Player saved.")
        self.check("stranger-ordinary-entry-denied", assets_preserved(before_stranger, self.snapshot(STRANGER), room=1),
                   "An ordinary exit cannot insert a stranger into a private room")
        self.route(STRANGER)
        before_stranger = self.snapshot(STRANGER)
        self.action(STRANGER, "hhome enter Homeowner", "do not have guest permission")
        self.check("stranger-entry-denied", assets_preserved(before_stranger, self.snapshot(STRANGER), room=8500),
                   "The explicit entry command denies an uninvited character")
        before_owner, before_guest = self.snapshot(), self.snapshot(GUEST)
        for command in ("hhome storage", "hhome take 1", "hhome store keepsake", "hhome allow Homestranger"):
            self.action(GUEST, command, "You do not own a home")
        self.check("guest-private-storage", assets_preserved(before_owner, self.snapshot()) and
                   assets_preserved(before_guest, self.snapshot(GUEST)),
                   "A named guest cannot inspect or mutate the owner's vault or invitations")
        self.acl(GUEST, allow=False)
        self.check("guest-online-revocation", self.snapshot(GUEST)["room"] == 8500 and
                   assets_preserved(before_guest, self.snapshot(GUEST)),
                   "Revoking an online visitor atomically returns them to the Registry")
        self.acl(GUEST)
        self.drop(OWNER)
        self.entered(GUEST)
        self.check("guest-offline-owner", self.snapshot(GUEST)["room"] == 8501,
                   "A saved invitation remains usable while its owner is offline")
        self.drop(GUEST)
        self.login(OWNER)
        self.check("owner-login-home", self.snapshot()["room"] == 8501,
                   "A permitted owner login resumes the saved home")
        self.acl(GUEST, allow=False)
        before_guest = self.snapshot(GUEST)
        self.login(GUEST)
        self.check("guest-offline-revocation", assets_preserved(before_guest, self.snapshot(GUEST), room=8500),
                   "A revoked offline visitor is checkpointed outside before native insertion")
        self.acl(GUEST)
        before = self.snapshot()
        for command in ("drop pebble", "get keepsake", "put pebble satchel", "give pebble Homeguest",
                        "wear pebble", "cast light", "sing", "defecate", "raise skeleton", "mount horse"):
            self.command(OWNER, command, "Homes are for visiting and safe storage")
        self.check("native-home-command-guards", assets_preserved(before, self.snapshot(), room=8501),
                   "Native item, magic and companion commands cannot bypass private home policy")
        self.store("satchel", {97004, 97005, 97006})
        other = 97002 if selected == 97003 else 97003
        self.store("token", {other})
        self.store("lesson", {97007})
        for _ in range(13):
            pebble = next(entry["id"] for entry in self.snapshot()["inventory"] if 97101 <= entry["id"] <= 97114)
            self.store("pebble", {pebble})
        full = self.snapshot()
        self.check("storage-capacity", full["vault_nodes"] == 20 and full["home_summary"]["slots"] == 18 and
                   full["inventory_nodes"] == 1,
                   "Twenty total nodes fill eighteen slots without treating containers as one item")
        self.action(OWNER, "hhome store pebble", FAILURE)
        self.check("storage-overflow", assets_preserved(full, self.snapshot()),
                   "The twenty-first node is rejected with exact inventory and vault conservation")
        for command in ("hhome take 999", "hhome take 0"):
            self.action(OWNER, command, re.compile(r"(?:not saved|HOME:|slot|number)", re.I))
        self.check("storage-bad-slot", assets_preserved(full, self.snapshot()),
                   "Invalid slot selections cannot retrieve or delete another item")
        self.drop()
        self.stop(abrupt=True)
        self.start()
        self.login(OWNER)
        self.check("world-restart", assets_preserved(full, self.snapshot(), room=8501),
                   "A populated home, guests, roster and all possessions survive SIGKILL and native restart")
        self.drop()
        self.stop()
        self.fixture("owner-arrival")
        self.start()
        self.login(OWNER)
        before = self.snapshot()
        self.command(OWNER, "go private", "Enter homes with hhome enter")
        self.command(OWNER, "save", "Player saved.")
        self.check("owner-ordinary-entry-denied", assets_preserved(before, self.snapshot(), room=1),
                   "Even an owner cannot bypass explicit entry through an ordinary inbound exit")
        self.route(OWNER)
        self.entered(OWNER)
        # Inject one real filesystem failure, without modifying any character
        # bytes. Read access remains available; restore write permission only
        # after all clients and the server are stopped.
        before = self.snapshot()
        directory = self.rootfs / "player"
        if directory.is_symlink() or not directory.is_dir() or directory.stat().st_mode & 0o777 != 0o700:
            raise RuntimeError("Unexpected synthetic player directory before fault injection.")
        directory.chmod(0o500)
        try:
            self.action(OWNER, "hhome take 1", FAILURE)
            self.action(OWNER, "hhome status", "HOLLOWDEEP HOMES")
            self.check("filesystem-failure-unchanged", assets_preserved(before, self.snapshot()),
                       "A real unwritable player directory rejects a transfer without disconnect or item loss")
        finally:
            self.drop()
            self.stop()
            directory.chmod(0o700)
        self.start()
        self.login(OWNER)
        identity = next(item["id"] for item in self.snapshot()["vault"] if item["slot"] == 1 and item["parent"] == 0)
        self.check("filesystem-recovery", self.take(identity)["home_summary"]["revision"] == before["home_summary"]["revision"] + 1,
                   "Restored filesystem permissions permit exactly one subsequent withdrawal")
        self.drop()
        self.stop()
        for condition in ("poison", "disease"):
            for location in ("entry", "login"):
                phase = condition + "-" + location
                owner_assets = self.snapshot()
                self.fixture(phase)
                seeded = {name: self.snapshot(name) for name in (OWNER, GUEST)}
                self.start()
                greetings = {name: self.login(name) for name in (OWNER, GUEST)}
                if location == "entry":
                    for name in (OWNER, GUEST):
                        command = "hhome enter" if name == OWNER else "hhome enter Homeowner"
                        self.action(name, command, DENIED_AFFLICTION)
                self.check(phase, assets_preserved(owner_assets, self.snapshot()) and
                           (location == "entry" or all("That home is private or unavailable. Returning to a public room." in
                                                       greetings[name] for name in (OWNER, GUEST))) and
                           all(self.snapshot(name)["room"] == 8500 and self.snapshot(name)[condition] == 1 and
                               assets_preserved(seeded[name], self.snapshot(name), room=8500)
                               for name in (OWNER, GUEST)),
                           "Afflicted owner and guest " + ("entry is denied without movement" if location == "entry" else
                           "login redirects to the Registry before native damage handling"))
                self.drop()
                self.stop()
                self.fixture("clear-affliction")
        before_cap = self.snapshot()
        self.fixture("cap-owner")
        capped = self.snapshot()
        if capped["home"] != before_cap["home"] or object_index(capped) != object_index(before_cap):
            raise RuntimeError("Stopped cap fixture changed property or possessions.")
        self.start()
        self.login(OWNER)
        self.wait_remort()
        self.command(OWNER, "remort cancel", REMORT_RESPONSE)
        before_hash = self.record_hash()
        token = confirmation_token(self.command(OWNER, "remort preview bard", REMORT_TOKEN), REMORT_TOKEN)
        before_remort = self.snapshot()
        self.check("remort-preview-readonly", self.record_hash() == before_hash,
                   "Remort preview leaves populated home and character bytes unchanged")
        self.remort(token)
        self.check("remort-disconnect", OWNER not in self.clients and self.process.poll() is None,
                   "Confirmed remort produces actual client EOF while the exact engine stays alive")
        remorted = self.snapshot()
        self.check("remort-retains-property", assets_preserved(before_remort, remorted, remort=True) and
                   remorted["level"] == 1 and remorted["class"] == seed["bard_class"] and
                   remorted["remorts"] == 1 and remorted["experience"] == 0 and
                   remorted["blocked"] == 0 and remorted["spells"] == "00" * 16 and remorted["room"] == 1,
                   "Remort resets the life while preserving every home byte, guest, stored object and other receipt")
        self.login(OWNER)
        self.route(OWNER)
        entered = self.entered(OWNER)
        self.check("remort-owner-reentry", entered["level"] == 1 and entered["room"] == 8501 and
                   assets_preserved(remorted, entered),
                   "An existing level-one reborn owner retains entry to the same home")
        identity = next(item["id"] for item in entered["vault"] if item["parent"] == 0)
        withdrawn = self.take(identity)
        self.check("remort-owner-storage", withdrawn["level"] == 1 and
                   withdrawn["home_summary"]["revision"] == entered["home_summary"]["revision"] + 1,
                   "A reborn owner can still withdraw an exactly conserved stored subtree")
        self.command(OWNER, "save", "Player saved.")
        self.drop()
        self.stop(abrupt=True)
        self.start()
        self.login(OWNER)
        self.check("remort-restart", assets_preserved(withdrawn, self.snapshot(), room=8501),
                   "The reborn home and last transfer survive ordinary save, SIGKILL and a new login")
        self.drop()
        self.stop()
        self.check("candidate-unchanged", digest(self.rootfs / "bin/hollowdeep") == self.config["candidate_binary_sha256"],
                   "Every phase used the identical staged native executable")
        return {"seed": seed, "initial": initial, "final_owner": self.snapshot(),
                "final_buyer": self.snapshot(BUYER),
                "fixture_setup": ["Ten fixed synthetic identities; no production saves",
                                  "Three synthetic rooms plus 66 exact staged public/property rooms",
                                  "Stopped fixture locations, cap setup and individual affliction flags",
                                  "One bounded synthetic player-directory write-permission failure"]}


def source_inputs():
    return ((SCRIPT, "runner_sha256"), (FIXTURE, "fixture_source_sha256"),
            (ISOLATION, "isolation_helper_sha256"), (CLIENT, "runtime_client_sha256"),
            (ADAPTER, "stage_adapter_sha256"))


def world_digest(files):
    return hashlib.sha256(json.dumps(files, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def validate_world_manifest(files):
    allowed = set(ROOM_PATHS) | {"help/" + name for name in ALLOWED_HELP}
    if (not isinstance(files, dict) or not (set(ROOM_PATHS) | {"help/help.244"}) <= set(files) or
            not set(files) <= allowed or
            any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value) for value in files.values())):
        raise RuntimeError("Invalid exact room/help manifest.")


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
    validate_world_manifest(config["world_files"])
    if world_digest(config["world_files"]) != config["world_manifest_sha256"]:
        raise RuntimeError("The reviewed room/help fingerprint differs.")
    for path, key in ((output / "rootfs/bin/hollowdeep", "candidate_binary_sha256"), *source_inputs()):
        if digest(regular(path)) != config[key]:
            raise RuntimeError("An isolated replay input differs from its prepared provenance.")
    for relative, expected in config["world_files"].items():
        if digest(regular(output / "rootfs" / relative)) != expected:
            raise RuntimeError("A copied room/help file differs from the exact candidate.")
    replay = Replay(config, output)
    receipt = {"format": FORMAT, "status": "failed", **{key: config[key] for key in PROVENANCE},
               "isolation": {"namespaces": namespaces(), "chroot": True, "uid": 65534, "gid": 65534}}
    try:
        receipt.update(replay.run())
        receipt["status"] = "passed"
    finally:
        for client in replay.clients.values():
            client.close()
        isolation.stop(replay.process)
        receipt["checks"] = replay.checks
        receipt["passed"] = sum(item["passed"] for item in replay.checks)
        receipt["failed"] = sum(not item["passed"] for item in replay.checks)
        (output / "replay.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    validate_receipt(receipt, config)
    print(f"HOME OWNERSHIP PRIVATE REPLAY: {receipt['passed']} passed, 0 failed", flush=True)


def validate_receipt(receipt, config):
    checks = receipt.get("checks")
    if (receipt.get("format") != FORMAT or receipt.get("status") != "passed" or
            type(receipt.get("failed")) is not int or receipt["failed"] != 0 or
            not isinstance(checks, list) or not checks or
            type(receipt.get("passed")) is not int or receipt["passed"] != len(checks) or
            any(not isinstance(check, dict) or check.get("passed") is not True or
                not isinstance(check.get("name"), str) for check in checks) or
            len({check["name"] for check in checks}) != len(checks) or
            {check["name"] for check in checks} != REQUIRED_CHECKS or
            any(key not in config or receipt.get(key) != config[key] for key in PROVENANCE)):
        raise RuntimeError("The private ownership replay requires every exact passed phase and source fingerprint.")
    isolated = receipt.get("isolation", {})
    if (isolated.get("chroot") is not True or isolated.get("uid") != 65534 or isolated.get("gid") != 65534 or
            set(isolated.get("namespaces", {})) != {"net", "mnt", "pid"} or
            any(not isinstance(isolated["namespaces"][key], str) or not isolated["namespaces"][key] or
                isolated["namespaces"][key] == config["host_namespaces"][key] for key in ("net", "mnt", "pid"))):
        raise RuntimeError("The ownership receipt requires fresh namespaces and an unprivileged chroot.")


def run(candidate, checksum, output):
    if os.geteuid() != 0:
        raise RuntimeError("Prepare this isolated native replay as root on the reviewed build host.")
    os.umask(0o077)
    candidate = candidate.resolve(strict=True)
    if any(candidate == root or root in candidate.parents for root in isolation.FORBIDDEN_ROOTS):
        raise RuntimeError("Use the private staged candidate, never a production world.")
    stage = stage_adapter()
    manifest = stage.tested_manifest(candidate, checksum)
    paths = world_paths(stage)
    world_files = {relative: manifest["candidate"][relative] for relative in paths}
    validate_world_manifest(world_files)
    output = isolation.safe_output(output, candidate)
    output.mkdir(mode=0o700)
    fixture = build_fixture(candidate, output, stage)
    prepare_rootfs(candidate, fixture, output, stage)
    config = {"host_namespaces": namespaces(), "candidate_manifest_sha256": checksum,
              "candidate_binary_sha256": manifest["candidate"][stage.BINARY],
              "source_commit": manifest["source_commit"], "world_files": world_files,
              "world_manifest_sha256": world_digest(world_files),
              **{key: digest(regular(path)) for path, key in source_inputs()}}
    config_path = output / "replay-config.json"
    config_path.write_text(json.dumps(config, indent=2) + "\n")
    with (output / "replay.log").open("wb") as log:
        process = subprocess.Popen(["unshare", "--mount", "--net", "--pid", "--fork", "--kill-child=KILL",
                                    "--mount-proc", sys.executable, "-B", str(SCRIPT), "--worker", str(config_path)],
                                   stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            result = process.wait(timeout=900)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=5)
            raise RuntimeError("Private ownership replay exceeded its bounded runtime; its namespace was terminated.")
    stage.tested_manifest(candidate, checksum)
    for path, key in source_inputs():
        if digest(regular(path)) != config[key]:
            raise RuntimeError("A replay source changed during the native scenarios.")
    if result:
        raise RuntimeError(f"Private ownership replay failed; inspect {output / 'replay.log'} and fixture-build.log.")
    receipt = json.loads(regular(output / "replay.json").read_text())
    validate_receipt(receipt, config)
    print(f"HOME OWNERSHIP PRIVATE REPLAY PASSED: {receipt['passed']} checks", flush=True)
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
            parser.error("The namespace worker does not take preparation arguments.")
        worker(args.worker)
    elif args.candidate and args.checksum and args.output:
        run(args.candidate, args.checksum, args.output)
    else:
        parser.error("Supply CANDIDATE TESTED_MANIFEST_SHA256 NEW_PRIVATE_OUTPUT.")


if __name__ == "__main__":
    main()
