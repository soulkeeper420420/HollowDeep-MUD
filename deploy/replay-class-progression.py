#!/usr/bin/env python3
"""Replay an unchanged native candidate in a fresh synthetic, isolated world.

Requires root, multilib GCC, binutils and Linux mount/network/PID namespaces.
The candidate is never run outside a verified fresh namespace and an
unprivileged chroot. Dependencies are inspected with readelf, without executing
the candidate or its loader. No existing player, room, staff or world data is copied.
"""
import argparse
import ctypes
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import resource
import secrets
import shlex
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(__file__).resolve()
FIXTURE = SCRIPT.with_name("class-progression-fixture.c")
CHARACTER = "Classreplay"
SIGNATURE = b"HOLLOWDEEP_SYNTHETIC_CLASS_REPLAY\n"
PROMPT = re.compile(
    r"(?:\(\s*-?\d+\s*H\s*-?\d+\s*M\s*\)\s*:?\s*|"
    r"HP -?\d+/\d+ \| MP -?\d+/\d+ \| Breath \d+/\d+: )"
)
FORBIDDEN_ROOTS = (Path("/srv/hollowdeep"), Path("/var/www"), Path("/etc"), Path("/var/lib/hollowdeep"))
LIBRARY_ROOTS = tuple(map(Path, ("/lib", "/lib32", "/lib64", "/usr/lib", "/usr/lib32", "/usr/lib64")))
LIBRARY_DIRS = tuple(map(Path, ("/lib/i386-linux-gnu", "/usr/lib/i386-linux-gnu",
                              "/lib32", "/usr/lib32", "/lib", "/usr/lib")))
ELF32_INTERPRETERS = {directory / "ld-linux.so.2" for directory in LIBRARY_DIRS}
spec = importlib.util.spec_from_file_location("class_replay_stage", SCRIPT.with_name("stage-class-progression.py"))
stage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage)
spec = importlib.util.spec_from_file_location("class_replay_telnet", ROOT / "engine/tests/test_runtime.py")
telnet = importlib.util.module_from_spec(spec)
spec.loader.exec_module(telnet)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def regular(path):
    metadata = path.lstat()
    if not stat.S_ISREG(metadata.st_mode) or path.is_symlink():
        raise RuntimeError(f"Expected a regular replay input: {path.name}")
    return path


def namespaces():
    return {name: os.readlink(f"/proc/self/ns/{name}") for name in ("net", "mnt", "pid")}


def safe_output(path, candidate):
    resolved = path.resolve()
    if path.exists() or path.is_symlink():
        raise RuntimeError("Use a new private replay directory.")
    if any(resolved == root or root in resolved.parents for root in (*FORBIDDEN_ROOTS, candidate)):
        raise RuntimeError("The replay directory must be separate from production and the candidate.")
    return resolved


def build_fixture(candidate, output):
    source = candidate / "src_3.00"
    regular(source / "main.o")
    fixture_object = output / "fixture.o"
    renamed_main = output / "fixture-native-main.o"
    executable = output / "class-progression-fixture"
    q = lambda value: shlex.quote(str(value))
    recipe = output / "fixture.mk"
    recipe.write_text(
        ".PHONY: class-progression-replay-fixture\n"
        "class-progression-replay-fixture:\n"
        f"\t$(CC) $(CFLAGS) -DHD_CLASS_PROGRESSION_FIXTURE -I. -c {q(FIXTURE)} -o {q(fixture_object)}\n"
        f"\tobjcopy --redefine-sym main=hd_class_replay_original_main main.o {q(renamed_main)}\n"
        f"\t$(CC) $(LDFLAGS) $(filter-out main.o,$(OBJECTS)) {q(renamed_main)} {q(fixture_object)} -o {q(executable)} $(LDLIBS)\n"
    )
    with (output / "fixture-build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-C", str(source), "-f", "Makefile", "-f", str(recipe),
                        *(name + "=1" for name in stage.party.FLAGS), "class-progression-replay-fixture"],
                       check=True, stdout=log, stderr=subprocess.STDOUT, timeout=120)
    if regular(executable).read_bytes()[:7] != b"\x7fELF\x01\x01\x01":
        raise RuntimeError("The standalone fixture is not ELF32.")
    return executable


def library_source(path):
    if (not path.is_absolute() or ".." in path.parts or
            not any(root in path.parents for root in LIBRARY_ROOTS)):
        raise RuntimeError("An executable requires a library outside the reviewed system library roots.")
    source = path.resolve(strict=True)
    if not any(root in source.parents for root in LIBRARY_ROOTS):
        raise RuntimeError("A system library resolves outside the reviewed system library roots.")
    regular(source)
    return source


