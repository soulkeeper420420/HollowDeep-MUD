#!/usr/bin/env python3
"""Exercise the exact HDTR3 reader candidate in an isolated synthetic world.

No production character, object, room, help file, or account is copied. A
separate native fixture creates four fixed identities in an unprivileged
chroot. The candidate itself receives only ordinary login, save and remort
commands. Namespace and ELF-library helpers are reused from the reviewed class
replay. Deploying a reader which passes this gate is a prerequisite to enabling
any home writer, so a subsequent rollback can still read HDTR3 records.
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
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(__file__).resolve()
FIXTURE = SCRIPT.with_name("home-compatibility-fixture.c")
ISOLATION = SCRIPT.with_name("replay-class-progression.py")
ADAPTER = SCRIPT.with_name("stage-home-compatibility.py")
CLIENT = ROOT / "engine/tests/test_runtime.py"
CHARACTER = "Homecompat"
CHARACTERS = (CHARACTER, "Homeone", "Hometwo", "Homeraw")
INITIAL_VERSIONS = dict(zip(CHARACTERS, (3, 1, 2, 0)))
# The existing native HUD initializes a Breath receipt on an old raw record's
# first login. That expected legacy migration must not create a verified life.
LOGIN_VERSIONS = dict(zip(CHARACTERS, (3, 1, 2, 1)))
BREATH_ID = "ffffffffffffffffffffffffffffff79"
LIFE_ID = "ffffffffffffffffffffffffffffff74"
SECOND_ID = "11111111111111111111111111111117"
SIGNATURE = b"HOLLOWDEEP_SYNTHETIC_HOME_COMPATIBILITY\n"
MUTATION_SIGNATURE = b"HOLLOWDEEP_STOPPED_SYNTHETIC_HOME_COMPATIBILITY\n"
MUTATION_MARKER = ".home-compatibility-mutation-window"
TOKEN_LINE = re.compile(r"(?m)^To confirm: remort confirm ([0-9a-f]{32})[ \t]*$")
REMORT_RESPONSE = re.compile(r"(?i)(?:remort|rebirth|class|level|preview|cancel|confirm|new life)")
SUCCESS = "Remort saved. Reconnect to begin your new life."
FORMAT = "hollowdeep-home-compatibility-replay-v1"
PROVENANCE = ("candidate_manifest_sha256", "candidate_binary_sha256", "source_commit",
              "runner_sha256", "fixture_source_sha256", "isolation_helper_sha256",
              "runtime_client_sha256", "stage_adapter_sha256")
REQUIRED_CHECKS = frozenset({
    "synthetic-formats", "synthetic-home", "native-receipt-writes",
    "remort-preview-readonly", "remort-forced-disconnect", "remort-reset",
    "remort-home-preserved", "remort-cleanup-preserved", "remort-restart",
    "remort-ordinary-save", "candidate-unchanged",
} | {phase + "-" + name.lower() for phase in
     ("login", "save", "disconnect", "restart", "receipt", "receipt-login") for name in CHARACTERS})


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


isolation = module("home_compatibility_isolation", ISOLATION)
telnet = isolation.telnet
digest, regular, namespaces = isolation.digest, isolation.regular, isolation.namespaces
PROMPT = isolation.PROMPT


def stage_adapter():
    # Boundary tests can import the replay before the separately owned staging
    # adapter exists. A real run still requires its exact regular file.
    return module("home_compatibility_stage", regular(ADAPTER))


def build_fixture(candidate, output, stage):
    source = candidate / "src_3.00"
    original = regular(source / "main.o")
    original_hash = digest(original)
    fixture_object = output / "fixture.o"
    renamed_main = output / "fixture-native-main.o"
    executable = output / "home-compatibility-fixture"
    quote = lambda value: shlex.quote(str(value))
    recipe = output / "fixture.mk"
    recipe.write_text(
        ".PHONY: home-compatibility-replay-fixture\n"
        "home-compatibility-replay-fixture:\n"
        f"\t$(CC) $(CFLAGS) -DHD_HOME_COMPATIBILITY_FIXTURE -I. -c {quote(FIXTURE)} -o {quote(fixture_object)}\n"
        f"\tobjcopy --redefine-sym main=hd_home_compat_original_main main.o {quote(renamed_main)}\n"
        f"\t$(CC) $(LDFLAGS) $(filter-out main.o,$(OBJECTS)) {quote(renamed_main)} {quote(fixture_object)} -o {quote(executable)} $(LDLIBS)\n"
    )
    with (output / "fixture-build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-C", str(source), "-f", "Makefile", "-f", str(recipe),
                        *(flag + "=1" for flag in stage.party.FLAGS), "home-compatibility-replay-fixture"],
                       check=True, stdout=log, stderr=subprocess.STDOUT, timeout=120)
    if digest(original) != original_hash or not isolation.elf32_header(executable):
        raise RuntimeError("The separate compatibility fixture changed native main or is not ELF32/i386.")
    return executable


def prepare_rootfs(candidate, fixture, output, stage):
    rootfs = output / "rootfs"
    rootfs.mkdir(mode=0o755)
    rootfs.chmod(0o755)
    isolation.system_directory(rootfs / "bin", rootfs)
    isolation.system_directory(rootfs / "etc", rootfs)
    for source, name in ((candidate / stage.BINARY, "hollowdeep"), (fixture, "compatibility-fixture")):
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
    # Intentionally copy no world or account data. The native fixture builds
    # three synthetic rooms and four fixed synthetic character records.
    marker = rootfs / ".home-compatibility-replay"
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


def confirmation_token(response):
    matches = TOKEN_LINE.findall(response)
    if len(matches) != 1 or response.count("To confirm:") != 1:
        raise RuntimeError("A preview must provide exactly one complete 32-hex confirmation token.")
    return matches[0]


def same_character(before, after, *, version=None, receipt_added=None):
    """Compare durable assets, format and every pre-existing receipt.

    First login may add only the already released Breath receipt. An explicit
    fixture receipt write may add its one named claim. No prior digest may
    change, and missing keys fail closed rather than being treated as empty.
    """
    fields = ("name", "level", "class", "race", "remorts", "blocked", "gold", "experience",
              "room", "quests", "spells", "inventory", "inventory_nodes", "roster", "home",
              "quest_receipt", "home_summary")
    try:
        if any(before[key] != after[key] for key in fields):
            return False
        if after["version"] != (before["version"] if version is None else version):
            return False
        old, new = before["receipts"], after["receipts"]
        allowed = {BREATH_ID} if receipt_added is None else {receipt_added}
        return (before["claims"] == len(old) and after["claims"] == len(new) and
                all(new.get(key) == value for key, value in old.items()) and
                set(new) - set(old) <= allowed and
                (after["second_receipt"] == 1 if receipt_added == SECOND_ID else
                 before["second_receipt"] == after["second_receipt"]))
    except (KeyError, TypeError, AttributeError):
        return False


def remort_retained(before, after):
    try:
        fields = ("name", "race", "gold", "quests", "inventory", "inventory_nodes", "roster",
                  "home", "home_summary", "claims", "quest_receipt", "second_receipt", "version")
        old, new = before["receipts"], after["receipts"]
        return (all(before[key] == after[key] for key in fields) and set(old) == set(new) and
                all(value == new[key] for key, value in old.items() if key != LIFE_ID) and
                old[LIFE_ID][:56] == new[LIFE_ID][:56] and
                int(new[LIFE_ID][56:], 16) == int(old[LIFE_ID][56:], 16) + 1)
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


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
                raise RuntimeError("Only the four fixed synthetic compatibility characters may be inspected.")
            arguments, window = [operation, name], contextlib.nullcontext()
        elif operation in {"seed", "receipt"} and name is None:
            arguments, window = [operation], self.mutation_window()
        else:
            raise RuntimeError("Unknown synthetic compatibility fixture operation.")
        with window:
            result = subprocess.run(["/bin/compatibility-fixture", *arguments], cwd=self.rootfs,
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
        marker = self.rootfs / MUTATION_MARKER
        if marker.exists() or marker.is_symlink():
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
        self.client.read_until("Please enter name: ", label="synthetic compatibility login")
        self.client.send(name)
        self.client.read_until("Please enter password: ", label="synthetic password prompt")
        self.client.send(self.password)
        self.client.read_until(PROMPT, label="synthetic character entry")

    def command(self, line, expected):
        return self.client.command(line, expected)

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

    def wait_preview(self):
        deadline = time.monotonic() + 35
        while True:
            response = self.command("remort preview bard", REMORT_RESPONSE)
            if "To confirm:" in response:
                return confirmation_token(response)
            if time.monotonic() >= deadline:
                raise RuntimeError("The native remort eligibility gate did not become ready within 35 seconds.")
            time.sleep(1)

    def confirm(self, token):
        if not re.fullmatch(r"[0-9a-f]{32}", token):
            raise RuntimeError("Unexpected remort token supplied to replay.")
        self.client.send("remort confirm " + token)
        self.client.read_until(SUCCESS, label="confirmed remort and reconnect notice")
        deadline, received = time.monotonic() + 12, 0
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

    def run(self):
        seed = self.fixture("seed")
        initial = {name: self.snapshot(name) for name in CHARACTERS}
        self.check("synthetic-formats", all(initial[name]["version"] == version
                   for name, version in INITIAL_VERSIONS.items()) and
                   initial[CHARACTER]["level"] == seed["level_cap"] == 60 and
                   all(initial[name]["class"] == seed["mage_class"] and
                       initial[name]["gold"] == 345678 and initial[name]["inventory_nodes"] == 1 and
                       initial[name]["second_receipt"] == 0 for name in CHARACTERS) and
                   all(initial[name]["remorts"] == 0 and initial[name]["quest_receipt"] == 1
                       for name in CHARACTERS[:-1]) and initial["Homeraw"]["remorts"] == -1 and
                   initial["Homeraw"]["quest_receipt"] == 0,
                   "Four fresh synthetic saves cover HDTR3, HDTR1, HDTR2 and native-only legacy formats")
        self.check("synthetic-home", initial[CHARACTER]["home_summary"] ==
                   {"plot": 1, "revision": 7, "guests": 2, "slots": 2, "nodes": 3} and
                   initial[CHARACTER]["home"] and initial[CHARACTER]["roster"] and
                   initial[CHARACTER]["roster"] == initial["Hometwo"]["roster"] and
                   all(initial[name]["home"] == "" and initial[name]["home_summary"] is None
                       for name in CHARACTERS[1:]),
                   "HDTR3 carries two guests, a three-object nested vault and a valid existing roster")
        self.start()
        saved = {}
        for name in CHARACTERS:
            suffix = "-" + name.lower()
            self.login(name)
            self.check("login" + suffix, same_character(initial[name], self.snapshot(name),
                       version=LOGIN_VERSIONS[name]),
                       name + " loads through native password login with its complete prior payload")
            self.command("save", "Player saved.")
            saved[name] = self.snapshot(name)
            self.check("save" + suffix, same_character(initial[name], saved[name],
                       version=LOGIN_VERSIONS[name]),
                       name + " ordinary native save retains home, roster, assets and existing receipts")
            self.drop()
            self.check("disconnect" + suffix, same_character(saved[name], self.snapshot(name)),
                       name + " retains the same payload after actual socket loss and completed cleanup")
        self.stop(abrupt=True)
        self.start()
        for name in CHARACTERS:
            self.login(name)
            self.check("restart-" + name.lower(), same_character(saved[name], self.snapshot(name)),
                       name + " reloads after SIGKILL and a fresh native server")
            self.drop()
        self.stop()
        before_receipt = {name: self.snapshot(name) for name in CHARACTERS}
        mutation = self.fixture("receipt")
        self.check("native-receipt-writes", mutation == {"native_receipt_writes": 4},
                   "The stopped synthetic world accepts four exact native atomic receipt writes")
        receipts = {}
        for name in CHARACTERS:
            receipts[name] = self.snapshot(name)
            self.check("receipt-" + name.lower(),
                       same_character(before_receipt[name], receipts[name], receipt_added=SECOND_ID) and
                       receipts[name]["claims"] == before_receipt[name]["claims"] + 1 and
                       set(receipts[name]["receipts"]) - set(before_receipt[name]["receipts"]) == {SECOND_ID},
                       name + " adds one native claim while preserving every pre-existing section")
        self.start()
        for name in CHARACTERS:
            self.login(name)
            self.check("receipt-login-" + name.lower(), same_character(receipts[name], self.snapshot(name)),
                       name + " reloads its new claim together with unchanged home and roster bytes")
            self.drop()
        self.login()
        self.wait_preview()
        self.command("remort cancel", REMORT_RESPONSE)
        before_hash = self.record_hash()
        response = self.command("remort preview bard", TOKEN_LINE)
        token = confirmation_token(response)
        self.check("remort-preview-readonly", self.record_hash() == before_hash,
                   "A valid native remort preview does not change the HDTR3 record")
        before = self.snapshot()
        self.confirm(token)
        self.check("remort-forced-disconnect", self.client is None and self.process.poll() is None,
                   "Confirmed remort flushes the real success notice and closes the socket while the server remains alive")
        remorted = self.snapshot()
        self.check("remort-reset", remorted["level"] == 1 and remorted["class"] == seed["bard_class"] and
                   remorted["experience"] == 0 and remorted["remorts"] == 1 and remorted["blocked"] == 0 and
                   remorted["room"] == 1 and remorted["spells"] == "00" * 16,
                   "The HDTR3 character becomes a verified level-one Bard with XP and spells reset")
        self.check("remort-home-preserved", remort_retained(before, remorted),
                   "Remort preserves every home and roster byte, nested vault, guest list, possession and other receipt")
        self.barrier()
        self.check("remort-cleanup-preserved", self.snapshot() == remorted,
                   "Completed native disconnect cleanup cannot overwrite the remorted HDTR3 record")
        self.stop(abrupt=True)
        self.start()
        self.login()
        self.check("remort-restart", same_character(remorted, self.snapshot()),
                   "The populated home and verified new life survive SIGKILL, restart and ordinary login")
        self.command("save", "Player saved.")
        self.drop()
        final = self.snapshot()
        self.check("remort-ordinary-save", same_character(remorted, final),
                   "An ordinary save and socket cleanup also retain the remorted character's complete HDTR3 payload")
        self.stop()
        self.check("candidate-unchanged", digest(self.rootfs / "bin/hollowdeep") ==
                   self.config["candidate_binary_sha256"],
                   "Every compatibility scenario used the unchanged candidate executable")
        return {"seed": seed, "initial": initial, "after_native_claims": receipts, "final": final,
                "fixture_setup": ["Four fixed synthetic characters and three synthetic rooms",
                                  "Seed native-only, HDTR1, HDTR2 and HDTR3 payloads while stopped",
                                  "Append one ordinary quest-style receipt to each character while stopped"]}


def source_inputs():
    return ((SCRIPT, "runner_sha256"), (FIXTURE, "fixture_source_sha256"),
            (ISOLATION, "isolation_helper_sha256"), (CLIENT, "runtime_client_sha256"),
            (ADAPTER, "stage_adapter_sha256"))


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
    for path, key in ((output / "rootfs/bin/hollowdeep", "candidate_binary_sha256"), *source_inputs()):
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
    print(f"HOME COMPATIBILITY PRIVATE REPLAY: {receipt['passed']} passed, 0 failed", flush=True)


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
        raise RuntimeError("The private compatibility replay requires every passed phase and exact provenance.")
    isolated = receipt.get("isolation", {})
    if (isolated.get("chroot") is not True or isolated.get("uid") != 65534 or isolated.get("gid") != 65534 or
            set(isolated.get("namespaces", {})) != {"net", "mnt", "pid"} or
            any(not isinstance(isolated["namespaces"][key], str) or not isolated["namespaces"][key] or
                isolated["namespaces"][key] == config["host_namespaces"][key] for key in ("net", "mnt", "pid"))):
        raise RuntimeError("The compatibility receipt requires fresh namespaces and an unprivileged chroot.")


def run(candidate, checksum, output):
    if os.geteuid() != 0:
        raise RuntimeError("Prepare this isolated native replay as root on the reviewed build host.")
    os.umask(0o077)
    candidate = candidate.resolve(strict=True)
    if any(candidate == root or root in candidate.parents for root in isolation.FORBIDDEN_ROOTS):
        raise RuntimeError("Use the private staged candidate, never a production world.")
    stage = stage_adapter()
    manifest = stage.tested_manifest(candidate, checksum)
    output = isolation.safe_output(output, candidate)
    output.mkdir(mode=0o700)
    fixture = build_fixture(candidate, output, stage)
    prepare_rootfs(candidate, fixture, output, stage)
    config = {"host_namespaces": namespaces(), "candidate_manifest_sha256": checksum,
              "candidate_binary_sha256": manifest["candidate"][stage.BINARY],
              "source_commit": manifest["source_commit"],
              **{key: digest(regular(path)) for path, key in source_inputs()}}
    config_path = output / "replay-config.json"
    config_path.write_text(json.dumps(config, indent=2) + "\n")
    with (output / "replay.log").open("wb") as log:
        process = subprocess.Popen(["unshare", "--mount", "--net", "--pid", "--fork", "--kill-child=KILL",
                                    "--mount-proc", sys.executable, "-B", str(SCRIPT), "--worker", str(config_path)],
                                   stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            result = process.wait(timeout=300)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=5)
            raise RuntimeError("Private compatibility replay exceeded its bounded runtime; its namespace was terminated.")
    stage.tested_manifest(candidate, checksum)
    for path, key in source_inputs():
        if digest(regular(path)) != config[key]:
            raise RuntimeError("A replay source changed while the native scenarios were running.")
    if result:
        raise RuntimeError(f"Private compatibility replay failed; inspect {output / 'replay.log'} and fixture-build.log.")
    receipt = json.loads(regular(output / "replay.json").read_text())
    validate_receipt(receipt, config)
    print(f"HOME COMPATIBILITY PRIVATE REPLAY PASSED: {receipt['passed']} checks", flush=True)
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
