#!/usr/bin/env python3
"""Verify a targeted five-image ward in a disposable native multiplayer realm.

Requires the explicitly reviewed predecessor and staged candidate. Copies only
the reviewed executable, one spell help page and synthetic fixture into the
jail. No live player records or realm files are used. Never activates a build.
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
import time
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
HELP = "help/spell.63"
CHECKS = {
    "targeted ward and caster MP",
    "recipient duplicate rejection and independent self ward",
    "missing and remote targets rejected",
    "recipient disconnect clears only recipient ward",
}


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def verify(candidate, predecessor, manifest_sha, predecessor_sha):
    native = load("mirror_native", "stage-item-marks.py")
    patch = load("mirror_patch", "mirror-target.py")
    support, sources, binary = native.party.support, native.sources, native.BINARY
    targets = {binary, "src_3.00/magic1.c", HELP}
    for directory in (candidate, candidate / "src_3.00", candidate / "help",
                      predecessor, predecessor / "src_3.00", predecessor / "help"):
        support.protected_dir(directory)
    raw = support.regular(candidate / "manifest.json")
    old = support.regular(predecessor / "manifest.json")
    if (support.digest(raw) != manifest_sha or support.digest(old) != predecessor_sha):
        raise RuntimeError("Manifest checksums differ from independent review")
    manifest, baseline = json.loads(raw), json.loads(old)
    if (manifest.get("mirror_target") is not True or manifest.get("mirror5") is not True or
            manifest.get("rooms") != {} or manifest.get("predecessor_manifest") != predecessor_sha):
        raise RuntimeError("The reviewed Mirror Images successor manifest is required")
    before = {name: native.party.hash_at(predecessor, name) for name in targets}
    after = {name: native.party.hash_at(candidate, name) for name in targets}
    snapshot = sources.snapshot_source(predecessor)
    expected = patch.transform(snapshot)
    actual = sources.snapshot_source(candidate)
    expected_help = patch.transform_help(support.regular(predecessor / HELP).decode("latin-1")).encode("latin-1")
    if (any(value is None for value in (*before.values(), *after.values())) or
            sources.source_hashes(snapshot) != baseline["candidate_source_inputs"] or
            before[binary] != baseline["candidate"][binary] or
            manifest["baseline"] != before or manifest["candidate"] != after or
            expected != actual or sources.source_hashes(actual) != manifest["candidate_source_inputs"] or
            support.regular(candidate / HELP) != expected_help):
        raise RuntimeError("Staged files differ from the exact reviewed ward transformation")
    for inventory in (baseline.get("candidate", {}), baseline.get("replay_world", {})):
        if HELP in inventory and inventory[HELP] != before[HELP]:
            raise RuntimeError("Predecessor spell help differs from its manifest")
    native.validate_binary(candidate / binary, predecessor / binary)
    return manifest


def mana(response):
    values = re.findall(r"MP (\d+)/", response)
    if not values:
        raise RuntimeError("Missing authoritative mana prompt")
    return int(values[-1])


def play(replay, home):
    caster, recipient = home.GUEST, home.STRANGER
    replay.fixture("seed")
    ledger = replay.rootfs / "hollowdeep-data/staff.db"
    # Existing reviewed staff-magic fixture: deterministic casting, no live role edits.
    with ledger.open("x") as handle:
        handle.write(f"HOLLOWDEEP_STAFF 1 1 0\n{caster} 3 0\n")
        os.fchown(handle.fileno(), 65534, 65534)
    replay.start()
    for character in (caster, recipient):
        replay.login(character)
    replay.command(caster, "help mirror-images", "cast mirror-images [player]")
    before = mana(replay.command(caster, "effect", "No active spell effects."))
    result = replay.command(caster, "cast mirror-images " + recipient,
                            "You invoke mirror-images on " + recipient)
    if before - mana(result) != 30:
        raise RuntimeError("The caster must pay exactly 30 MP")
    replay.command(recipient, "effect", "5/5 hits remaining")
    replay.command(caster, "effect", "No active spell effects.")
    replay.check("targeted ward and caster MP", True)

    time.sleep(3.1)
    before = mana(replay.command(caster, "effect", "No active spell effects."))
    result = replay.command(caster, "cast mirror-images " + recipient, "already active")
    if mana(result) != before:
        raise RuntimeError("Duplicate recipient ward spent MP")
    replay.command(recipient, "effect", "5/5 hits remaining")
    time.sleep(3.1)
    replay.command(caster, "cast mirror-images", "You invoke mirror-images")
    replay.command(caster, "effect", "5/5 hits remaining")
    replay.command(recipient, "effect", "5/5 hits remaining")
    replay.check("recipient duplicate rejection and independent self ward", True)

    replay.command(recipient, "east", "Housing Mage Trainer")
    for name in ("Nobody", recipient):
        time.sleep(3.1)
        before = mana(replay.command(caster, "effect", "5/5 hits remaining"))
        result = replay.command(caster, "cast mirror-images " + name, "Choose a living player here.")
        if mana(result) != before:
            raise RuntimeError("Invalid target spent MP")
    replay.command(recipient, "west", "Housing Replay Arrival")
    replay.check("missing and remote targets rejected", True)

    replay.drop(recipient)
    replay.login(recipient)
    replay.command(recipient, "effect", "No active spell effects.")
    replay.command(caster, "effect", "5/5 hits remaining")
    replay.check("recipient disconnect clears only recipient ward", True)
    replay.drop()
    replay.stop()


def worker(config):
    helpers = load("mirror_replay_helpers", "replay-oceancrest-halls.py")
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
        if (home.digest(home.regular(binary)) != cfg["binary"] or
                home.digest(home.regular(replay.rootfs / HELP)) != cfg["help"]):
            raise RuntimeError("Isolated executable or spell help differs from staged candidate")
        play(replay, home)
        if (len(replay.checks) != len(CHECKS) or set(replay.checks) != CHECKS or
                home.digest(home.regular(binary)) != cfg["binary"] or
                home.digest(home.regular(replay.rootfs / HELP)) != cfg["help"]):
            raise RuntimeError("Incomplete or changed native replay")
        with (config.parent / "mirror-target-replay.json").open("x") as handle:
            json.dump({"status": "passed", "manifest": cfg["manifest"], "binary": cfg["binary"],
                       "checks": sorted(CHECKS), "activation": "separate review required"},
                      handle, indent=2, sort_keys=True)
            handle.write("\n")
    finally:
        for client in replay.clients.values():
            client.close()
        isolation.stop(replay.process)


def run(candidate, predecessor, output, manifest_sha, predecessor_sha):
    helpers = load("mirror_replay_helpers", "replay-oceancrest-halls.py")
    home, isolation = helpers.home, helpers.isolation
    native = load("mirror_native", "stage-item-marks.py")
    if (os.geteuid() != 0 or
            any(path == root or root in path.parents
                for path in (candidate, predecessor) for root in isolation.FORBIDDEN_ROOTS)):
        raise RuntimeError("Use reviewed private staged candidates on the native build host")
    os.umask(0o077)
    output = isolation.safe_output(output, candidate)
    if output == predecessor or predecessor in output.parents:
        raise RuntimeError("Replay output must be outside both candidates")
    manifest = verify(candidate, predecessor, manifest_sha, predecessor_sha)
    output.mkdir(mode=0o700)
    adapter = SimpleNamespace(party=native.party, BINARY=native.BINARY)
    fixture = home.build_fixture(candidate, output, adapter, ("HD_OCEANCREST_REPLAY",))
    home.prepare_rootfs(candidate, fixture, output, adapter, [HELP])
    config = output / "replay-config.json"
    config.write_text(json.dumps({
        "host_namespaces": home.namespaces(), "manifest": manifest_sha,
        "binary": manifest["candidate"][native.BINARY], "help": manifest["candidate"][HELP],
    }) + "\n")
    with (output / "replay.log").open("wb") as log:
        process = subprocess.Popen([
            "unshare", "--mount", "--net", "--pid", "--fork", "--kill-child=KILL", "--mount-proc",
            sys.executable, "-B", str(Path(__file__).resolve()), "--worker", str(config),
        ], stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            if process.wait(timeout=240):
                raise RuntimeError("Mirror Images replay failed; review the private replay.log")
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=5)
            raise
    if verify(candidate, predecessor, manifest_sha, predecessor_sha) != manifest:
        raise RuntimeError("Candidate changed during private replay")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path, nargs="?")
    parser.add_argument("predecessor", type=Path, nargs="?")
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--manifest-sha256")
    parser.add_argument("--predecessor-sha256")
    parser.add_argument("--worker", type=Path)
    args = parser.parse_args()
    if args.worker:
        worker(args.worker)
    elif all((args.candidate, args.predecessor, args.output, args.manifest_sha256, args.predecessor_sha256)):
        run(args.candidate.resolve(strict=True), args.predecessor.resolve(strict=True),
            args.output, args.manifest_sha256, args.predecessor_sha256)
    else:
        parser.error("Supply the two private candidates, a new replay directory and reviewed checksums")
