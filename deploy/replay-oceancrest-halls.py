#!/usr/bin/env python3
"""Run the exact ELF32 Oceancrest candidate with disposable clan members."""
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
spec = importlib.util.spec_from_file_location("home_ownership_replay", HERE / "replay-home-ownership.py")
home = importlib.util.module_from_spec(spec)
spec.loader.exec_module(home)
isolation = home.isolation
BINARY = "src_3.00/frp.new"
WORLD = {"rooms/r00757", *(f"rooms/r{n:05d}" for n in range(8600, 8673)), "help/help.240"}


class Replay(home.Replay):
    def check(self, name, condition):
        self.checks.append(name)
        if not condition:
            raise RuntimeError(name)
        print("PASS:", name, flush=True)

    def run(self):
        self.fixture("seed")
        ledger = self.rootfs / "hollowdeep-data/clans.db"
        with ledger.open("x") as file:
            file.write("HOLLOWDEEP_CLANS 2 202001 18262 1 2 0 0\n"
                       "beacon Homeowner - 0 0\n0 Homeowner\n0 Homeguest\n")
            os.fchown(file.fileno(), 65534, 65534)
        leader, member, outsider = home.OWNER, home.GUEST, home.STRANGER
        self.start()
        for player in (leader, member, outsider):
            self.login(player)
            self.command(player, "north", "Oceancrest Circle")
            self.command(player, "go guildhall", "Oceancrest Guild Registry")
        self.check("native public entrance", all(self.snapshot(p)["room"] == 8600 for p in (leader, member, outsider)))
        self.command(outsider, "hclan hall enter", "You need to join a clan first")
        self.command(member, "hclan hall claim", "eligible clan leader")
        self.check("outsider access and nonleader claims denied", self.snapshot(outsider)["room"] == 8600)
        self.command(leader, "hclan hall claim", "Oceancrest hall claimed")
        self.command(leader, "hclan hall claim", "eligible clan leader")
        self.check("one plot, no gold deducted, legacy ledger migrated", ledger.read_text().startswith("HOLLOWDEEP_CLANS 3 ") and
                   self.snapshot(leader)["gold"] == 345678)
        for player in (leader, member):
            self.action(player, "hclan hall enter", "Oceancrest Guild Hall 01 - Entry")
        self.check("leader and member reach verified saved entry", all(self.snapshot(p)["room"] == 8601 for p in (leader, member)))
        self.action(leader, "hclan hall commons", "Oceancrest Guild Hall 01 - Commons")
        self.action(leader, "hclan hall meeting", "Oceancrest Guild Hall 01 - Meeting Room")
        self.check("navigation stays inside the owned plot", self.snapshot(leader)["room"] == 8603)
        self.command(leader, "hclan hall post Bring lanterns.", "Clan notice saved")
        self.command(member, "hclan hall post Replaced.", "only the leader")
        self.command(member, "hclan hall notice", "Bring lanterns.")
        self.check("notice editing follows clan leadership", "4272696e67206c616e7465726e732e" in ledger.read_text())
        self.command(leader, "hclan transfer Homeguest", "Leadership offered")
        self.command(member, "hclan lead beacon", "You accepted clan leadership")
        self.command(member, "hclan hall post Meet here.", "Clan notice saved")
        self.command(leader, "hclan hall notice", "Meet here.")
        self.check("leadership transfer retains the same plot", self.snapshot(leader)["room"] == 8603)
        self.drop()
        self.stop(abrupt=True)
        self.start()
        self.login(leader)
        self.login(member)
        self.command(leader, "hclan hall notice", "Meet here.")
        self.check("claim, notice and private room survive restart", self.snapshot(leader)["room"] == 8603)
        self.drop(leader)
        self.command(member, "hclan kick Homeowner", "Clan member removed")
        self.login(leader)
        self.check("offline revocation redirects and persists", self.snapshot(leader)["room"] == 8600)
        self.command(member, "hclan invite Homeowner", "Invitation saved")
        self.command(leader, "hclan accept beacon", "You joined the clan")
        self.action(leader, "hclan hall enter", "Oceancrest Guild Hall 01 - Entry")
        self.command(member, "hclan kick Homeowner", "Clan member removed")
        self.command(leader, "hclan hall enter", "You need to join a clan first")
        self.check("online revocation ejects and persists", self.snapshot(leader)["room"] == 8600)
        self.command(member, "hclan disband confirm", "Clan disbanded")
        self.check("disband clears plot and returns the leader", self.snapshot(member)["room"] == 8600 and
                   ledger.read_text().startswith("HOLLOWDEEP_CLANS 2 "))
        self.drop()
        self.stop()


