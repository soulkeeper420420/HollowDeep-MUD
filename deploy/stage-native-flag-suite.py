#!/usr/bin/env python3
"""Stage all reviewed successor flags and targeted Mirror Images together.

This adapter is for the retained private Hunter + Item Marks candidate, not
the original portable distribution. It never edits or activates the live
world. Exact native source/help reconciliation and a separate replay are
required before installation.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EXT = ROOT / "engine/extensions"
# The merged Item Marks release changes no engine/extensions files after
# this reviewed commit. Read the actual original templates, not approximations.
BASE = "b5cb476662f59782a4af8ca1e051faac3106d8e8"
BINARY = "src_3.00/frp.new"
BOUNTY = "hollowdeep_bounty.c"
CATALOG = "hollowdeep_help.c"
SPELL = "help/spell.63"
GUIDES = {"help/help.95", "help/help.249"}
NEW_SOURCE = "hd_flags.h"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def previous(name):
    return subprocess.check_output(
        ["git", "-C", str(ROOT), "show", BASE + ":engine/extensions/" + name],
        timeout=10)


def catalogue(old=False):
    get = previous if old else lambda name: (EXT / name).read_bytes()
    raw = get("hd_flag_catalog.inc")
    def inline(raw, name, replacement):
        anchor = ('#include "' + name + '"').encode()
        if raw.count(anchor) != 1:
            raise RuntimeError("Unexpected flag catalogue include: " + name)
        return raw.replace(anchor, replacement, 1)
    # Historical private Atlas/Item Marks inlined both headers. Convert the
    # flag bank to a shared include; keep the per-copy item definitions exact.
    if old:
        raw = inline(raw, NEW_SOURCE, get(NEW_SOURCE))
    return inline(raw, "hd_item_flags.h", get("hd_item_flags.h"))


def checked_hook(module, name, raw):
    text = raw.decode("latin-1")
    stock, store = '#include "mstruct.h"', '#include "hd_player_store.h"'
    # The reviewed native flee source imports native types via the store.
    # Restore that original include after the stock-anchor transformation.
    normalized = name == "command7.c" and stock not in text
    if normalized:
        if text.count(store) != 1:
            raise RuntimeError("Unexpected private flee include boundary")
        text = text.replace(store, stock, 1)
    text = module.patch(name, text)
    if normalized:
        if text.count(stock) != 1:
            raise RuntimeError("Unexpected normalized flee include inventory")
        text = text.replace(stock, store, 1)
    return text.encode("latin-1")


def transform(snapshot):
    routes = load("suite_routes", ROOT / "engine/route_hooks.py")
    safe = load("suite_sanctuary", ROOT / "engine/sanctuary_hooks.py")
    mount = load("suite_mount", HERE / "mount-route-policy.py")
    mirror = load("suite_mirror", HERE / "mirror-target.py")
    if snapshot.get(BOUNTY) != previous(BOUNTY):
        raise RuntimeError("The Hunter Services source is not the reviewed predecessor")
    if NEW_SOURCE in snapshot:
        raise RuntimeError("Expected the reviewed native inlined flag bank")
    result = dict(snapshot)
    old = catalogue(old=True) + b"\n"
    raw = snapshot[CATALOG]
    start = raw.index(b"/* Native names use the constants from mtype.h.")
    end = raw.index(b"int dmcommands(creature *player, cmd *command)", start)
    if raw[start:end] != old:
        raise RuntimeError("Native staff catalogue differs from reviewed Item Marks")
    result[CATALOG] = raw[:start] + catalogue() + b"\n" + raw[end:]
    result[BOUNTY] = (EXT / BOUNTY).read_bytes()
    result[NEW_SOURCE] = (EXT / NEW_SOURCE).read_bytes()
    for name in routes.MODULES:
        result[name] = checked_hook(routes, name, result[name])
    for name in safe.MODULES:
        result[name] = checked_hook(safe, name, result[name])
    result = mirror.transform(result)
    result = mount.transform(result)
    # Existing home/breath safeguards must remain present, and the route
    # denial must occur before native travel precommit/Endurance changes.
    for name, function in (("command2.c", "move"), ("command6.c", "go")):
        body = re.findall(r"(?ms)^int " + function + r"\(.*?^\}", result[name].decode("latin-1"))
        if (len(body) != 1 or body[0].count("hd_route_checked(") != 1 or
                "hd79_breath_precommit(" not in body[0] or
                body[0].index("hd_route_checked(") > body[0].index("hd79_breath_precommit(")):
            raise RuntimeError("Native mounted travel checkpoint order changed: " + name)
    allowed = {BOUNTY, CATALOG, NEW_SOURCE, mount.STORE, *routes.MODULES, *safe.MODULES}
    if set(result) != set(snapshot) | {NEW_SOURCE} or {
            name for name in result if snapshot.get(name) != result[name]} != allowed:
        raise RuntimeError("Native flag suite modified unreviewed source paths")
    return result


def bindings(native, predecessor, manifest_pin, proof_pin, spell_help, spell_pin):
    support, sources = native.party.support, native.sources
    if not all(isinstance(pin, str) and re.fullmatch(r"[0-9a-f]{64}", pin)
               for pin in (manifest_pin, proof_pin, spell_pin)):
        raise RuntimeError("Supply the exact reviewed predecessor, stage-proof and spell-help hashes")
    for directory in (predecessor, predecessor / "src_3.00", predecessor / "help"):
        support.protected_dir(directory)
    raw = support.regular(predecessor / "manifest.json")
    proof_raw = support.regular(predecessor / "hunter-item-stage.json")
    spell = support.regular(spell_help)
    if (support.digest(raw), support.digest(proof_raw), support.digest(spell)) != (
            manifest_pin, proof_pin, spell_pin):
        raise RuntimeError("Reviewed predecessor or spell help checksum mismatch")
    manifest, proof = json.loads(raw), json.loads(proof_raw)
    snapshot = sources.snapshot_source(predecessor)
    binary = manifest["candidate"][BINARY]
    if (manifest.get("item_marks") is not True or manifest.get("rooms") != {} or
            proof.get("item_manifest") != manifest_pin or proof.get("candidate_binary") != binary or
            sources.source_hashes(snapshot) != manifest["candidate_source_inputs"] or
            native.party.hash_at(predecessor, BINARY) != binary or
            any(native.party.hash_at(predecessor, name) != value
                for name, value in manifest["candidate"].items())):
        raise RuntimeError("Native Item Marks predecessor differs from reviewed proof")
    world = proof["replay_world"]
    if (not isinstance(world, dict) or not GUIDES.issubset(world) or
            any(not re.fullmatch(r"help/help\.\d+", name) or
                not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value) or
                native.party.hash_at(predecessor, name) != value for name, value in world.items())):
        raise RuntimeError("Inherited Hunter/Item help inventory differs from proof")
    if native.party.hash_at(predecessor, SPELL) not in (None, spell_pin):
        raise RuntimeError("The predecessor's Mirror Images help differs")
    return manifest, dict(world), snapshot, spell


def validate_binary(native, candidate, predecessor):
    raw = native.party.support.regular(candidate)
    if (raw[:7] != b"\x7fELF\x01\x01\x01" or raw[18:20] != b"\x03\x00" or
            any(marker in raw for marker in native.expeditions.identify.homes.reader.FORBIDDEN_MARKERS) or
            native.party.symbols(candidate) != native.party.symbols(predecessor) | {"hd_mount_route_state"}):
        raise RuntimeError("Native flag executable must retain every prior symbol and add only the mount-state probe")



def verify_candidate(native, candidate, predecessor, candidate_pin, manifest_pin,
                     proof_pin, spell_help, spell_pin):
    """Re-derive every changed byte and bind the private ELF32 replay inputs."""
    support, sources, party = native.party.support, native.sources, native.party
    if not isinstance(candidate_pin, str) or not re.fullmatch(r"[0-9a-f]{64}", candidate_pin):
        raise RuntimeError("Supply the independently reviewed candidate SHA-256")
    for directory in (candidate, candidate / "src_3.00", candidate / "help"):
        support.protected_dir(directory)
    raw = support.regular(candidate / "manifest.json")
    if support.digest(raw) != candidate_pin:
        raise RuntimeError("Native flag candidate manifest checksum mismatch")
    manifest = json.loads(raw)
    baseline, inherited, original, old_spell = bindings(
        native, predecessor, manifest_pin, proof_pin, spell_help, spell_pin)
    updated = transform(original)
    actual = sources.snapshot_source(candidate)
    if actual != updated:
        raise RuntimeError("Candidate source differs from reviewed native transforms")
    changed = {"src_3.00/" + name for name in updated if original.get(name) != updated[name]}
    targets = changed | GUIDES | {BINARY, SPELL}
    before = {name: party.hash_at(predecessor, name) for name in sorted(targets)}
    before[SPELL] = spell_pin
    after = {name: party.hash_at(candidate, name) for name in sorted(targets)}
    world = dict(inherited)
    for name in GUIDES:
        world[name] = support.digest(support.regular(EXT / Path(name).name))
    mirror = load("suite_verify_mirror", HERE / "mirror-target.py")
    world[SPELL] = support.digest(mirror.transform_help(old_spell.decode("latin-1")).encode("latin-1"))
    if any(party.hash_at(candidate, name) != sha for name, sha in world.items()):
        raise RuntimeError("Candidate help differs from reviewed and inherited pages")
    expected = {
        "baseline": before, "candidate": after, "candidate_source_inputs": sources.source_hashes(updated),
        "rooms": {}, "native_flag_suite": True, "mirror_target": True,
        "predecessor_manifest": manifest_pin, "predecessor_stage_proof": proof_pin,
        "predecessor_spell_help": spell_pin, "replay_world": world,
        "status": "staged; complete isolated native replay and activation review required",
    }
    if (manifest != expected or any(value is None for value in after.values()) or
            any(before[name] == after[name] for name in targets)):
        raise RuntimeError("Native flag suite target inventory differs from reviewed proof")
    validate_binary(native, candidate / BINARY, predecessor / BINARY)
    if (support.regular(candidate / "manifest.json") != raw or
            sources.snapshot_source(candidate) != updated or
            any(party.hash_at(candidate, name) != sha for name, sha in {**after, **world}.items()) or
            bindings(native, predecessor, manifest_pin, proof_pin, spell_help, spell_pin) !=
                (baseline, inherited, original, old_spell)):
        raise RuntimeError("Native flag proof changed during verification")
    return manifest, baseline, inherited



def stage(predecessor, output, manifest_pin, proof_pin, spell_help, spell_pin):
    native = load("suite_native", HERE / "stage-item-marks.py")
    mirror = load("suite_mirror_help", HERE / "mirror-target.py")
    support, sources, party = native.party.support, native.sources, native.party
    if output.exists() or output.is_symlink():
        raise RuntimeError("Use a fresh private candidate directory")
    predecessor = predecessor.resolve(strict=True)
    output = output.resolve()
    if output == predecessor or predecessor in output.parents:
        raise RuntimeError("Candidate must be outside its predecessor")
    if any(output == root or root in output.parents for root in (
            Path("/srv/hollowdeep"), Path("/var/www"), Path("/etc"), Path("/var/lib/hollowdeep"))):
        raise RuntimeError("Stage outside production directories")
    read = lambda: bindings(native, predecessor, manifest_pin, proof_pin, spell_help, spell_pin)
    baseline, inherited, original, old_spell = read()
    updated = transform(original)
    changed = {f"src_3.00/{name}" for name in updated if original.get(name) != updated[name]}
    targets = changed | GUIDES | {BINARY, SPELL}
    before = {name: party.hash_at(predecessor, name) for name in sorted(targets)}
    before[SPELL] = spell_pin
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    (output / "help").mkdir(mode=0o700)
    for name, raw in updated.items():
        (source / name).write_bytes(raw)
    for name in sorted(inherited.keys() | GUIDES):
        raw = support.regular(EXT / Path(name).name) if name in GUIDES else support.regular(predecessor / name)
        (output / name).write_bytes(raw)
    (output / SPELL).write_bytes(mirror.transform_help(old_spell.decode("latin-1")).encode("latin-1"))
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    validate_binary(native, output / BINARY, predecessor / BINARY)
    if read() != (baseline, inherited, original, old_spell):
        raise RuntimeError("Reviewed inputs changed during staging")
    if sources.source_hashes(sources.snapshot_source(output)) != sources.source_hashes(updated):
        raise RuntimeError("Built source inventory differs from reviewed transforms")
    after = {name: party.hash_at(output, name) for name in sorted(targets)}
    if any(value is None for value in after.values()) or any(before[name] == after[name] for name in targets):
        raise RuntimeError("Incomplete native successor targets")
    manifest = {
        "baseline": before, "candidate": after, "candidate_source_inputs": sources.source_hashes(updated),
        "rooms": {}, "native_flag_suite": True, "mirror_target": True,
        "predecessor_manifest": manifest_pin, "predecessor_stage_proof": proof_pin,
        "predecessor_spell_help": spell_pin,
        "replay_world": {name: party.hash_at(output, name) for name in sorted(inherited.keys() | GUIDES | {SPELL})},
        "status": "staged; complete isolated native replay and activation review required",
    }
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    with (output / "manifest.json").open("xb") as handle:
        handle.write(raw)
    verify_candidate(native, output, predecessor, support.digest(raw), manifest_pin, proof_pin, spell_help, spell_pin)
    print("PRIVATE NATIVE FLAG SUITE CANDIDATE", support.digest(raw), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("predecessor", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--predecessor-sha256", required=True)
    parser.add_argument("--stage-proof-sha256", required=True)
    parser.add_argument("--spell-help", required=True, type=Path,
                        help="Reviewed read-only copy of the live five-image spell help")
    parser.add_argument("--spell-help-sha256", required=True)
    args = parser.parse_args()
    stage(args.predecessor, args.output, args.predecessor_sha256, args.stage_proof_sha256,
          args.spell_help, args.spell_help_sha256)