def contained_path(path, rootfs):
    root = rootfs.resolve(strict=True)
    if ".." in path.parts:
        raise RuntimeError("Replay filesystem paths cannot contain parent traversal.")
    resolved = path.resolve()
    if resolved != root and root not in resolved.parents:
        raise RuntimeError("A replay filesystem path escapes the synthetic root.")
    if path.is_symlink():
        raise RuntimeError("Replay filesystem paths cannot be symlinks.")
    return resolved


def copy_runtime_library(path, rootfs):
    source = library_source(path)
    destination = rootfs / path.relative_to("/")
    contained_path(destination, rootfs)
    system_directory(destination.parent, rootfs)
    if destination.exists():
        if digest(destination) != digest(source):
            raise RuntimeError("Runtime libraries disagree on a chroot destination.")
    else:
        shutil.copyfile(source, destination)
        destination.chmod(0o755)


def system_directory(path, rootfs):
    contained_path(path, rootfs)
    if path != rootfs:
        system_directory(path.parent, rootfs)
    path.mkdir(mode=0o755, exist_ok=True)
    path.chmod(0o755)


def elf32_header(path):
    with regular(path).open("rb") as stream:
        header = stream.read(20)
    return (len(header) == 20 and header[:7] == b"\x7fELF\x01\x01\x01" and
            header[18:20] == b"\x03\x00")


def elf_dependencies(path):
    """Read ELF metadata only; never invoke the executable or its loader."""
    if not elf32_header(path):
        raise RuntimeError("A replay executable or library is not ELF32/i386.")
    environment = {"PATH": "/usr/bin:/bin", "LANG": "C"}
    programs = subprocess.check_output(["readelf", "--program-headers", "--wide", str(path)],
                                       text=True, timeout=15, env=environment)
    dynamic = subprocess.check_output(["readelf", "--dynamic", "--wide", str(path)],
                                      text=True, timeout=15, env=environment)
    if re.search(r"\((?:RPATH|RUNPATH|AUDIT|DEPAUDIT|FILTER|AUXILIARY)\)", dynamic):
        raise RuntimeError("Custom ELF library search or audit routes are not supported by this replay.")
    interpreters = re.findall(r"Requesting program interpreter:\s*([^\]]+)\]", programs)
    if len(interpreters) > 1:
        raise RuntimeError("The ELF contains more than one interpreter.")
    interpreter = Path(interpreters[0].strip()) if interpreters else None
    if interpreter is not None and interpreter not in ELF32_INTERPRETERS:
        raise RuntimeError("The ELF does not use an approved stock i386 interpreter path.")
    needed = re.findall(r"\(NEEDED\).*?\[([^\]]+)\]", dynamic)
    if any(name in (".", "..") or not re.fullmatch(r"[A-Za-z0-9_+.\-]+", name) for name in needed):
        raise RuntimeError("An ELF dependency is not a plain system library name.")
    return interpreter, needed


def resolve_system_library(name):
    for directory in LIBRARY_DIRS:
        path = directory / name
        if not path.exists() and not path.is_symlink():
            continue
        source = library_source(path)
        if elf32_header(source):
            return path
    raise RuntimeError(f"Required ELF32 system library is unavailable: {name}")


def runtime_libraries(executable):
    interpreter, needed = elf_dependencies(executable)
    if interpreter is None:
        raise RuntimeError("The replay expects the reviewed dynamically linked ELF32 engine.")
    pending = [interpreter, *(resolve_system_library(name) for name in needed)]
    libraries, inspected = {}, set()
    while pending:
        path = pending.pop()
        source = library_source(path)
        libraries[path] = source
        if source in inspected:
            continue
        inspected.add(source)
        child_interpreter, dependencies = elf_dependencies(source)
        if child_interpreter is not None:
            pending.append(child_interpreter)
        pending.extend(resolve_system_library(name) for name in dependencies)
    return sorted(libraries)


