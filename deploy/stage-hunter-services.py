#!/usr/bin/env python3
"""Stage Guild services over the exact Journal -> Bonus Banners -> Flag Atlas chain."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("hunter_services_predecessor", ROOT / "deploy/stage-journal.py")
previous = importlib.util.module_from_spec(spec)
spec.loader.exec_module(previous)
party, sources, BINARY = previous.party, previous.sources, previous.BINARY

# Each release was separately activated and verified by the release operator.
# Successor manifests are narrow: they do not claim all inherited features or
# help. Preserve all three original proofs and derive only their verified union.
JOURNAL_MANIFEST = "74402875707ae0b121d2178581201a31c9845ae5d4896602bab1c7d978530e95"
BONUS_MANIFEST = "680aa83bb5d7b642cfe6443364934a04406841c9b183f009b191804b3104aee9"
BASELINE = "c49f41d1543894dbb9b1f876fd386565c365013efbdbfe241cbaf3ce2b10de2c"
JOURNAL_BINARY = "d2a615ac94a95bd6070e53a8753174009864b8a0648ca49c516f0310a3dcef53"
BONUS_BINARY = "83e81c67dfe72090f15e74268b337c9a53fad53d704f7750badbad65f96af79d"
BASELINE_BINARY = "0226c97e1f76c74c5909fcbde7c9fb72910067c190bd6214b9f4f11d1882ccdf"
BONUS_SOURCES = frozenset("src_3.00/" + name for name in (
    "hollowdeep_bonus.c", "hollowdeep_bonus.h", "update.c", "hollowdeep_help.c", "global.c"))
BONUS_HELP = frozenset({"help/help.94", "help/help.95"})
BONUS_TARGETS = BONUS_SOURCES | BONUS_HELP | {BINARY}
FLAG_SOURCES = frozenset("src_3.00/" + name for name in (
    "command7.c", "global.c", "hollowdeep_bonus.c", "hollowdeep_help.c"))
FLAG_HELP = BONUS_HELP
FLAG_TARGETS = FLAG_SOURCES | FLAG_HELP | {BINARY}
JOURNAL_FEATURES = ("voidrealm", "staff_titles", "void2", "voidwards", "mirror5", "sheet",
                    "regional", "bounties", "hunters", "quest_journal")
BONUS_FEATURES = ("staff_events", "bonus_banners")
FLAG_FEATURES = ("staff_events", "flag_atlas")
PROVENANCE = {"quest_journal": "predecessors/quest-journal.json",
              "bonus_banners": "predecessors/bonus-banners.json",
              "flag_atlas": "predecessors/flag-atlas.json"}
SOURCE = "hollowdeep_bounty.c"
GUIDE = "help/help.249"
HELP = frozenset(previous.HELP) | BONUS_HELP
TARGETS = {BINARY, "src_3.00/" + SOURCE, GUIDE}
DISCOVERY_CHECK = "hunter service discovery and earned rank gates"
DOSSIER_CHECK = "hunter dossiers at all three desks and remote denial"
PERSISTENCE_CHECK = "hunter reads preserve bounty, journal and player assets through restart"
CHECKS = previous.CHECKS | {DISCOVERY_CHECK, DOSSIER_CHECK, PERSISTENCE_CHECK}


def require_baseline():
    if any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)
           for value in (JOURNAL_MANIFEST, BONUS_MANIFEST, BASELINE,
                         JOURNAL_BINARY, BONUS_BINARY, BASELINE_BINARY)):
        raise RuntimeError("Hunter services are unpinned: review the exact Journal, Bonus Banners and Flag Atlas chain first")


def chain_identity():
    return {"quest_journal": JOURNAL_MANIFEST, "bonus_banners": BONUS_MANIFEST, "flag_atlas": BASELINE}


def hash_map(values, keys=None, *, nullable=False):
    return (isinstance(values, dict) and (keys is None or set(values) == set(keys)) and
            all(isinstance(name, str) and ((nullable and value is None) or
                (isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)))
                for name, value in values.items()))


def source_map(values):
    return (hash_map(values) and bool(values) and
            all(Path(name).parts == ("src_3.00", Path(name).name) and
                sources.source_name(Path(name).name) for name in values))


def verified_bindings(journal, bonus, flags):
    """Derive target bindings from three unchanged, independently pinned proofs."""
    try:
        journal_ok = (
            isinstance(journal, dict) and all(journal.get(flag) is True for flag in JOURNAL_FEATURES) and
            journal.get("rooms") == {} and hash_map(journal.get("candidate"), previous.TARGETS) and
            hash_map(journal.get("baseline"), previous.TARGETS, nullable=True) and
            {name for name, value in journal["baseline"].items() if value is None} ==
                {"src_3.00/" + previous.INCLUDE, "help/help.250"} and
            source_map(journal.get("candidate_source_inputs")) and
            journal["candidate"][BINARY] == JOURNAL_BINARY
        )
        bonus_ok = (
            isinstance(bonus, dict) and set(bonus) == {
                "baseline", "candidate", "candidate_source_inputs", "rooms", "staff_events", "bonus_banners"} and
            all(bonus.get(flag) is True for flag in BONUS_FEATURES) and bonus.get("rooms") == {} and
            hash_map(bonus.get("baseline"), BONUS_TARGETS) and
            hash_map(bonus.get("candidate"), BONUS_TARGETS) and source_map(bonus.get("candidate_source_inputs")) and
            bonus["baseline"][BINARY] == JOURNAL_BINARY and bonus["candidate"][BINARY] == BONUS_BINARY
        )
        if not journal_ok or not bonus_ok:
            raise RuntimeError("The reviewed Journal and narrow Bonus Banners predecessor proofs are required")
        old, current = journal["candidate_source_inputs"], bonus["candidate_source_inputs"]
        if (set(old) != set(current) or
                {name for name in old if old[name] != current[name]} != BONUS_SOURCES):
            raise RuntimeError("Bonus Banners must change exactly the five reviewed Journal source paths")
        if any(journal["candidate"][name] != old.get(name)
               for name in journal["candidate"] if name.startswith("src_3.00/") and name != BINARY):
            raise RuntimeError("Journal target bindings disagree with its full source inventory")
        if (any(bonus["baseline"][name] != old[name] or bonus["candidate"][name] != current[name]
                for name in BONUS_SOURCES) or
                any(bonus["baseline"][name] != journal["candidate"][name]
                    for name in BONUS_TARGETS & journal["candidate"].keys())):
            raise RuntimeError("Bonus Banners baseline or source targets do not follow the reviewed Journal")
        # Help 94/95 were outside the Journal's narrow target list. Their
        # bindings come from the independently reviewed, exact Bonus manifest.
        # The complete successor source inventory also binds unchanged inputs
        # such as bounty.c, which neither narrow release needed to activate.
        targets = {**journal["candidate"], **current, **bonus["candidate"]}
        flags_ok = (
            isinstance(flags, dict) and set(flags) == {
                "baseline", "candidate", "candidate_source_inputs", "rooms", "staff_events", "flag_atlas"} and
            all(flags.get(flag) is True for flag in FLAG_FEATURES) and flags.get("rooms") == {} and
            hash_map(flags.get("baseline"), FLAG_TARGETS) and
            hash_map(flags.get("candidate"), FLAG_TARGETS) and source_map(flags.get("candidate_source_inputs")) and
            flags["baseline"][BINARY] == BONUS_BINARY and flags["candidate"][BINARY] == BASELINE_BINARY
        )
        if not flags_ok:
            raise RuntimeError("The reviewed narrow Flag Atlas predecessor proof is required")
        latest = flags["candidate_source_inputs"]
        if (set(current) != set(latest) or
                {name for name in current if current[name] != latest[name]} != FLAG_SOURCES):
            raise RuntimeError("Flag Atlas must change exactly the four reviewed Bonus Banners source paths")
        if (any(flags["baseline"][name] != targets.get(name) for name in FLAG_TARGETS) or
                any(flags["candidate"][name] != latest[name] for name in FLAG_SOURCES)):
            raise RuntimeError("Flag Atlas baseline or source targets do not follow the reviewed Bonus Banners")
        targets = {**targets, **latest, **flags["candidate"]}
        return {
            "candidate": targets, "candidate_source_inputs": dict(latest),
            "replay_world": {name: targets[name] for name in HELP},
            "features": {**{name: journal[name] for name in JOURNAL_FEATURES},
                         **{name: bonus[name] for name in BONUS_FEATURES},
                         **{name: flags[name] for name in FLAG_FEATURES}},
        }
    except (KeyError, TypeError, AttributeError) as error:
        raise RuntimeError("Incomplete Journal -> Bonus Banners -> Flag Atlas predecessor bindings") from error


class VerifiedPredecessor:
    """Recheck original manifest bytes whenever their derived bindings are used."""
    def __init__(self, journal_raw, bonus_raw, flags_raw):
        self.journal_raw, self.bonus_raw, self.flags_raw = journal_raw, bonus_raw, flags_raw
        self.bindings()

    def bindings(self):
        require_baseline()
        if (party.support.digest(self.journal_raw) != JOURNAL_MANIFEST or
                party.support.digest(self.bonus_raw) != BONUS_MANIFEST or
                party.support.digest(self.flags_raw) != BASELINE):
            raise RuntimeError("Supply all three exact reviewed Journal, Bonus Banners and Flag Atlas manifests")
        try:
            return verified_bindings(json.loads(self.journal_raw), json.loads(self.bonus_raw), json.loads(self.flags_raw))
        except (ValueError, UnicodeError) as error:
            raise RuntimeError("The exact predecessor manifests are not valid JSON") from error


def load_predecessor(flags_path, journal_path=None, bonus_path=None):
    require_baseline()
    if journal_path is None or bonus_path is None:
        raise RuntimeError("Supply all three exact reviewed manifests with --journal-manifest and --bonus-manifest")
    return VerifiedPredecessor(party.support.regular(journal_path), party.support.regular(bonus_path),
                               party.support.regular(flags_path))


def predecessor_bindings(predecessor):
    if not isinstance(predecessor, VerifiedPredecessor):
        raise RuntimeError("The verified three-manifest predecessor chain is required")
    return predecessor.bindings()


def verify_world(world, predecessor):
    require_baseline()
    bindings = predecessor_bindings(predecessor)
    snapshot = sources.snapshot_source(world)
    if (sources.source_hashes(snapshot) != bindings["candidate_source_inputs"] or
            any(party.hash_at(world, name) != value for name, value in bindings["candidate"].items())):
        raise RuntimeError("Live files differ from the verified Journal -> Bonus Banners -> Flag Atlas chain")
    previous.previous.verify_catalog(world)
    return snapshot


def transform(snapshot):
    if SOURCE not in snapshot:
        raise RuntimeError("The predecessor bounty runtime is missing")
    if b"show_guild_services(" in snapshot[SOURCE] or b"show_guild_dossier(" in snapshot[SOURCE]:
        raise RuntimeError("Hunter services are already present in the native source")
    replacement = party.support.regular(ROOT / "engine/extensions" / SOURCE)
    if b"show_guild_services(" not in replacement or b"show_guild_dossier(" not in replacement:
        raise RuntimeError("The reviewed Guild service runtime is unavailable")
    # Every other public and private native source file remains byte-identical.
    snapshot[SOURCE] = replacement


def fingerprint(world):
    return {name: party.hash_at(world, name) for name in sorted(TARGETS)}


def replay_world(world):
    # Inherited help is copied for the complete isolated replay, but is not
    # added to the activation target set or rewritten in the live realm.
    return {name: party.hash_at(world, name) for name in sorted(HELP)}


def validate_binary(candidate, baseline):
    binary = party.support.regular(candidate)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in sources.FORBIDDEN_MARKERS) or
            party.symbols(candidate) != party.symbols(baseline)):
        raise RuntimeError("Unexpected hunter-services ELF32 executable or public symbols")


def verify_candidate(output, manifest):
    require_baseline()
    try:
        predecessor = load_predecessor(output / PROVENANCE["flag_atlas"], output / PROVENANCE["quest_journal"],
                                       output / PROVENANCE["bonus_banners"])
        bindings = predecessor.bindings()
        reviewed_source = party.support.digest(party.support.regular(ROOT / "engine/extensions" / SOURCE))
        reviewed_guide = party.support.digest(party.support.regular(ROOT / "engine/extensions/help.249"))
        metadata_ok = (
            manifest.get("hunter_services") is True and
            all(manifest.get(flag) is value for flag, value in bindings["features"].items()) and
            manifest.get("predecessor_manifest") == BASELINE and
            manifest.get("predecessor_chain") == chain_identity() and
            set(manifest["baseline"]) == TARGETS and set(manifest["candidate"]) == TARGETS and
            manifest["baseline"] == {name: bindings["candidate"][name] for name in TARGETS} and
            manifest["candidate"]["src_3.00/" + SOURCE] == reviewed_source and
            manifest["candidate"][GUIDE] == reviewed_guide and
            manifest["candidate_source_inputs"] == {
                **bindings["candidate_source_inputs"], "src_3.00/" + SOURCE: reviewed_source} and
            manifest["replay_world"] == {**bindings["replay_world"], GUIDE: reviewed_guide} and
            all(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)
                for group in ("baseline", "candidate", "replay_world") for value in manifest[group].values())
        )
        files_ok = (
            metadata_ok and fingerprint(output) == manifest["candidate"] and
            replay_world(output) == manifest["replay_world"] and
            sources.source_hashes(sources.snapshot_source(output)) == manifest["candidate_source_inputs"]
        )
    except (KeyError, TypeError, AttributeError, OSError, RuntimeError):
        files_ok = False
    if not files_ok:
        raise RuntimeError("The hunter-services candidate differs from its exact manifest")
    return predecessor


def stage(world, output, predecessor):
    require_baseline()
    if output.exists() or output.is_symlink() or world == output or world in output.parents:
        raise RuntimeError("Use a fresh private candidate directory outside the live world")
    snapshot = verify_world(world, predecessor)
    bindings = predecessor.bindings()
    before, inherited_help = fingerprint(world), replay_world(world)
    if any(value is None for value in (*before.values(), *inherited_help.values())):
        raise RuntimeError("A required Journal, Bonus Banners or Flag Atlas predecessor file is missing")
    transform(snapshot)
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    (output / "help").mkdir(mode=0o700)
    (output / "predecessors").mkdir(mode=0o700)
    for name, raw in (("quest_journal", predecessor.journal_raw), ("bonus_banners", predecessor.bonus_raw),
                      ("flag_atlas", predecessor.flags_raw)):
        (output / PROVENANCE[name]).write_bytes(raw)
        (output / PROVENANCE[name]).chmod(0o600)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    for name in HELP:
        origin = ROOT / "engine/extensions/help.249" if name == GUIDE else world / name
        (output / name).write_bytes(party.support.regular(origin))
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    validate_binary(output / BINARY, world / BINARY)
    verify_world(world, predecessor)
    if before != fingerprint(world) or inherited_help != replay_world(world):
        raise RuntimeError("Live inputs changed during hunter-services staging")
    manifest = {
        "predecessor_manifest": BASELINE, "predecessor_chain": chain_identity(),
        "baseline": before, "candidate": fingerprint(output),
        "candidate_source_inputs": sources.source_hashes(snapshot), "replay_world": replay_world(output),
        "rooms": {}, **bindings["features"], "hunter_services": True,
    }
    verify_candidate(output, manifest)
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print("PRIVATE HUNTER SERVICES CANDIDATE", party.support.digest(raw), flush=True)


def activate(output, receipt, helpers, predecessor):
    require_baseline()
    raw = party.support.regular(output / "manifest.json")
    manifest = json.loads(raw)
    verified = verify_candidate(output, manifest)
    bindings = predecessor_bindings(predecessor)
    if verified.bindings() != bindings:
        raise RuntimeError("The activation predecessor differs from the staged manifest chain")
    checksum = party.support.digest(raw)
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    if (replay.get("status") != "passed" or replay.get("manifest") != checksum or
            replay.get("binary") != manifest["candidate"][BINARY] or
            not isinstance(replay.get("checks"), list) or
            not all(isinstance(check, str) for check in replay["checks"]) or
            len(replay["checks"]) != len(CHECKS) or set(replay["checks"]) != CHECKS or
            manifest["baseline"][BINARY] != bindings["candidate"][BINARY]):
        raise RuntimeError("Hunter-services replay does not match the exact candidate")
    party.activate(output, checksum, helpers, targets=TARGETS,
                   baseline_binary=bindings["candidate"][BINARY], journal="hunter-services",
                   allow_existing_clans=True, verify_world=lambda world: verify_world(world, predecessor))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("flags_manifest", type=Path)
    parser.add_argument("--journal-manifest", type=Path, required=True,
                        help="Exact original Journal manifest")
    parser.add_argument("--bonus-manifest", type=Path, required=True,
                        help="Exact original Bonus Banners manifest; required alongside Journal and Flag Atlas")
    parser.add_argument("--apply", nargs=2, type=Path)
    args = parser.parse_args()
    try:
        predecessor = load_predecessor(args.flags_manifest, args.journal_manifest, args.bonus_manifest)
        if args.apply:
            activate(args.output.resolve(strict=True), args.apply[0].resolve(strict=True),
                     args.apply[1], predecessor)
        else:
            stage(args.world.resolve(strict=True), args.output.resolve(), predecessor)
    except RuntimeError as error:
        parser.error(str(error))
