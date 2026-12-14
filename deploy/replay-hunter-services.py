#!/usr/bin/env python3
"""Replay the exact Guild desk candidate and every inherited Journal gate."""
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


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


journal = load("hunter_services_previous_replay", "replay-journal.py")
stage = load("hunter_services_stage", "stage-hunter-services.py")
home, isolation = journal.home, journal.isolation
SUBJECTS = (home.GUEST, home.STRANGER, home.BUYER)


class Replay(journal.Replay):
    def check(self, name, condition):
        # The Journal parent intentionally accepts only its own inventory.
        # Enforce the complete superset here without changing the parent set.
        if name not in stage.CHECKS or name in self.checks:
            raise RuntimeError("Unexpected or duplicate hunter-services check: " + name)
        if not condition:
            raise RuntimeError(name)
        self.checks.append(name)
        print("PASS:", name, flush=True)

    def hunter_files(self):
        result = self.journal_files()
        for path in sorted({f"objmon/m{row[0] // 100:02}" for row in journal.bounty.stage.CATALOG}):
            result[path] = home.digest(home.regular(self.rootfs / path))
        return result

    def hunter_assets(self):
        return {name: self.journal_assets(name) for name in SUBJECTS}

    def hunter_records(self):
        # Movement is explicit in the scenario. Every bounty field and asset
        # remains comparable while a character visits the three desks.
        return {name: {key: value for key, value in self.bounty_state(name).items() if key != "room"}
                for name in SUBJECTS}

    def hunter_reads(self, name, cases):
        before, assets, records = self.hunter_files(), self.hunter_assets(), self.hunter_records()
        responses = {}
        for line, expected in cases:
            responses[line] = journal.wrapped_command(
                self.clients[name], line, expected, paginate=line.startswith("help "), empty_page_eof=True)
        if (self.hunter_files() != before or self.hunter_assets() != assets or self.hunter_records() != records):
            raise RuntimeError("A read-only hunter command changed authoritative state or assets")
        return responses

    def save_hunter_assets(self, expected_assets, expected_records):
        # Saving is an explicit replay action outside each read-only window.
        # It also catches an unintended in-memory change once persisted.
        for name in SUBJECTS:
            self.command(name, "save", "Player saved.")
        if self.hunter_assets() != expected_assets or self.hunter_records() != expected_records:
            raise RuntimeError("Hunter reads changed assets or bounty state when explicitly saved")

    def run_hunter_gate_denials(self):
        hero, member, applicant = SUBJECTS
        initial = {name: self.bounty_state(name) for name in SUBJECTS}
        if (initial[hero]["completed"] != 2 or not 0 < initial[hero]["reputation"] < 10 or
                initial[member]["completed"] != 1 or initial[member]["reputation"] != 1 or
                initial[applicant]["completed"] != 0 or initial[applicant]["reputation"] != 0):
            raise RuntimeError("The inherited bounty claims did not produce the required Guild gate states")
        self.start()
        for name in SUBJECTS:
            self.login(name)
        # The idle participant was left in the ordinary daily target room.
        # Walk back through its real fixture exit before checking the desk.
        self.bounty_move(applicant, "south", "bounty board")
        assets, records = self.hunter_assets(), self.hunter_records()
        self.hunter_reads(hero, (
            ("help bounty", ("bounty services", "bounty dossier <id>", "Tracker")),
            ("bounty guild", ("Chartered Novice", "Elite trophies 1/3", "bounty services")),
            ("bounty services", ("Dossiers: locked until Tracker", "Town Square", "Oceancrest Memorial Fountain", "Kista Stables")),
            ("bounty dossier mansion-rats", f"require Tracker (10 reputation; {10 - initial[hero]['reputation']} more needed)"),
        ))
        self.hunter_reads(member, (
            ("bounty guild", "Chartered Novice"),
            ("bounties services", "Tracker (10 reputation; 9 more needed)"),
            ("bounty dossier mansion-rats", "require Tracker (10 reputation; 9 more needed)"),
        ))
        self.hunter_reads(applicant, (
            ("bounty guild", "Applicant - claim any contract for your charter"),
            ("bounty services", "locked until your first successful bounty claim earns a Guild charter"),
            ("bounty dossier mansion-rats", "Claim your first bounty to earn a Hunter's Guild charter"),
        ))
        self.save_hunter_assets(assets, records)
        self.check(stage.DISCOVERY_CHECK, True)
        self.drop()
        self.stop()

    def dossier_cases(self):
        contracts, catalog = journal.bounty.CONTRACTS, journal.bounty.stage.CATALOG
        if len(contracts) != 9 or len(catalog) != 9:
            raise RuntimeError("The reviewed dossier fixture must contain exactly nine target templates")
        # bounty-fixture.c independently creates these owned synthetic
        # templates with level 1, maximum HP 96 and no combat flags.
        return tuple(("bounty dossier " + contract[0], (
            "HUNTER'S GUILD / DOSSIER", "[" + contract[0] + "]", "Target: " + target[1],
            "Template level: 1 | Maximum HP: 96",
            "Recorded combat traits: no listed combat flags are set.",
        )) for contract, target in zip(contracts, catalog))

    def run_hunter_services(self):
        hero, member, applicant = SUBJECTS
        initial = {name: self.bounty_state(name) for name in SUBJECTS}
        # run_outfitter uses the existing protected, stopped bounty-standing
        # fixture: global reputation 0x20 (32), local standing 20. No new
        # fixture mutation, receipts, synthetic claims or live grants are added.
        if (initial[hero]["completed"] != 2 or initial[hero]["reputation"] != 32 or
                initial[hero]["room"] != 2002 or initial[member]["reputation"] != 1 or
                initial[applicant]["completed"] != 0):
            raise RuntimeError("The inherited outfitter and Journal replay state differs from the reviewed scenario")
        self.start()
        for name in SUBJECTS:
            self.login(name)
        assets, records = self.hunter_assets(), self.hunter_records()
        self.hunter_reads(hero, (
            ("bounty guild", ("Chartered Hunter | 32 reputation | 2 claims", "Elite trophies 1/3")),
            ("bounty services", ("Dossiers: ready at the Kista Guild desk", "[lantern] 10 required - claimed",
                                 "[havenring] 20 required - claimed", "[saltwatch] 10 required - locked",
                                 "[tidering] 20 required - locked", "[trailguard] 10 required - locked",
                                 "[ridgering] 20 required - locked")),
            ("bounty merchant", "Regional outfitters"),
        ))
        self.hunter_reads(hero, self.dossier_cases())
        self.bounty_move(hero, "west", "bounty board")
        self.hunter_reads(hero, (("bounty services", "Dossiers: ready at the Brownhaven Guild desk"),))
        self.hunter_reads(hero, self.dossier_cases())
        self.bounty_move(hero, "east", "bounty board")
        self.hunter_reads(hero, (("bounties services", "Dossiers: ready at the Oceancrest Guild desk"),))
        self.hunter_reads(hero, self.dossier_cases())
        self.hunter_reads(hero, (
            ("bounties dossier mansion-rats", "Template level: 1 | Maximum HP: 96"),
            ("bounty dossier not-a-contract", "Unknown contract ID"),
            ("bounty dossier 1", "Unknown contract ID"),
        ))
        invalid = ("bounty services " + member, "bounty dossier", "bounty dossier mansion-rats " + member,
                   "bounty services redeem", "bounty dossier mansion-rats claim")
        rejected = self.hunter_reads(hero, tuple((line, "BOUNTY BOARDS / Regional contracts") for line in invalid))
        if any("HUNTER'S GUILD / DOSSIER" in journal.journal_text(text) or
               "Bounty accepted" in journal.journal_text(text) or "Bounty claimed" in journal.journal_text(text)
               for text in rejected.values()):
            raise RuntimeError("Malformed hunter-service syntax reached a dossier or mutation")
        self.bounty_move(hero, "north", "goblin")
        remote = self.hunter_reads(hero, (
            ("bounty services", "Dossiers: unlocked. Visit a Guild desk"),
            ("bounty dossier mansion-rats", ("Visit a Hunter's Guild desk", "Town Square",
                                             "Oceancrest Memorial Fountain", "Kista Stables")),
        ))
        if "Template level:" in journal.journal_text(remote["bounty dossier mansion-rats"]):
            raise RuntimeError("A dossier was disclosed away from a Guild desk")
        self.bounty_move(hero, "south", "bounty board")
        self.bounty_move(hero, "west", "bounty board")
        self.hunter_reads(member, (("bounty dossier mansion-rats", "require Tracker (10 reputation; 9 more needed)"),))
        self.hunter_reads(applicant, (("bounty dossier mansion-rats", "Claim your first bounty to earn a Hunter's Guild charter"),))
        self.check(stage.DOSSIER_CHECK, True)

        self.hunter_reads(hero, (
            ("journal active", ("mapmaker - Ten roads remembered [ACTIVE]", "Progress: 3/10 places")),
            ("journal completed", ("Wayfarer", "Kista Trailfinder", "2 lifetime claims")),
            ("bounty services", "Dossiers: ready at the Brownhaven Guild desk"),
        ))
        self.save_hunter_assets(assets, records)
        saved = {suffix: home.regular(self.journal_sidecar(suffix)).read_bytes() for suffix in ("journal", "kista")}
        self.drop(hero)
        self.login(hero)
        self.hunter_reads(hero, (("bounty dossier mansion-rats", "Template level: 1 | Maximum HP: 96"),))
        self.drop()
        self.stop(abrupt=True)
        self.start()
        for name in SUBJECTS:
            self.login(name)
        self.hunter_reads(hero, (
            ("bounty services", "Dossiers: ready at the Brownhaven Guild desk"),
            ("bounty dossier mansion-rats", "Template level: 1 | Maximum HP: 96"),
            ("hjournal active", "Progress: 3/10 places"),
            ("hjournal completed", ("Wayfarer", "Kista Trailfinder", "2 lifetime claims")),
        ))
        self.save_hunter_assets(assets, records)
        self.check(stage.PERSISTENCE_CHECK,
                   all(home.regular(self.journal_sidecar(suffix)).read_bytes() == data for suffix, data in saved.items()) and
                   self.hunter_assets() == assets and self.hunter_records() == records)
        self.drop()
        self.stop()


