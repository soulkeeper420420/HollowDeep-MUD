#!/usr/bin/env python3
"""Replay new world and player policies on the exact private flag-suite executable.

This is a supplementary native replay, not the full activation receipt.
It does not certify the inherited 27 Hunter/Item checks or DM-only monster
configuration, which require their own scenarios. All records are synthetic.
"""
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
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
CHECKS = {
    "personal bounty preferences and unauthorized monster editing",
    "directional exit closure survives restart",
    "destination room closure denies both ordinary movement commands",
    "sanctuary denies hostile melee but permits ordinary exit",
    "walking through mount-restricted room and exit",
}
MOUNT_CHECKS = {
    "real Horse purchase and mounted directional denial preserves Endurance",
    "mounted room closure and riding state survive reconnect and restart",
    "unrestricted mounted movement saves room and Endurance together",
    "dismounted owner can walk through mount restrictions",
}
MOUNT_RECEIPTS = {f"ffffffffffffffffffffffffffffff{n:02x}" for n in range(0x80, 0x84)}


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def seed_policy(replay, category, key, bits):
    """Set only a known synthetic world bank while the disposable server is stopped."""
    if replay.clients or (replay.process is not None and replay.process.poll() is None):
        raise RuntimeError("Stop the isolated realm before seeding a policy")
    allowed = {("R", "1"), ("R", "128"), ("X", "1-east"),
               ("X", "2002-north"), ("X", "8910-south"), ("R", "8910")}
    if (category, key) not in allowed or not 0 <= bits < 8:
        raise RuntimeError("Unexpected synthetic route policy")
    directory = replay.rootfs / "hollowdeep-data/flags-v1"
    if directory.is_symlink():
        raise RuntimeError("Refusing linked synthetic policy directory")
    directory.mkdir(mode=0o700, exist_ok=True)
    os.chown(directory, 65534, 65534)
    path = directory / (category + "-" + key)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(b"HDF1" + category.encode("ascii") + bytes([bits]) + bytes(31))
        os.fchown(handle.fileno(), 65534, 65534)


def play(replay, home):
    hero, companion = home.GUEST, home.STRANGER
    replay.fixture("seed")
    seed_policy(replay, "X", "1-east", 1)  # NO_PASSAGE
    replay.start()
    replay.login(hero)
    replay.login(companion)
    replay.command(hero, "bounty alerts", "Bounty progress alerts on.")
    replay.command(hero, "bounty alerts off", "Bounty progress alerts off.")
    replay.command(companion, "bounty alerts", "Bounty progress alerts on.")
    replay.command(companion, "bounty monsterflags mansion-rats NO_ELITE on", "Native DM required")
    replay.drop(hero)
    replay.login(hero)
    replay.command(hero, "bounties alerts", "Bounty progress alerts off.")
    replay.check("personal bounty preferences and unauthorized monster editing", True)

    def denied(message):
        replay.command(hero, "east", message)
        replay.command(hero, "go east", message)
        replay.command(hero, "look", "Housing Replay Arrival")
        replay.command(hero, "save", "Player saved.")
        if replay.snapshot(hero)["room"] != 1:
            raise RuntimeError("A denied movement changed the saved room")

    denied("That exit is closed to ordinary travel.")
    replay.drop()
    replay.stop()
    replay.start()
    replay.login(hero)
    denied("That exit is closed to ordinary travel.")
    replay.command(hero, "bounty alerts", "Bounty progress alerts off.")
    replay.check("directional exit closure survives restart", True)
    replay.drop()
    replay.stop()

    seed_policy(replay, "X", "1-east", 0)
    seed_policy(replay, "R", "128", 1)  # NO_ENTRY
    replay.start()
    replay.login(hero)
    denied("That room is closed to ordinary entry.")
    replay.check("destination room closure denies both ordinary movement commands", True)
    replay.drop()
    replay.stop()

    seed_policy(replay, "R", "128", 4)  # NO_MOUNTS only
    seed_policy(replay, "X", "1-east", 2)  # NO_MOUNTS only
    seed_policy(replay, "R", "1", 2)  # SANCTUARY only
    replay.start()
    replay.login(hero)
    replay.login(companion)
    replay.command(hero, "attack " + companion, "Sanctuary prevents hostile combat here.")
    replay.command(hero, "kill " + companion, "Sanctuary prevents hostile combat here.")
    replay.command(hero, "east", "Housing Mage Trainer")
    replay.command(hero, "save", "Player saved.")
    if replay.snapshot(hero)["room"] != 128:
        raise RuntimeError("A walking character could not enter the mount-restricted room")
    replay.check("sanctuary denies hostile melee but permits ordinary exit", True)
    replay.command(hero, "west", "Housing Replay Arrival")
    replay.command(hero, "go east", "Housing Mage Trainer")
    replay.command(hero, "save", "Player saved.")
    if replay.snapshot(hero)["room"] != 128:
        raise RuntimeError("Named ordinary movement failed for a walking character")
    replay.check("walking through mount-restricted room and exit", True)
    replay.drop()
    replay.stop()