def create_random_device(rootfs):
    """Expose only Linux urandom, read-only, inside the fresh synthetic root."""
    host = Path("/dev/urandom").lstat()
    if (not stat.S_ISCHR(host.st_mode) or host.st_uid != 0 or host.st_gid != 0 or
            (os.major(host.st_rdev), os.minor(host.st_rdev)) != (1, 9)):
        raise RuntimeError("The host urandom device is not the expected root-owned Linux character device.")
    destination = rootfs / "dev/urandom"
    contained_path(destination, rootfs)
    if destination.exists() or destination.is_symlink():
        raise RuntimeError("Refusing an existing synthetic urandom entry.")
    system_directory(destination.parent, rootfs)
    os.mknod(destination, stat.S_IFCHR | 0o444, host.st_rdev)
    os.chown(destination, 0, 0, follow_symlinks=False)
    destination.chmod(0o444)
    installed = destination.lstat()
    if (not stat.S_ISCHR(installed.st_mode) or installed.st_rdev != host.st_rdev or
            installed.st_uid != 0 or installed.st_gid != 0 or stat.S_IMODE(installed.st_mode) != 0o444):
        raise RuntimeError("The synthetic read-only urandom node did not pass verification.")


def prepare_rootfs(candidate, fixture, output):
    rootfs = output / "rootfs"
    rootfs.mkdir(mode=0o755)
    rootfs.chmod(0o755)
    system_directory(rootfs / "bin", rootfs)
    system_directory(rootfs / "etc", rootfs)
    executables = ((candidate / stage.BINARY, rootfs / "bin/hollowdeep"),
                   (fixture, rootfs / "bin/class-fixture"))
    for source, destination in executables:
        shutil.copyfile(regular(source), destination)
        destination.chmod(0o755)
        for library in runtime_libraries(source):
            copy_runtime_library(library, rootfs)
    for name in ("player", "rooms", "objmon", "post", "log", "help", "hollowdeep-data",
                 "tmp", "var/lib/hollowdeep/gm-presence"):
        directory = rootfs / name
        system_directory(directory.parent, rootfs)
        directory.mkdir(mode=0o700, exist_ok=True)
        os.chown(directory, 65534, 65534)
        directory.chmod(0o700)
    for name in stage.HELP_NAMES:
        shutil.copyfile(regular(candidate / "help" / name), rootfs / "help" / name)
        (rootfs / "help" / name).chmod(0o444)
    (rootfs / ".class-progression-replay").write_bytes(SIGNATURE)
    (rootfs / ".class-progression-replay").chmod(0o444)
    (rootfs / "etc/passwd").write_text("nobody:x:65534:65534:Replay:/:/nonexistent\n")
    (rootfs / "etc/group").write_text("nogroup:x:65534:\n")
    (rootfs / "etc/hosts").write_text("127.0.0.1 localhost\n")
    (rootfs / "etc/nsswitch.conf").write_text("hosts: files\npasswd: files\ngroup: files\n")
    for name in ("passwd", "group", "hosts", "nsswitch.conf"):
        (rootfs / "etc" / name).chmod(0o444)
    create_random_device(rootfs)
    if digest(rootfs / "bin/hollowdeep") != digest(candidate / stage.BINARY):
        raise RuntimeError("The isolated engine copy differs from the tested candidate.")
    return rootfs


def loopback():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as control:
        request = struct.pack("16sH14s", b"lo", 0, b"\0" * 14)
        interface, flags, padding = struct.unpack("16sH14s", fcntl.ioctl(control, 0x8913, request))
        fcntl.ioctl(control, 0x8914, struct.pack("16sH14s", interface, flags | 1, padding))


def jail(rootfs):
    def enter():
        os.setsid()
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_CPU, (90, 90))
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
        os.chroot(rootfs)
        os.chdir("/")
        os.setgroups([])
        os.setgid(65534)
        os.setuid(65534)
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.prctl(38, 1, 0, 0, 0):  # PR_SET_NO_NEW_PRIVS
            raise OSError(ctypes.get_errno(), "Could not prohibit privilege gains")
    return enter


def stop(process):
    if process is None or process.poll() is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait(timeout=5)


