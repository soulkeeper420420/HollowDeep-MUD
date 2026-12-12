"""Upgrade Mirror Images to absorb five ordinary monster melee hits."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess

spec = importlib.util.spec_from_file_location("defense", Path(__file__).with_name("stage-voidwards.py"))
defense = importlib.util.module_from_spec(spec)
spec.loader.exec_module(defense)
void = defense.void
party, sources, BINARY = void.party, void.sources, void.BINARY
BASELINE = "6352326add39c9df529c8fc6dc77cdaef4b56b6b5a127afd8e3b81367912d215"
HELP = defense.HELP | {"help/spell.63"}
TARGETS = {BINARY, "src_3.00/magic1.c", *HELP}
CHECKS = defense.CHECKS | {"five Mirror Images"}


def transform(snapshot):
    text = snapshot["magic1.c"].decode("latin-1")
    text = party.replace(text, "if (index == 3) state->images = 2;",
                         "if (index == 3) state->images = 5;")
    snapshot["magic1.c"] = text.encode("latin-1")


def fingerprint(root):
    return {key: party.hash_at(root, key) for key in sorted(TARGETS)}


def stage(world, output, predecessor):
    if output.exists() or world in output.parents:
        raise RuntimeError("Use a fresh private output directory")
    snapshot = void.verify_world(world, predecessor)
    before = fingerprint(world)
    transform(snapshot)
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    (output / "help").mkdir(mode=0o700)
    for name in HELP:
        (output / name).write_bytes(party.support.regular(world / name))
    page = output / "help/spell.63"
    page.write_text(party.replace(page.read_text(), "Two images each absorb one monster melee hit.",
                                  "Five images each absorb one monster melee hit."))
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(flag + "=1" for flag in party.FLAGS), "frp.new"],
                       check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT)
    binary = party.support.regular(output / BINARY)
    if (not binary.startswith(b"\x7fELF\x01\x01\x01") or binary[18:20] != b"\x03\x00" or
            any(marker in binary for marker in sources.FORBIDDEN_MARKERS) or
            party.symbols(output / BINARY) != party.symbols(world / BINARY)):
        raise RuntimeError("Unexpected native candidate")
    void.verify_world(world, predecessor)
    if before != fingerprint(world):
        raise RuntimeError("Live files changed during staging")
    manifest = {"baseline": before, "candidate": fingerprint(output), "rooms": {},
                "candidate_source_inputs": sources.source_hashes(snapshot),
                "voidrealm": True, "staff_titles": True, "void2": True, "voidwards": True, "mirror5": True}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


def activate(output, receipt, helpers, predecessor):
    raw = party.support.regular(output / "manifest.json")
    manifest = json.loads(raw)
    checksum = party.support.digest(raw)
    party.support.protected_dir(receipt.parent)
    replay = json.loads(party.support.regular(receipt))
    if (manifest.get("mirror5") is not True or replay.get("status") != "passed" or
            replay.get("manifest") != checksum or replay.get("binary") != manifest["candidate"][BINARY] or
            len(replay["checks"]) != len(CHECKS) or set(replay["checks"]) != CHECKS or
            sources.source_hashes(sources.snapshot_source(output)) != manifest["candidate_source_inputs"]):
        raise RuntimeError("Replay does not match the Mirror Images build")
    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=predecessor["candidate"][BINARY],
                   journal="mirror5", allow_existing_clans=True,
                   verify_world=lambda world: void.verify_world(world, predecessor))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("void_manifest", type=Path)
    parser.add_argument("--apply", nargs=2, type=Path)
    args = parser.parse_args()
    raw = party.support.regular(args.void_manifest)
    if party.support.digest(raw) != BASELINE:
        parser.error("Supply the verified live Void wards manifest")
    if args.apply:
        activate(args.output.resolve(strict=True), args.apply[0].resolve(strict=True), args.apply[1], json.loads(raw))
    else:
        stage(args.world.resolve(strict=True), args.output.resolve(), json.loads(raw))