def endurance(text):
    """Accept ANSI-coloured status text, but never an unrelated HP/MP prompt."""
    clean = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", text)
    values = re.findall(r"\bEndurance\s*:?\s*(\d+)\s*/\s*(\d+)\b", clean, re.I)
    if len(values) != 1:
        raise RuntimeError("Expected one authoritative mounted Endurance value")
    current, maximum = map(int, values[0])
    if not 0 <= current <= maximum or maximum <= 0:
        raise RuntimeError("Invalid mounted Endurance value")
    return current, maximum


def mount_state(replay, name):
    response = replay.command(name, "mount status", re.compile(r"Endurance", re.I))
    charge = endurance(response)
    replay.command(name, "save", "Player saved.")
    saved = replay.snapshot(name)
    receipts = saved["receipts"]
    if not MOUNT_RECEIPTS.issubset(receipts) or any(
            not re.fullmatch(r"[0-9a-f]{64}", receipts[key]) for key in MOUNT_RECEIPTS):
        raise RuntimeError("Incomplete authoritative mount snapshot")
    return saved["room"], saved["gold"], charge, {key: receipts[key] for key in MOUNT_RECEIPTS}


def play_mounts(replay, home):
    rider, walker = home.GUEST, home.STRANGER
    replay.fixture("seed")
    seed_policy(replay, "X", "2002-north", 2)  # NO_MOUNTS exit only
    replay.start()
    replay.login(rider)
    replay.login(walker)
    initial = replay.snapshot(rider)
    if initial["room"] != 2002 or initial["gold"] < 500:
        raise RuntimeError("Expected the fixed synthetic Kista rider with purchase funds")
    replay.command(rider, "mount buy", re.compile(r"\bhorse\b", re.I))
    replay.command(rider, "retrieve 1", re.compile(r"\bhorse\b", re.I))
    replay.command(rider, "mount 1", re.compile(r"\bhorse\b", re.I))
    before = mount_state(replay, rider)
    if before[0] != 2002 or before[1] != initial["gold"] - 500 or before[2][0] <= 1:
        raise RuntimeError("Expected purchased Horse and sufficient mounted Endurance")
    denied = "Dismount before travelling along this route."
    for command in ("north", "go north"):
        replay.command(rider, command, denied)
        if mount_state(replay, rider) != before:
            raise RuntimeError("Denied exit changed room, gold, Endurance or mount receipts")
    replay.command(walker, "north", "Kista Stable Lane")
    replay.command(walker, "save", "Player saved.")
    if replay.snapshot(walker)["room"] != 8910:
        raise RuntimeError("Mount-restricted exit incorrectly denied walking")
    replay.check("real Horse purchase and mounted directional denial preserves Endurance", True)

    replay.drop(rider)
    replay.login(rider)
    restored = mount_state(replay, rider)
    # A legitimate reconnect may advance mount-placement bookkeeping.
    # Verify the saved room, gold and Endurance, then bind the new raw
    # mount receipts before testing that another denied move changes nothing.
    if restored[:3] != before[:3]:
        raise RuntimeError("Mounted state or Endurance changed on reconnect")
    replay.command(rider, "north", denied)
    if mount_state(replay, rider) != restored:
        raise RuntimeError("Reconnected rider bypassed exit policy")
    replay.drop()
    replay.stop()

    seed_policy(replay, "X", "2002-north", 0)
    seed_policy(replay, "R", "8910", 4)  # NO_MOUNTS destination only
    replay.start()
    replay.login(rider)
    restored = mount_state(replay, rider)
    if restored[:3] != before[:3]:
        raise RuntimeError("Mounted state or Endurance changed on restart")
    for command in ("north", "go north"):
        replay.command(rider, command, denied)
        if mount_state(replay, rider) != restored:
            raise RuntimeError("Denied destination changed saved mount state")
    replay.check("mounted room closure and riding state survive reconnect and restart", True)
    replay.drop()
    replay.stop()

    seed_policy(replay, "R", "8910", 0)
    replay.start()
    replay.login(rider)
    restored = mount_state(replay, rider)
    if restored[:3] != before[:3]:
        raise RuntimeError("Rider state changed before unrestricted travel")
    replay.command(rider, "north", "Kista Stable Lane")
    moved = mount_state(replay, rider)
    if (moved[0] != 8910 or moved[1] != before[1] or
            moved[2][1] != before[2][1] or moved[2][0] >= before[2][0] or moved[3] == restored[3]):
        raise RuntimeError("Successful mounted travel did not save room and Endurance together")
    replay.drop(rider)
    replay.login(rider)
    if mount_state(replay, rider)[:3] != moved[:3]:
        raise RuntimeError("Successful mounted travel was not restored on reconnect")
    replay.drop()
    replay.stop()
    seed_policy(replay, "X", "8910-south", 2)
    replay.start()
    replay.login(rider)
    restored = mount_state(replay, rider)
    if restored[:3] != moved[:3]:
        raise RuntimeError("Successful mounted travel was not restored on restart")
    replay.command(rider, "south", denied)
    if mount_state(replay, rider) != restored:
        raise RuntimeError("Restored riding state did not enforce the reverse exit")
    replay.check("unrestricted mounted movement saves room and Endurance together", True)

    replay.command(rider, "dismount", re.compile(r"dismount|horse", re.I))
    replay.command(rider, "south", "Kista Stables and Exercise Yard")
    replay.command(rider, "save", "Player saved.")
    replay.drop()
    replay.stop()
    seed_policy(replay, "R", "8910", 4)
    seed_policy(replay, "X", "2002-north", 2)
    replay.start()
    replay.login(rider)
    replay.command(rider, "go north", "Kista Stable Lane")
    replay.command(rider, "mount list", re.compile(r"\bhorse\b", re.I))
    replay.command(rider, "save", "Player saved.")
    saved = replay.snapshot(rider)
    if saved["room"] != 8910 or saved["gold"] != before[1] or not MOUNT_RECEIPTS.issubset(saved["receipts"]):
        raise RuntimeError("Dismounted travel did not preserve mount ownership and gold")
    replay.check("dismounted owner can walk through mount restrictions", True)
    replay.drop()
    replay.stop()