def worker(config_path):
    stage.require_baseline()
    config = json.loads(home.regular(config_path).read_text())
    if (os.geteuid() != 0 or os.getpid() != 1 or
            any(home.namespaces()[name] == config["host_namespaces"][name] for name in ("net", "mnt", "pid"))):
        raise RuntimeError("Hunter-services replay requires fresh mount, network and PID namespaces")
    if (config.get("hunters") is not True or config.get("quest_journal") is not True or
            config.get("hunter_services") is not True or config.get("bonus_banners") is not True or
            config.get("staff_events") is not True or config.get("flag_atlas") is not True or
            config.get("predecessor_manifest") != stage.BASELINE or
            config.get("predecessor_chain") != stage.chain_identity()):
        raise RuntimeError("Hunter-services replay requires the verified Journal -> Bonus Banners -> Flag Atlas chain")
    subprocess.run(["mount", "--make-rprivate", "/"], check=True, timeout=5)
    isolation.loopback()
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise RuntimeError("Hunter-services replay requires loopback-only networking")
    replay = Replay(config, config_path.parent)
    binary = replay.rootfs / "bin/hollowdeep"
    try:
        if (set(config["world"]) != stage.HELP or home.digest(home.regular(binary)) != config["binary"] or
                any(home.digest(home.regular(replay.rootfs / name)) != sha for name, sha in config["world"].items())):
            raise RuntimeError("Hunter-services replay files differ from the candidate")
        replay.run_voidrealm(True, True, True, True, True)
        replay.run_bounties()
        replay.run_hunter_gate_denials()
        old = config_path.parent / "rollback-engine"
        if home.digest(home.regular(old)) != config["previous"]:
            raise RuntimeError("Wrong Flag Atlas rollback binary")
        replay.run_outfitter(binary, old)
        replay.check("native bounty store failures and corruption", True)
        replay.check("regional bounty command and rotation boundaries", True)
        replay.run_journal()
        replay.run_hunter_services()
        if (home.digest(home.regular(binary)) != config["binary"] or
                len(replay.checks) != len(stage.CHECKS) or set(replay.checks) != stage.CHECKS):
            raise RuntimeError("Hunter-services binary or required check inventory differs")
        (replay.output / "replay.json").write_text(json.dumps({
            "status": "passed", "manifest": config["manifest"], "binary": config["binary"],
            "checks": replay.checks,
        }, indent=2) + "\n")
    finally:
        for client in replay.clients.values():
            client.close()
        isolation.stop(replay.process)


