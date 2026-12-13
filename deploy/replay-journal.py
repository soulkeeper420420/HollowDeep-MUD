#!/usr/bin/env python3
"""Replay the exact Quest Journal candidate and every regional release gate."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import signal
import socket
import stat
import subprocess
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


bounty = load("journal_previous_replay", "replay-bounties.py")
stage = load("journal_stage", "stage-journal.py")
home, isolation = bounty.home, bounty.isolation
HUNTERS_CHECK = "quest journal, town boards, charter and weekly trophy"
PERSONAL_CHECK = "personal journal commands and native help"
OBJECTIVES_CHECK = "journal objectives hints and completion history"
PERSISTENCE_CHECK = "journal preserves authoritative state through reconnect and restart"
KISTA_RECOVERED = b"HOLLOWDEEP 1 1 0 1\n8946\n"
CHRONICLE_CORRUPT = b"HOLLOWDEEP 1 16 0 0\n"
KISTA_CORRUPT = b"HOLLOWDEEP 1 1 1 0\n"


def wrapped_expectation(expected):
    """Allow whitespace wrapping between the same literal expected words."""
    if isinstance(expected, re.Pattern):
        return expected
    if isinstance(expected, str) and expected.split():
        return re.compile(r"\s+".join(re.escape(word) for word in expected.split()))
    if isinstance(expected, tuple) and expected:
        return tuple(wrapped_expectation(item) for item in expected)
    raise ValueError("A journal expectation must contain text, a regex, or a nonempty tuple")


def wrapped_command(client, line, expected, **options):
    expected = wrapped_expectation(expected)

    def members(value):
        if isinstance(value, tuple):
            for item in value:
                yield from members(item)
        else:
            yield value

    patterns = tuple(members(expected))
    # The native client accepts one regex, but tuple entries use literal
    # substring checks. Read through the command's real prompt once, then
    # retain the tuple's all-of requirement over the complete response.
    response = client.command(line, patterns[-1], **options)
    if any(pattern.search(response) is None for pattern in patterns):
        raise RuntimeError("Journal response is missing exact expected words: " + line)
    return response


def journal_text(response):
    """Keep raw postconditions insensitive only to terminal whitespace."""
    return " ".join(response.split())


class Replay(bounty.Replay):
    def __init__(self, config, output):
        super().__init__(config, output)
        # The reviewed predecessor extends run_bounties with charter/trophy
        # checks. Keep them active in this worker as well as the old runner.
        self.hunters = config.get("hunters") is True

    def check(self, name, condition):
        if name not in stage.CHECKS or name in self.checks:
            raise RuntimeError("Unexpected or duplicate journal replay check: " + name)
        super().check(name, condition)

    def journal_files(self):
        """Fingerprint saved inputs and directory entries, never access times."""
        result = {}
        data = self.rootfs / "hollowdeep-data"
        if data.is_symlink() or not data.is_dir():
            raise RuntimeError("The synthetic journal directory is unavailable")
        for path in sorted(data.rglob("*")):
            key = str(path.relative_to(self.rootfs))
            if path.is_symlink():
                raise RuntimeError("Unexpected symlink in the synthetic journal directory")
            result[key] = "directory" if path.is_dir() else home.digest(home.regular(path))
        for name in home.CHARACTERS:
            result["player/" + name] = self.record_hash(name)
        return result

    def journal_reads(self, name, cases):
        before = self.journal_files()
        responses = {}
        for line, expected in cases:
            responses[line] = wrapped_command(
                self.clients[name], line, expected, paginate=line.startswith("help "), empty_page_eof=True)
        if self.journal_files() != before:
            raise RuntimeError("A read-only journal command changed authoritative saved files")
        return responses

    def journal_sidecar(self, suffix):
        if suffix not in ("journal", "kista"):
            raise RuntimeError("Unknown synthetic journal sidecar")
        return self.rootfs / "hollowdeep-data" / (home.GUEST.lower() + "." + suffix)

    def write_journal_fixture(self, suffix, data):
        """Only replace a fixed synthetic hero's existing, stopped sidecar.

        The world deliberately contains only the board rooms. A recovered
        Kista record exercises the journal's existing recovery format without
        fabricating a new route or exposing a production mutation command.
        Corrupt bytes exercise honest partial errors and are then restored.
        """
        target = self.journal_sidecar(suffix)
        if not isinstance(data, bytes) or not 1 <= len(data) <= 4096:
            raise RuntimeError("Synthetic journal payload is outside its fixed bound")
        root = self.rootfs.resolve(strict=True)
        if self.rootfs.is_symlink() or root != self.rootfs or any(
                root == forbidden or forbidden in root.parents for forbidden in isolation.FORBIDDEN_ROOTS):
            raise RuntimeError("Journal fixtures require a private synthetic root")
        marker = home.regular(root / ".home-ownership-replay")
        metadata = marker.stat()
        if (marker.read_bytes() != home.SIGNATURE or metadata.st_uid != 0 or
                metadata.st_nlink != 1 or stat.S_IMODE(metadata.st_mode) != 0o444):
            raise RuntimeError("Journal fixture lacks its protected synthetic-world marker")
        with self.mutation_window():
            directory = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                info = os.fstat(directory)
                if info.st_uid != 65534 or info.st_gid != 65534 or stat.S_IMODE(info.st_mode) != 0o700:
                    raise RuntimeError("Journal fixture directory is not owned by the synthetic server")
                descriptor = os.open(target.name, os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                                     dir_fd=directory)
                try:
                    info = os.fstat(descriptor)
                    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 65534 or
                            info.st_gid != 65534 or info.st_nlink != 1 or
                            stat.S_IMODE(info.st_mode) != 0o600):
                        raise RuntimeError("Journal fixture is not an owned synthetic regular sidecar")
                    os.ftruncate(descriptor, 0)
                    with os.fdopen(descriptor, "wb") as stream:
                        descriptor = -1
                        stream.write(data)
                        stream.flush()
                        os.fsync(stream.fileno())
                finally:
                    if descriptor >= 0:
                        os.close(descriptor)
                os.fsync(directory)
            finally:
                os.close(directory)

    def journal_assets(self, name):
        saved = self.snapshot(name)
        return {**{key: saved[key] for key in (
            "gold", "experience", "class", "level", "home", "roster", "quests", "spells", "receipts")},
                "objects": home.object_index(saved)}

    def run_journal(self):
        hero, other, low = home.GUEST, home.STRANGER, "Homelow"
        if any((self.rootfs / "hollowdeep-data" / (name.lower() + "." + suffix)).exists()
               for name in (hero, other, low) for suffix in ("journal", "kista")):
            raise RuntimeError("Journal replay must begin with absent personal Chronicle records")
        self.start()
        for name in (hero, other, low):
            self.login(name)
        assets = self.journal_assets(hero)
        initial = self.journal_reads(hero, (
            ("help search journal", ("journal", "hjournal")),
            ("help journal", ("JOURNAL  (alias: hjournal)", "Chronicle", "remaining sections stay visible")),
            ("help hjournal", "JOURNAL  (alias: hjournal)"),
            ("hcommands", "Quest journal: journal | journal available | journal completed"),
            ("hcommands mobile", "Quest journal: journal | journal hint <id>"),
            ("journal", (f"QUEST JOURNAL / {hero} / active", "No active Chronicles.", "No active bounty.")),
            ("hjournal active", (f"QUEST JOURNAL / {hero} / active", "No active Kista Expedition.")),
            ("journal available", ("first-steps", "mapmaker", "apprentice", "veteran", "kista-pennant")),
            ("journal info first-steps", ("[AVAILABLE]", "Progress: 0/3 places; level 15/1.")),
            ("journal hint first-steps", "each real room counts once"),
            ("journal info kista-pennant", ("[AVAILABLE]", "Accept at Kista Stables or the trailhead.")),
            ("journal hint kista-pennant", "the trailhead is down from Kista Stables"),
            ("journal completed", ("No completed Chronicles.", "No completed Kista Expedition.", "2 lifetime claims")),
            ("journal bounty", ("REGIONAL BOUNTY BOARDS", "WEEKLY ELITE HUNT")),
            ("journal help", "QUEST JOURNAL (alias: hjournal)"),
        ))
        if any("Hint:" in initial[line] for line in ("journal available", "journal info first-steps",
                                                      "journal info kista-pennant")):
            raise RuntimeError("Journal hints must remain optional")
        self.journal_reads(hero, tuple(
            ("journal info " + row[0], "ID: " + row[0]) for row in bounty.CONTRACTS) + (
            ("journal hint mansion-rats", ("ID: mansion-rats", "Hunting hint:")),
            ("journal info not-a-contract", "Unknown contract ID"),
        ))
        invalid = ("journal accept first-steps", "journal claim first-steps", "journal survey",
                   "journal bounty claim", "journal completed " + other, "journal active " + other,
                   "journal info first-steps " + other, "hjournal bounty " + other,
                   "journal info", "journal info first-steps-extra-extra-extra", "journal nonsense")
        rejected = self.journal_reads(hero, tuple((line, "QUEST JOURNAL (alias: hjournal)") for line in invalid))
        if any("CHRONICLES" in journal_text(response) or "BOUNTY HISTORY" in journal_text(response) or
               "Bounty claimed" in journal_text(response)
               for response in rejected.values()):
            raise RuntimeError("A malformed journal request reached a personal or mutating operation")
        self.journal_reads(low, (("journal hint veteran", ("level 4/5", "1 levels", "hclass trainer")),))
        self.check(PERSONAL_CHECK, True)

        # These are ordinary authoritative quest actions in three real board
        # rooms. The journal itself never creates or advances their state.
        self.command(hero, "hquest accept first-steps", "Accepted: Beyond the threshold.")
        self.command(hero, "hquest survey", "Unique places: 1.")
        self.command(hero, "hquest survey", "This place is already in your chronicle.")
        self.command(hero, "hquest claim first-steps", "Not complete: 1/3 places")
        self.journal_reads(hero, (("journal active", ("[ACTIVE]", "Progress: 1/3 places", "2 places")),))
        self.bounty_move(hero, "east", "bounty board")
        self.command(hero, "hquest survey", "Unique places: 2.")
        self.bounty_move(hero, "west", "bounty board")
        self.bounty_move(hero, "south", "bounty board")
        self.command(hero, "hquest survey", "Unique places: 3.")
        self.journal_reads(hero, (
            ("journal active", ("[READY TO CLAIM]", "Next: hquest claim first-steps.")),
            ("journal hint first-steps", "A Chronicle badge can be claimed from your current room."),
        ))
        self.command(hero, "hquest claim first-steps", "You earned the Wayfarer badge!")
        self.command(hero, "hquest claim first-steps", "You already earned that badge.")
        self.command(hero, "hquest accept mapmaker", "Accepted: Ten roads remembered.")
        self.command(hero, "hquest accept kista-pennant", "Accepted: Kista Expedition.")
        progress = self.journal_reads(hero, (
            ("journal active", ("mapmaker - Ten roads remembered [ACTIVE]", "Progress: 3/10 places",
                                "kista-pennant - Kista Expedition [ACTIVE]")),
            ("journal hint kista-pennant", "the ridge and stream routes reach the lookout"),
            ("journal completed", ("first-steps - Beyond the threshold [COMPLETED]", "Wayfarer", "2 lifetime claims")),
        ))
        if ("first-steps -" in journal_text(progress["journal active"]) or
                re.search(r"\b\d{4}-\d{2}-\d{2}\b", journal_text(progress["journal completed"]).split("BOUNTY HISTORY", 1)[0])):
            raise RuntimeError("Completed Chronicle appeared active or acquired an invented completion date")
        personal = self.journal_reads(other, (
            ("journal active", (f"QUEST JOURNAL / {other} / active", "No active Chronicles.", "No active Kista Expedition.")),
            ("journal completed", ("No completed Chronicles.", "No completed Kista Expedition.", "1 lifetime claims")),
        ))
        if "Wayfarer" in personal["journal completed"]:
            raise RuntimeError("Journal exposed another character's earned badge")
        self.command(hero, "save", "Player saved.")
        saved = {suffix: home.regular(self.journal_sidecar(suffix)).read_bytes() for suffix in ("journal", "kista")}
        bounty_before = self.bounty_state(hero)
        self.drop(hero)
        self.login(hero)
        self.journal_reads(hero, (("journal active", ("Progress: 3/10 places", "recover the missing pennant")),))
        self.drop()
        self.stop(abrupt=True)
        self.start()
        self.login(hero)
        self.journal_reads(hero, (
            ("journal active", ("Progress: 3/10 places", "recover the missing pennant")),
            ("journal completed", ("Wayfarer", "2 lifetime claims")),
        ))
        if (any(home.regular(self.journal_sidecar(suffix)).read_bytes() != data for suffix, data in saved.items()) or
                self.bounty_state(hero) != bounty_before):
            raise RuntimeError("Authoritative quest or bounty progress changed across reconnect and restart")
        self.drop()
        self.stop()

        self.write_journal_fixture("kista", KISTA_RECOVERED)
        self.start()
        self.login(hero)
        self.journal_reads(hero, (
            ("journal active", ("kista-pennant - Kista Expedition [READY TO CLAIM]", "Return to Kista Stables.")),
            ("journal hint kista-pennant", "return to the trailhead, then go up to Kista Stables"),
        ))
        self.command(hero, "hquest claim kista-pennant", "You return the pennant and earn the Kista Trailfinder badge!")
        self.command(hero, "hquest claim kista-pennant", "Kista Expedition complete.")
        completed = self.journal_reads(hero, (
            ("journal completed", ("first-steps - Beyond the threshold [COMPLETED]",
                                   "kista-pennant - Kista Expedition [COMPLETED]", "2 lifetime claims")),
            ("journal info kista-pennant", "The badge is already yours."),
            ("journal available", ("apprentice -", "veteran -")),
        ))
        if ("kista-pennant -" in journal_text(completed["journal available"]) or
                "first-steps -" in journal_text(completed["journal available"]) or
                "mapmaker -" in journal_text(completed["journal available"])):
            raise RuntimeError("Accepted work was offered as unaccepted journal work")
        self.check(OBJECTIVES_CHECK, True)
        saved = {suffix: home.regular(self.journal_sidecar(suffix)).read_bytes() for suffix in ("journal", "kista")}
        self.drop()
        self.stop()

        # A bad section must be visible as unavailable, must never be repaired
        # by a read, and must not conceal the other valid personal sections.
        for suffix, corrupt, expected, absent in (
            ("journal", CHRONICLE_CORRUPT,
             ("Chronicle progress could not be read.", "kista-pennant - Kista Expedition [COMPLETED]", "2 lifetime claims"),
             "No completed Chronicles."),
            ("kista", KISTA_CORRUPT,
             ("Kista Expedition progress could not be read.", "first-steps - Beyond the threshold [COMPLETED]", "2 lifetime claims"),
             "No completed Kista Expedition."),
        ):
            self.write_journal_fixture(suffix, corrupt)
            self.start()
            self.login(hero)
            response = self.journal_reads(hero, (("journal completed", expected),))["journal completed"]
            if absent in journal_text(response) or home.regular(self.journal_sidecar(suffix)).read_bytes() != corrupt:
                raise RuntimeError("Journal concealed or repaired malformed authoritative state")
            self.drop()
            self.stop()
            self.write_journal_fixture(suffix, saved[suffix])
        self.start()
        self.login(hero)
        self.login(other)
        self.journal_reads(hero, (
            ("hjournal", ("mapmaker - Ten roads remembered [ACTIVE]", "Progress: 3/10 places", "No active Kista Expedition.")),
            ("hjournal completed", ("Wayfarer", "Kista Trailfinder", "2 lifetime claims")),
        ))
        self.journal_reads(other, (("journal completed", ("No completed Chronicles.", "No completed Kista Expedition.", "1 lifetime claims")),))
        self.check(PERSISTENCE_CHECK,
                   all(home.regular(self.journal_sidecar(suffix)).read_bytes() == data for suffix, data in saved.items()) and
                   self.bounty_state(hero) == bounty_before and self.journal_assets(hero) == assets)
        self.drop()
        self.stop()


def worker(config_path):
    config = json.loads(home.regular(config_path).read_text())
    if (os.geteuid() != 0 or os.getpid() != 1 or
            any(home.namespaces()[name] == config["host_namespaces"][name] for name in ("net", "mnt", "pid"))):
        raise RuntimeError("Journal replay requires fresh mount, network and PID namespaces")
    if config.get("hunters") is not True:
        raise RuntimeError("Journal replay requires the reviewed hunter predecessor gates")
    subprocess.run(["mount", "--make-rprivate", "/"], check=True, timeout=5)
    isolation.loopback()
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise RuntimeError("Journal replay requires loopback-only networking")
    replay = Replay(config, config_path.parent)
    binary = replay.rootfs / "bin/hollowdeep"
    try:
        if (set(config["world"]) != stage.HELP or home.digest(home.regular(binary)) != config["binary"] or
                any(home.digest(home.regular(replay.rootfs / name)) != sha for name, sha in config["world"].items())):
            raise RuntimeError("Journal replay files differ from the candidate")
        replay.run_voidrealm(True, True, True, True, True)
        replay.run_bounties()
        old = config_path.parent / "rollback-engine"
        if home.digest(home.regular(old)) != config["previous"]:
            raise RuntimeError("Wrong rollback binary")
        replay.run_outfitter(binary, old)
        replay.check("native bounty store failures and corruption", True)
        replay.check("regional bounty command and rotation boundaries", True)
        replay.run_journal()
        if (home.digest(home.regular(binary)) != config["binary"] or
                len(replay.checks) != len(stage.CHECKS) or set(replay.checks) != stage.CHECKS):
            raise RuntimeError("Journal binary or required check inventory differs")
        (replay.output / "replay.json").write_text(json.dumps({
            "status": "passed", "manifest": config["manifest"], "binary": config["binary"],
            "checks": replay.checks,
        }, indent=2) + "\n")
    finally:
        for client in replay.clients.values():
            client.close()
        isolation.stop(replay.process)


def preflight(candidate):
    # The live hollowdeep.c intentionally retains private progression hooks.
    # Compare the appended journal and unchanged current bounty inputs only.
    for name in (stage.INCLUDE, *bounty.stage.NEW):
        if home.regular(candidate / "src_3.00" / name).read_bytes() != home.regular(
                HERE.parent / "engine/extensions" / name).read_bytes():
            raise RuntimeError("Journal or bounty test source differs from the built candidate")
    for script, arguments in (
        (HERE.parent / "engine/tests/test_journal.py", ["--source", str(candidate / "src_3.00"), "--m32"]),
        (HERE.parent / "engine/tests/test_bounty.py", ["--source", str(candidate / "src_3.00"), "--m32"]),
        (HERE.parent / "engine/tests/test_bounty_store.py", ["--source", str(candidate / "src_3.00")]),
        (HERE / "test-voidwards.py", [str(candidate), "--mirror5"]),
        (HERE / "test-sheet.py", [str(candidate)]),
    ):
        subprocess.run([sys.executable, "-B", str(script), *arguments], check=True, timeout=90)


def run(candidate, output, rollback_binary=None):
    if os.geteuid() != 0 or any(candidate == root or root in candidate.parents for root in isolation.FORBIDDEN_ROOTS):
        raise RuntimeError("Use the isolated staged candidate on the native build host")
    os.umask(0o077)
    raw = home.regular(candidate / "manifest.json")
    manifest = json.loads(raw.read_text())
    if (manifest.get("quest_journal") is not True or manifest.get("bounties") is not True or
            manifest.get("hunters") is not True or
            set(manifest["candidate"]) != stage.TARGETS or
            any(home.digest(home.regular(candidate / name)) != sha for name, sha in manifest["candidate"].items()) or
            stage.sources.source_hashes(stage.sources.snapshot_source(candidate)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("The journal candidate differs from its manifest")
    output = isolation.safe_output(output, candidate)
    output.mkdir(mode=0o700)
    preflight(candidate)
    home.FIXTURE = bounty.FIXTURE
    adapter = SimpleNamespace(party=stage.party, BINARY=stage.BINARY)
    defines = ("HD_OCEANCREST_REPLAY", "HD_VOID_REALM_REPLAY", "HD_VOID2_REPLAY", "HD_VOIDWARDS_REPLAY")
    fixture = home.build_fixture(candidate, output, adapter, defines)
    home.prepare_rootfs(candidate, fixture, output, adapter, sorted(stage.HELP))
    old = output / "rollback-engine"
    predecessor_binary = rollback_binary or Path("/srv/hollowdeep/world") / stage.BINARY
    old.write_bytes(home.regular(predecessor_binary).read_bytes())
    old.chmod(0o755)
    if home.digest(old) != manifest["baseline"][stage.BINARY]:
        raise RuntimeError("The rollback binary differs from the reviewed hunter predecessor")
    config = output / "replay-config.json"
    config.write_text(json.dumps({
        "hunters": manifest.get("hunters") is True,
        "previous": manifest["baseline"][stage.BINARY], "host_namespaces": home.namespaces(),
        "binary": manifest["candidate"][stage.BINARY],
        "world": {name: manifest["candidate"][name] for name in stage.HELP},
        "manifest": home.digest(raw),
    }) + "\n")
    with (output / "replay.log").open("wb") as log:
        process = subprocess.Popen([
            "unshare", "--mount", "--net", "--pid", "--fork", "--kill-child=KILL", "--mount-proc",
            sys.executable, "-B", str(Path(__file__).resolve()), "--worker", str(config),
        ], stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            if process.wait(timeout=900):
                raise RuntimeError(f"Review {output / 'replay.log'} for the failed journal scenario")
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
                        help="Reviewed predecessor binary; must match the candidate baseline hash")
    args = parser.parse_args()
    if args.worker:
        worker(args.worker)
    elif args.candidate and args.output:
        run(args.candidate.resolve(strict=True), args.output,
            args.rollback_binary.resolve(strict=True) if args.rollback_binary else None)
    else:
        parser.error("Supply the candidate and a fresh replay directory")