def add_spell_bit(encoded, spell_id):
    if (not isinstance(encoded, str) or not re.fullmatch(r"[0-9a-f]{32}", encoded) or
            not isinstance(spell_id, int) or isinstance(spell_id, bool) or not 0 <= spell_id < 128):
        raise RuntimeError("Invalid complete native spell-bit snapshot or spell ID.")
    bits = bytearray.fromhex(encoded)
    bits[spell_id // 8] |= 1 << (spell_id % 8)
    return bits.hex()


def child_environment():
    # These paths refer exclusively to copied, checked libraries inside the
    # chroot; no host loader cache or inherited LD_* settings are used.
    return {"PATH": "/bin", "LANG": "C", "HOLLOWDEEP_BIND": "127.0.0.1",
            "LD_LIBRARY_PATH": ":".join(map(str, LIBRARY_DIRS))}


class Replay:
    def __init__(self, config, output):
        self.config = config
        self.output = output
        self.rootfs = output / "rootfs"
        self.password = secrets.token_hex(6)
        self.process = None
        self.client = None
        self.port = None
        self.checks = []

    def check(self, label, condition):
        self.checks.append({"label": label, "passed": bool(condition)})
        print(("PASS: " if condition else "FAIL: ") + label, flush=True)
        if not condition:
            raise RuntimeError(label)

    def fixture(self, command):
        result = subprocess.run(["/bin/class-fixture", command], cwd=self.rootfs,
                                input=self.password + "\n" if command == "seed" else "",
                                text=True, capture_output=True, timeout=15,
                                env=child_environment(), preexec_fn=jail(self.rootfs))
        if result.returncode:
            detail = result.stderr[-1200:].replace(self.password, "[redacted]")
            raise RuntimeError(f"Synthetic fixture {command} failed ({result.returncode}): {detail}")
        return json.loads(result.stdout)

    def start(self):
        self.port = telnet.available_port(None)
        with (self.output / "server.log").open("ab") as log:
            self.process = subprocess.Popen(["/bin/hollowdeep", str(self.port)], cwd=self.rootfs,
                                            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                            env=child_environment(),
                                            preexec_fn=jail(self.rootfs))
        probe = telnet.connect(self.port, self.process, [self.password], prompt_pattern=PROMPT)
        try:
            probe.read_until("Please enter name: ", label="isolated native startup")
        finally:
            probe.close()

    def login(self):
        self.client = telnet.connect(self.port, self.process, [self.password], prompt_pattern=PROMPT)
        self.client.read_until("Please enter name: ", label="synthetic login")
        self.client.send(CHARACTER)
        self.client.read_until("Please enter password: ", label="synthetic password prompt")
        self.client.send(self.password)
        self.client.read_until(PROMPT, label="synthetic character entry")

    def command(self, command, expected):
        return self.client.command(command, expected)

    def quit(self):
        self.client.quit()
        self.client = None
        telnet.wait_for_completed_quit(self.port, self.process, [self.password])

    def reconnect(self):
        self.quit()
        self.login()

    def snapshot(self):
        return self.fixture("inspect")

    def verify_retained(self, before, after, label):
        fields = ("level", "gold", "experience", "light", "vigor", "fortune", "spells_hex", "total",
                  "first", "second", "known", "restricted", "aligned", "invalid")
        self.check(label, all(before[key] == after[key] for key in fields))

    def run(self):
        seed = self.fixture("seed")
        initial = self.snapshot()
        self.check("Fresh synthetic character and seven scrolls serialized", initial["level"] == 1 and initial["total"] == 7
                   and initial["first"] == 2 and not initial["light"] and not initial["vigor"] and initial["fortune"] == 1
                   and initial["spells_hex"] == add_spell_bit("00" * 16, seed["fortune_spell_id"]))
        self.start()
        self.login()
        directory = self.command("hclass trainer", "LISTED CLASS TRAINING HALLS")
        self.check("Trainer directory reads the synthetic public hall header", "Replay Mage Training Hall" in directory)
        deadline = time.monotonic() + 35
        progress = self.command("hclass progress", "TRAINING PROGRESS")
        while "Ready: use train here" not in progress and time.monotonic() < deadline:
            time.sleep(1)
            progress = self.command("hclass progress", "TRAINING PROGRESS")
        self.check("Actual native training approval reaches readiness", "Ready: use train here" in progress)
        gold = re.search(r"Gold: (\d+) / (\d+) cost; (\d+) more needed", progress)
        experience = re.search(r"XP: (\d+) / (\d+) required; (\d+) more needed", progress)
        self.check("Guidance gold fee matches native progression", bool(gold) and tuple(map(int, gold.groups())) ==
                   (seed["initial_gold"], seed["training_fee"], 0))
        self.check("Guidance XP threshold matches native progression", bool(experience) and tuple(map(int, experience.groups())) ==
                   (seed["initial_xp"], seed["required_xp"], 0))
        self.verify_retained(initial, self.snapshot(), "Trainer and progress views do not mutate saved advancement or inventory")
        self.check("Can enter synthetic room without class training flags", "Replay Antechamber" in self.command("south", "Replay Antechamber"))
        wrong = self.command("hclass progress", "TRAINING PROGRESS")
        self.check("Wrong trainer is not advertised as ready", "find your class's training room" in wrong and "Ready:" not in wrong)
        self.check("Actual train rejects the wrong trainer", "not your training location" in self.command("train", "not your training location"))
        self.verify_retained(initial, self.snapshot(), "Wrong-trainer denial preserves gold, XP, level and scrolls")
        self.check("Can return to the synthetic class trainer", "Replay Mage Training Hall" in self.command("north", "Replay Mage Training Hall"))
        trained = self.command("train", "Congratulations, you made a level!")
        self.check("Native train advances one level", "Congratulations, you made a level!" in trained)
        after_training = self.snapshot()
        self.check("Training immediately saves exact fee and retains cumulative XP", after_training["level"] == 2
                   and after_training["gold"] == seed["initial_gold"] - seed["training_fee"]
                   and after_training["experience"] == seed["initial_xp"] and after_training["total"] == 7
                   and after_training["spells_hex"] == initial["spells_hex"])
        self.reconnect()
        self.check("Level advancement survives native reconnect", "Mage level 2" in self.command("hclass progress", "TRAINING PROGRESS"))
        self.verify_retained(after_training, self.snapshot(), "Reconnected training state matches its committed save")
        preview = self.command("spells scrolls", "YOUR CARRIED SCROLLS")
        self.check("Carried scroll preview distinguishes available, known, restricted and invalid scrolls",
                   "YOUR CARRIED SCROLLS" in preview and preview.count("first scroll -> light [available to learn]") == 2
                   and "known scroll -> fortune [already learned; scroll preserved]" in preview
                   and "restricted scroll -> fireball [restricted:" in preview
                   and "aligned scroll -> fireball [restricted:" in preview
                   and "invalid scroll -> [invalid spell; keep for staff inspection]" in preview)
        self.verify_retained(after_training, self.snapshot(), "Scroll preview leaves saved spell bits and inventory untouched")
        for keyword, expected in (("known", "already know fortune"), ("restricted", "class prevents"),
                                  ("aligned", "alignment prevents"), ("invalid", "valid learnable spell")):
            response = self.command("study " + keyword, expected)
            self.check(keyword.capitalize() + " scroll is rejected with its reason", expected in response)
            self.verify_retained(after_training, self.snapshot(), keyword.capitalize() + " denial preserves the saved scroll and character")
            self.check(keyword.capitalize() + " denied scroll remains in the live inventory", keyword + " scroll ->" in self.command("spells scrolls", "YOUR CARRIED SCROLLS"))
        self.check("Study learns light through the actual command handler", "You learn the light spell." in self.command("study first", "You learn the light spell."))
        first = self.snapshot()
        self.check("Study atomically saves one learned spell and consumes exactly one matching scroll", first["light"] == 1
                   and first["vigor"] == 0 and first["fortune"] == 1 and first["first"] == 1 and first["total"] == 6
                   and first["gold"] == after_training["gold"] and first["experience"] == after_training["experience"]
                   and first["spells_hex"] == add_spell_bit(after_training["spells_hex"], seed["light_spell_id"]))
        self.check("A second copy of the newly learned scroll is preserved", "already know light" in self.command("study first", "already know light"))
        self.verify_retained(first, self.snapshot(), "Duplicate learning does not consume the remaining scroll")
        self.reconnect()
        self.check("Learned light appears after reconnect", "light" in self.command("spells", "YOUR KNOWN SPELLS"))
        self.verify_retained(first, self.snapshot(), "Study spell and exactly one consumption survive reconnect")
        self.check("Existing learn alias reaches transactional learning", "You learn the vigor spell." in self.command("learn second", "You learn the vigor spell."))
        final = self.snapshot()
        self.check("Learn alias saves the second spell and one consumption", final["light"] == 1 and final["vigor"] == 1
                   and final["second"] == 0 and final["total"] == 5 and final["first"] == 1
                   and all(final[key] == 1 for key in ("known", "restricted", "aligned", "invalid"))
                   and final["spells_hex"] == add_spell_bit(first["spells_hex"], seed["vigor_spell_id"]))
        self.reconnect()
        self.verify_retained(final, self.snapshot(), "Learn alias result survives reconnect")
        self.quit()
        stop(self.process)
        self.process = None
        self.start()
        self.login()
        spellbook = self.command("spells", "YOUR KNOWN SPELLS")
        self.check("Both learned spells are available after a full native restart", "light" in spellbook and "vigor" in spellbook)
        self.verify_retained(final, self.snapshot(), "Full restart preserves level, gold, XP, spell bits and retained scrolls")
        self.quit()
        stop(self.process)
        self.process = None
        return {"seed": seed, "final": final}


def worker(config_path):
    config = json.loads(regular(config_path).read_text())
    if os.geteuid() != 0 or os.getpid() != 1 or any(namespaces()[name] == config["host_namespaces"][name]
                                                   for name in ("net", "mnt", "pid")):
        raise RuntimeError("Replay execution requires fresh mount, network and PID namespaces.")
    subprocess.run(["mount", "--make-rprivate", "/"], check=True, timeout=5)
    loopback()
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise RuntimeError("The replay network namespace contains an unexpected interface.")
    output = config_path.parent
    replay = Replay(config, output)
    receipt = {"format": "hollowdeep-class-progression-replay-v1", "status": "failed",
               "candidate_manifest_sha256": config["candidate_manifest_sha256"],
               "candidate_binary_sha256": config["candidate_binary_sha256"],
               "source_commit": config["source_commit"], "runner_sha256": config["runner_sha256"],
               "fixture_source_sha256": config["fixture_source_sha256"],
               "isolation": {"namespaces": namespaces(), "chroot": True, "uid": 65534}}
    try:
        receipt.update(replay.run())
        receipt["status"] = "passed"
    finally:
        if replay.client:
            replay.client.close()
        stop(replay.process)
        receipt["checks"] = replay.checks
        receipt["passed"] = sum(item["passed"] for item in replay.checks)
        receipt["failed"] = sum(not item["passed"] for item in replay.checks)
        (output / "replay.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(f"CLASS PROGRESSION PRIVATE REPLAY: {receipt['passed']} passed, 0 failed", flush=True)


def validate_receipt(receipt, config):
    fields = ("candidate_manifest_sha256", "candidate_binary_sha256", "source_commit", "runner_sha256", "fixture_source_sha256")
    checks = receipt.get("checks")
    if (receipt.get("format") != "hollowdeep-class-progression-replay-v1" or receipt.get("status") != "passed"
            or receipt.get("failed") != 0 or not isinstance(checks, list) or not checks
            or receipt.get("passed") != len(checks)
            or any(not isinstance(check, dict) or check.get("passed") is not True for check in checks)
            or any(receipt.get(field) != config[field] for field in fields)):
        raise RuntimeError("The private replay did not produce a complete matching passed receipt.")


def run(candidate, checksum, output):
    if os.geteuid() != 0:
        raise RuntimeError("Prepare this isolated native replay as root on the reviewed build host.")
    os.umask(0o077)
    candidate = candidate.resolve(strict=True)
    if any(candidate == root or root in candidate.parents for root in FORBIDDEN_ROOTS):
        raise RuntimeError("Use the private staged candidate, never a production world.")
    manifest = stage.tested_manifest(candidate, checksum)
    output = safe_output(output, candidate)
    output.mkdir(mode=0o700)
    fixture = build_fixture(candidate, output)
    prepare_rootfs(candidate, fixture, output)
    config = {"host_namespaces": namespaces(), "candidate_manifest_sha256": checksum,
              "candidate_binary_sha256": manifest["candidate"][stage.BINARY],
              "source_commit": manifest["source_commit"], "runner_sha256": digest(SCRIPT),
              "fixture_source_sha256": digest(FIXTURE)}
    config_path = output / "replay-config.json"
    config_path.write_text(json.dumps(config, indent=2) + "\n")
    with (output / "replay.log").open("wb") as log:
        process = subprocess.Popen(["unshare", "--mount", "--net", "--pid", "--fork", "--kill-child=KILL",
                                    "--mount-proc", sys.executable, "-B", str(SCRIPT), "--worker", str(config_path)],
                                   stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            result = process.wait(timeout=240)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=5)
            raise RuntimeError("Private replay exceeded its bounded runtime; the namespace was terminated.")
    # The receipt applies only to the unchanged stage and unchanged executable.
    stage.tested_manifest(candidate, checksum)
    if result:
        raise RuntimeError(f"Private replay failed; inspect {output / 'replay.log'} and fixture-build.log.")
    receipt = json.loads(regular(output / "replay.json").read_text())
    validate_receipt(receipt, config)
    print(f"CLASS PROGRESSION PRIVATE REPLAY PASSED: {receipt['passed']} checks", flush=True)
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
