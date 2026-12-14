#!/usr/bin/env python3
"""Replay both feature sets against one exact, isolated successor binary.

Never activates the live realm or uses production player records.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ITEM_CHECKS = {"binding and drop protection", "salvage and item permissions", "marks survive restart"}


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def verify_receipt(record, manifest, binary, required):
    checks = record.get("checks") if isinstance(record, dict) else None
    if (not isinstance(checks, list) or not all(isinstance(check, str) for check in checks) or
            len(checks) != len(required) or set(checks) != required or
            record.get("status") != "passed" or record.get("manifest") != manifest or
            record.get("binary") != binary):
        raise RuntimeError("Replay receipt does not prove the exact candidate and check inventory")


def combined_receipt(item, hunter, manifest, binary, hunter_checks):
    if ITEM_CHECKS & hunter_checks:
        raise RuntimeError("Combined replay check names must be distinct")
    verify_receipt(item, manifest, binary, ITEM_CHECKS)
    verify_receipt(hunter, manifest, binary, hunter_checks)
    return {"status": "passed", "manifest": manifest, "binary": binary,
            "checks": sorted(ITEM_CHECKS | hunter_checks),
            "activation": "not authorized; separate guarded activation review required"}


def run_hunter(candidate, predecessor, output, manifest, baseline, world, digest, runner):
    stage, home, isolation = runner.stage, runner.home, runner.isolation
    output.mkdir(mode=0o700)
    runner.preflight(candidate)
    home.FIXTURE = runner.journal.bounty.FIXTURE
    adapter = SimpleNamespace(party=stage.party, BINARY=stage.BINARY)
    defines = ("HD_OCEANCREST_REPLAY", "HD_VOID_REALM_REPLAY", "HD_VOID2_REPLAY", "HD_VOIDWARDS_REPLAY")
    fixture = home.build_fixture(candidate, output, adapter, defines)
    home.prepare_rootfs(candidate, fixture, output, adapter, sorted(stage.HELP))
    runner.prepare_rollback(output, manifest, predecessor / stage.BINARY)
    config = output / "replay-config.json"
    config.write_text(json.dumps({
        **{flag: baseline[flag] for flag in (*stage.JOURNAL_FEATURES, *stage.BONUS_FEATURES,
                                           *stage.FLAG_FEATURES, "hunter_services")},
        "predecessor_manifest": baseline["predecessor_manifest"],
        "predecessor_chain": baseline["predecessor_chain"],
        "previous": manifest["baseline"][stage.BINARY],
        "host_namespaces": home.namespaces(), "binary": manifest["candidate"][stage.BINARY],
        "world": {name: world[name] for name in stage.HELP}, "manifest": digest,
    }) + "\n")
    with (output / "replay.log").open("wb") as log:
        process = subprocess.Popen([
            "unshare", "--mount", "--net", "--pid", "--fork", "--kill-child=KILL", "--mount-proc",
            sys.executable, "-B", str(HERE / "replay-hunter-services.py"), "--worker", str(config),
        ], stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            if process.wait(timeout=900):
                raise RuntimeError(f"Review {output / 'replay.log'} for the failed combined Hunter scenario")
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=5)
            raise


def run(candidate, predecessor, output):
    staging = load("combined_stage", "stage-hunter-item-marks.py")
    items = staging.load("item_stage", "stage-item-marks.py")
    hunter = load("hunter_replay", "replay-hunter-services.py")
    item_replay = load("item_replay", "replay-clan-expeditions.py")
    isolation = hunter.isolation
    if os.geteuid() != 0 or any(
            path == root or root in path.parents
            for path in (candidate, predecessor) for root in isolation.FORBIDDEN_ROOTS):
        raise RuntimeError("Use reviewed private staged candidates on the native build host")
    os.umask(0o077)
    output = isolation.safe_output(output, candidate)
    if output == predecessor or predecessor in output.parents:
        raise RuntimeError("Replay output must be separate from both candidates")
    verify = lambda: staging.verify_replay_candidate(candidate, predecessor, hunter=hunter.stage, items=items)
    manifest, baseline, world = verify()
    proof = items.party.support.regular(candidate / "hunter-item-stage.json")
    digest = items.party.support.digest(items.party.support.regular(candidate / "manifest.json"))
    binary = manifest["candidate"][items.BINARY]
    output.mkdir(mode=0o700)
    item_replay.run(candidate, output / "items")
    if verify() != (manifest, baseline, world):
        raise RuntimeError("Candidate changed during item replay")
    run_hunter(candidate, predecessor, output / "hunter", manifest, baseline, world, digest, hunter)
    if (verify() != (manifest, baseline, world) or
            items.party.support.regular(candidate / "hunter-item-stage.json") != proof or
            items.party.support.digest(items.party.support.regular(candidate / "manifest.json")) != digest):
        raise RuntimeError("Candidate changed during Hunter replay")
    receipt = combined_receipt(
        json.loads(items.party.support.regular(output / "items/replay.json")),
        json.loads(items.party.support.regular(output / "hunter/replay.json")),
        digest, binary, hunter.stage.CHECKS)
    with (output / "combined-replay.json").open("x") as handle:
        json.dump(receipt, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(f"PASS: {len(receipt['checks'])} checks on the same exact staged executable", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("hunter_candidate", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.candidate.resolve(strict=True), args.hunter_candidate.resolve(strict=True), args.output)
