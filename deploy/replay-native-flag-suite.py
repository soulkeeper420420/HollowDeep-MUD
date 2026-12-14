#!/usr/bin/env python3
"""Replay new world and player policies on the exact private flag-suite executable.

This is a supplementary native replay, not the full activation receipt.
It does not certify the inherited 27 Hunter/Item checks or actual mounted
travel, which require their own scenarios. All records are synthetic.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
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


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def seed_policy(replay, category, key, bits):
    """Set only a known synthetic world bank while the disposable server is stopped."""
    if replay.clients or (replay.process is not None and replay.process.poll() is None):
        raise RuntimeError("Stop the isolated realm before seeding a policy")
    allowed = {("R", "1"), ("R", "128"), ("X", "1-east")}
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
    replay = helpers.Replay(cfg, config.parent)
    binary = replay.rootfs / "bin/hollowdeep"
    try:
        if home.digest(home.regular(binary)) != cfg["binary"]:
            raise RuntimeError("Isolated executable differs from staged candidate")
        play(replay, home)
        if (len(replay.checks) != len(CHECKS) or set(replay.checks) != CHECKS or
                home.digest(home.regular(binary)) != cfg["binary"]):
            raise RuntimeError("Incomplete or changed native policy replay")
        with (config.parent / "policy-replay.json").open("x") as handle:
            json.dump({"status": "passed", "manifest": cfg["manifest"], "binary": cfg["binary"],
                       "checks": sorted(CHECKS)}, handle, indent=2, sort_keys=True)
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
        ("mirror", HERE / "replay-mirror-target.py", mirror.CHECKS,
         "mirror-target-replay.json", {mirror.HELP: manifest["replay_world"][mirror.HELP]}),
    ):
        folder = output / name
        folder.mkdir(mode=0o700)
        fixture = home.build_fixture(candidate, folder, adapter, ("HD_OCEANCREST_REPLAY",))
        home.prepare_rootfs(candidate, fixture, folder, adapter, sorted(world))
        config = folder / "replay-config.json"
        cfg = {"host_namespaces": home.namespaces(), "manifest": candidate_pin, "binary": binary}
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
                   "activation": "not authorized; inherited and mounted travel replay still required"},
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
