#!/usr/bin/env python3
"""Reject ownership-release drift on disposable copies of a verified candidate.

The supplied candidate is read only. Tests do not activate a release, inspect
player records, or change the source checkout. Each rejected candidate is removed
before the next case so the full native build does not multiply disk usage.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "tested_home_ownership", ROOT / "deploy/stage-home-ownership.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("checksum")
    args = parser.parse_args()
    original = release.tested_manifest(args.candidate, args.checksum)
    original_source = release.previous.source_hashes(
        release.previous.snapshot_source(args.candidate))
    cases = 1
    with tempfile.TemporaryDirectory(prefix="hollowdeep-ownership-guards-") as temporary:
        parent = Path(temporary)

        def rejected(label, mutation, *, rehash=False):
            nonlocal cases
            copy = parent / label
            shutil.copytree(args.candidate, copy, symlinks=True)
            try:
                mutation(copy)
                checksum = sha((copy / "manifest.json").read_bytes()) if rehash else args.checksum
                try:
                    release.tested_manifest(copy, checksum)
                except (RuntimeError, OSError, ValueError, KeyError, TypeError):
                    cases += 1
                else:
                    raise AssertionError("Ownership release accepted candidate drift: " + label)
            finally:
                shutil.rmtree(copy)

        def change_manifest(path, edit):
            data = json.loads((path / "manifest.json").read_text())
            edit(data)
            (path / "manifest.json").write_text(json.dumps(data) + "\n")

        def change_target_and_rehash(path, name):
            item = path / name
            item.write_bytes(item.read_bytes() + b"\nchanged\n")
            change_manifest(path, lambda data: data["candidate"].update({name: sha(item.read_bytes())}))

        def linked(path, name):
            item = path / name
            item.unlink()
            item.symlink_to(args.candidate.resolve() / name)

        rejected("checksum", lambda p: (p / "manifest.json").write_bytes(
            (p / "manifest.json").read_bytes() + b"\n"))
        for label, field, value in (
            ("foreign-format", "format", "unreviewed"),
            ("foreign-parent", "parent_commit", "0" * 40),
            ("foreign-reader", "reader_manifest_sha256", "0" * 64),
            ("foreign-source-digest", "baseline_source_digest", "0" * 64),
            ("invalid-source-commit", "source_commit", "invalid"),
        ):
            rejected(label, lambda p, field=field, value=value: change_manifest(
                p, lambda data: data.update({field: value})), rehash=True)

        rejected("unreviewed-store-pin", lambda p: change_manifest(p, lambda d:
                 d["native_source_pins"].update({"hd_player_store.c": "0" * 64})), rehash=True)
        rejected("extra-target", lambda p: change_manifest(p, lambda d:
                 d["candidate"].update({"player/Notallowed": "0" * 64})), rehash=True)
        rejected("missing-target", lambda p: change_manifest(p, lambda d:
                 d["candidate"].pop("src_3.00/hd_home_store.inc")), rehash=True)
        rejected("preexisting-new-module", lambda p: change_manifest(p, lambda d:
                 d["baseline"].update({"src_3.00/hd_home_store.inc": "0" * 64})), rehash=True)
        rejected("source-inventory", lambda p: change_manifest(p, lambda d:
                 d["source_inputs"].pop("src_3.00/compress.c")), rehash=True)
        rejected("candidate-source-inventory", lambda p: change_manifest(p, lambda d:
                 d["candidate_source_inputs"].pop("src_3.00/compress.c")), rehash=True)
        rejected("reviewed-native-transform", lambda p: change_manifest(p, lambda d:
                 d["reviewed_files"].update({"engine/home_native.py": "0" * 64})), rehash=True)
        rejected("room-source-inventory", lambda p: change_manifest(p, lambda d:
                 d["world_inputs"].update({"rooms/r02034": "0" * 64})), rehash=True)
        rejected("room-baseline", lambda p: change_manifest(p, lambda d:
                 d["baseline"].update({"rooms/r02034": "0" * 64})), rehash=True)

        rejected("binary", lambda p: (p / release.BINARY).write_bytes(b"not the replayed executable"))
        rejected("home-module", lambda p: (p / "src_3.00/hollowdeep_home.c").write_bytes(b"changed\n"))
        rejected("home-store", lambda p: (p / "src_3.00/hd_home_store.inc").write_bytes(b"changed\n"))
        rejected("rehash-home-store", lambda p: change_target_and_rehash(
                 p, "src_3.00/hd_home_store.inc"), rehash=True)
        rejected("missing-home-header", lambda p: (p / "src_3.00/hd_home_store.h").unlink())
        rejected("home-help", lambda p: (p / "help/help.244").write_bytes(b"changed\n"))
        rejected("approach-drift", lambda p: (p / "rooms/r02034").write_bytes(b"changed\n"))
        rejected("registry-drift", lambda p: (p / "rooms/r08500").write_bytes(b"changed\n"))
        rejected("home-room-drift", lambda p: (p / "rooms/r08501").write_bytes(b"changed\n"))
        rejected("rehash-home-template", lambda p: change_target_and_rehash(
                 p, "rooms/r08501"), rehash=True)

        # compress.c is inherited unchanged from the reader release. It is not
        # an ownership target, so these cases exercise the full source inventory.
        rejected("unlisted-native-source", lambda p: (p / "src_3.00/compress.c").write_bytes(b"changed\n"))
        rejected("extra-native-source", lambda p: (p / "src_3.00/unreviewed.c").write_bytes(b"int extra;\n"))
        rejected("extra-native-include", lambda p: (p / "src_3.00/unreviewed.inc").write_bytes(b"int extra;\n"))
        rejected("linked-home-target", lambda p: linked(p, "src_3.00/hd_home_store.h"))
        rejected("linked-inherited-source", lambda p: linked(p, "src_3.00/compress.c"))
        rejected("linked-home-room", lambda p: linked(p, "rooms/r08501"))

    if release.tested_manifest(args.candidate, args.checksum) != original:
        raise AssertionError("The original ownership candidate changed")
    if release.previous.source_hashes(release.previous.snapshot_source(args.candidate)) != original_source:
        raise AssertionError("The original native source inventory changed")
    print(f"Home ownership release guard checks passed: {cases}; original candidate unchanged.")


if __name__ == "__main__":
    main()