def worker(config):
    helpers = load("suite_worker_helpers", "replay-oceancrest-halls.py")
    home, isolation = helpers.home, helpers.isolation
    cfg = json.loads(home.regular(config).read_text())
    if (os.geteuid() != 0 or os.getpid() != 1 or
            any(home.namespaces()[name] == cfg["host_namespaces"][name]
                for name in ("net", "mnt", "pid"))):
        raise RuntimeError("Replay requires private mount, network and PID namespaces")
    subprocess.run(["mount", "--make-rprivate", "/"], check=True, timeout=5)
    isolation.loopback()
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise RuntimeError("Replay requires loopback-only networking")
    scenario = cfg.get("scenario", "policies")
    if scenario not in ("policies", "mounts"):
        raise RuntimeError("Unknown native flag replay scenario")
    required = MOUNT_CHECKS if scenario == "mounts" else CHECKS
    replay = helpers.Replay(cfg, config.parent)
    binary = replay.rootfs / "bin/hollowdeep"
    try:
        if home.digest(home.regular(binary)) != cfg["binary"]:
            raise RuntimeError("Isolated executable differs from staged candidate")
        (play_mounts if scenario == "mounts" else play)(replay, home)
        if (len(replay.checks) != len(required) or set(replay.checks) != required or
                home.digest(home.regular(binary)) != cfg["binary"]):
            raise RuntimeError("Incomplete or changed native policy replay")
        receipt = "mount-replay.json" if scenario == "mounts" else "policy-replay.json"
        with (config.parent / receipt).open("x") as handle:
            json.dump({"status": "passed", "manifest": cfg["manifest"], "binary": cfg["binary"],
                       "checks": sorted(required)}, handle, indent=2, sort_keys=True)
            handle.write("\n")
    finally:
        for client in replay.clients.values():
            client.close()
        isolation.stop(replay.process)