def worker(config_path):
    config = json.loads(home.regular(config_path).read_text())
    if (os.geteuid() != 0 or os.getpid() != 1 or
            any(home.namespaces()[n] == config["host_namespaces"][n] for n in ("net", "mnt", "pid"))):
        raise RuntimeError("Replay needs fresh mount, network and PID namespaces.")
    subprocess.run(["mount", "--make-rprivate", "/"], check=True, timeout=5)
    isolation.loopback()
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise RuntimeError("Replay must be loopback only.")
    replay = Replay(config, config_path.parent)
    try:
        if set(config["world"]) != WORLD or any(
                home.digest(home.regular(replay.rootfs / p)) != sha for p, sha in config["world"].items()):
            raise RuntimeError("Jailed room or help input differs from the candidate.")
        binary = replay.rootfs / "bin/hollowdeep"
        if home.digest(binary) != config["binary"]:
            raise RuntimeError("Jailed executable differs from the candidate.")
        replay.run()
        if home.digest(binary) != config["binary"]:
            raise RuntimeError("Jailed executable changed during replay.")
        (replay.output / "replay.json").write_text(json.dumps({
            "status": "passed", "candidate_manifest_sha256": config["manifest"],
            "candidate_binary_sha256": config["binary"], "checks": replay.checks,
        }, indent=2) + "\n")
        print(f"OCEANCREST REPLAY PASSED: {len(replay.checks)} checks", flush=True)
    finally:
        for client in replay.clients.values():
            client.close()
        isolation.stop(replay.process)


def run(candidate, output):
    if os.geteuid() != 0:
        raise RuntimeError("Use the reviewed root build host.")
    candidate = candidate.resolve(strict=True)
    if any(candidate == root or root in candidate.parents for root in isolation.FORBIDDEN_ROOTS):
        raise RuntimeError("Use an isolated staged candidate.")
    os.umask(0o077)
    manifest_path = home.regular(candidate / "manifest.json")
    manifest = json.loads(manifest_path.read_text())
    targets = manifest["candidate"]
    if (manifest.get("format") != "hollowdeep-oceancrest-halls-candidate" or
            any(home.digest(home.regular(candidate / p)) != targets.get(p) for p in WORLD | {BINARY})):
        raise RuntimeError("Oceancrest candidate manifest differs from its files.")
    output = isolation.safe_output(output, candidate)
    output.mkdir(mode=0o700)
    stage = SimpleNamespace(party=home.stage_adapter().party, BINARY=BINARY)
    fixture = home.build_fixture(candidate, output, stage, ("HD_OCEANCREST_REPLAY",))
    home.prepare_rootfs(candidate, fixture, output, stage, sorted(WORLD))
    config = output / "replay-config.json"
    config.write_text(json.dumps({"host_namespaces": home.namespaces(), "binary": targets[BINARY],
                                  "world": {p: targets[p] for p in WORLD},
                                  "manifest": home.digest(manifest_path)}) + "\n")
    with (output / "replay.log").open("wb") as log:
        process = subprocess.Popen(["unshare", "--mount", "--net", "--pid", "--fork", "--kill-child=KILL",
                                    "--mount-proc", sys.executable, "-B", str(Path(__file__).resolve()),
                                    "--worker", str(config)], stdout=log, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        try:
            if process.wait(timeout=300):
                raise RuntimeError(f"Inspect {output / 'replay.log'} for the failed scenario.")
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
        run(args.candidate, args.output)
    else:
        parser.error("Supply the candidate and a fresh replay directory.")