def preflight(candidate):
    # Run every reviewed Journal, bounty, native-store, ward and sheet harness
    # against this exact candidate. The bounty harness includes 9/10-rank and
    # template-allocation failures that the command replay complements.
    journal.preflight(candidate)
    if home.regular(candidate / stage.GUIDE).read_bytes() != home.regular(HERE.parent / "engine/extensions/help.249").read_bytes():
        raise RuntimeError("Hunter-services help differs from the reviewed candidate")


def prepare_rollback(output, manifest, rollback_binary=None):
    predecessor_binary = rollback_binary or Path("/srv/hollowdeep/world") / stage.BINARY
    data = home.regular(predecessor_binary).read_bytes()
    if stage.party.support.digest(data) != manifest["baseline"][stage.BINARY]:
        raise RuntimeError("The rollback binary differs from the approved Flag Atlas predecessor")
    old = output / "rollback-engine"
    if old.exists() or old.is_symlink():
        raise RuntimeError("The private rollback copy must not already exist")
    old.write_bytes(data)
    old.chmod(0o755)
    return old


def run(candidate, output, rollback_binary=None):
    stage.require_baseline()
    if os.geteuid() != 0 or any(candidate == root or root in candidate.parents for root in isolation.FORBIDDEN_ROOTS):
        raise RuntimeError("Use the isolated staged candidate on the native build host")
    os.umask(0o077)
    raw = home.regular(candidate / "manifest.json")
    manifest = json.loads(raw.read_text())
    stage.verify_candidate(candidate, manifest)
    output = isolation.safe_output(output, candidate)
    output.mkdir(mode=0o700)
    preflight(candidate)
    home.FIXTURE = journal.bounty.FIXTURE
    adapter = SimpleNamespace(party=stage.party, BINARY=stage.BINARY)
    defines = ("HD_OCEANCREST_REPLAY", "HD_VOID_REALM_REPLAY", "HD_VOID2_REPLAY", "HD_VOIDWARDS_REPLAY")
    fixture = home.build_fixture(candidate, output, adapter, defines)
    home.prepare_rootfs(candidate, fixture, output, adapter, sorted(stage.HELP))
    prepare_rollback(output, manifest, rollback_binary)
    config = output / "replay-config.json"
    config.write_text(json.dumps({
        **{flag: manifest[flag] for flag in (*stage.JOURNAL_FEATURES, *stage.BONUS_FEATURES,
                                           *stage.FLAG_FEATURES, "hunter_services")},
        "predecessor_manifest": manifest["predecessor_manifest"],
        "predecessor_chain": manifest["predecessor_chain"], "previous": manifest["baseline"][stage.BINARY],
        "host_namespaces": home.namespaces(), "binary": manifest["candidate"][stage.BINARY],
        "world": manifest["replay_world"], "manifest": home.digest(raw),
    }) + "\n")
    with (output / "replay.log").open("wb") as log:
        process = subprocess.Popen([
            "unshare", "--mount", "--net", "--pid", "--fork", "--kill-child=KILL", "--mount-proc",
            sys.executable, "-B", str(Path(__file__).resolve()), "--worker", str(config),
        ], stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            if process.wait(timeout=900):
                raise RuntimeError(f"Review {output / 'replay.log'} for the failed hunter-services scenario")
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=5)
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path, nargs="?")
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--worker", type=Path)
    parser.add_argument("--rollback-binary", type=Path,
                        help="Reviewed Flag Atlas predecessor binary; must match the candidate baseline hash")
    args = parser.parse_args()
    if args.worker:
        worker(args.worker)
    elif args.candidate and args.output:
        run(args.candidate.resolve(strict=True), args.output,
            args.rollback_binary.resolve(strict=True) if args.rollback_binary else None)
    else:
        parser.error("Supply the candidate and a fresh replay directory")