def run(candidate, predecessor, output, candidate_pin, predecessor_pin, proof_pin, spell_help, spell_pin):
    staging = load("suite_staging", "stage-native-flag-suite.py")
    native = load("suite_native", "stage-item-marks.py")
    mirror = load("suite_mirror_replay", "replay-mirror-target.py")
    helpers = load("suite_helpers", "replay-oceancrest-halls.py")
    home, isolation = helpers.home, helpers.isolation
    combined = load("suite_receipts", "replay-hunter-item-marks.py")
    if os.geteuid() != 0 or any(
            path == root or root in path.parents
            for path in (candidate, predecessor) for root in isolation.FORBIDDEN_ROOTS):
        raise RuntimeError("Use reviewed private staged candidates on the native build host")
    os.umask(0o077)
    output = isolation.safe_output(output, candidate)
    if output == predecessor or predecessor in output.parents:
        raise RuntimeError("Replay output must be separate from both candidates")
    verify = lambda: staging.verify_candidate(native, candidate, predecessor, candidate_pin,
                                               predecessor_pin, proof_pin, spell_help, spell_pin)
    state = verify()
    manifest = state[0]
    binary = manifest["candidate"][native.BINARY]
    adapter = SimpleNamespace(party=native.party, BINARY=native.BINARY)
    output.mkdir(mode=0o700)
    checks = []
    for name, script, required, receipt, world in (
        ("policies", Path(__file__).resolve(), CHECKS, "policy-replay.json", {}),
        ("mounts", Path(__file__).resolve(), MOUNT_CHECKS, "mount-replay.json", {}),
        ("mirror", HERE / "replay-mirror-target.py", mirror.CHECKS,
         "mirror-target-replay.json", {mirror.HELP: manifest["replay_world"][mirror.HELP]}),
    ):
        folder = output / name
        folder.mkdir(mode=0o700)
        defines = ("HD_OCEANCREST_REPLAY",)
        if name == "mounts":
            defines += ("HD_MOUNT_ROUTE_REPLAY",)
        fixture = home.build_fixture(candidate, folder, adapter, defines)
        home.prepare_rootfs(candidate, fixture, folder, adapter, sorted(world))
        config = folder / "replay-config.json"
        cfg = {"host_namespaces": home.namespaces(), "manifest": candidate_pin, "binary": binary,
               "scenario": name}
        if name == "mirror":
            cfg["help"] = world[mirror.HELP]
        config.write_text(json.dumps(cfg) + "\n")
        with (folder / "replay.log").open("wb") as log:
            process = subprocess.Popen([
                "unshare", "--mount", "--net", "--pid", "--fork", "--kill-child=KILL", "--mount-proc",
                sys.executable, "-B", str(script), "--worker", str(config),
            ], stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                if process.wait(timeout=300):
                    raise RuntimeError("Review the private " + name + " replay log")
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=5)
                raise
        record = json.loads(home.regular(folder / receipt).read_text())
        combined.verify_receipt(record, candidate_pin, binary, required)
        if set(checks) & required or verify() != state:
            raise RuntimeError("Overlapping checks or changed private candidate")
        checks.extend(sorted(required))
    with (output / "supplemental-replay.json").open("x") as handle:
        json.dump({"status": "passed", "manifest": candidate_pin, "binary": binary,
                   "checks": sorted(checks),
                   "activation": "not authorized; inherited and DM policy replay still required"},
                  handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(f"PASS: {len(checks)} supplemental native checks on one executable", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path, nargs="?")
    parser.add_argument("predecessor", type=Path, nargs="?")
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--candidate-sha256")
    parser.add_argument("--predecessor-sha256")
    parser.add_argument("--stage-proof-sha256")
    parser.add_argument("--spell-help", type=Path)
    parser.add_argument("--spell-help-sha256")
    parser.add_argument("--worker", type=Path)
    args = parser.parse_args()
    if args.worker:
        worker(args.worker)
    elif all((args.candidate, args.predecessor, args.output, args.candidate_sha256,
              args.predecessor_sha256, args.stage_proof_sha256, args.spell_help, args.spell_help_sha256)):
        run(args.candidate.resolve(strict=True), args.predecessor.resolve(strict=True), args.output,
            args.candidate_sha256, args.predecessor_sha256, args.stage_proof_sha256,
            args.spell_help.resolve(strict=True), args.spell_help_sha256)
    else:
        parser.error("Supply staged candidates, a fresh replay directory and reviewed pins")
