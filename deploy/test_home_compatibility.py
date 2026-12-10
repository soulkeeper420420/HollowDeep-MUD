#!/usr/bin/env python3
"""Reject drift/tampering on private copies of an exact reader candidate.

The supplied candidate is read only. Each case receives its own private copy;
no production world, character record, source checkout or service is changed.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("tested_home_reader", ROOT / "deploy/stage-home-compatibility.py")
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
    cases = 1
    with tempfile.TemporaryDirectory(prefix="hollowdeep-reader-guards-") as temporary:
        parent = Path(temporary)

        def rejected(label, mutation, *, rehash=False):
            nonlocal cases
            copy = parent / label
            shutil.copytree(args.candidate, copy)
            mutation(copy)
            checksum = sha((copy / "manifest.json").read_bytes()) if rehash else args.checksum
            try:
                release.tested_manifest(copy, checksum)
            except (RuntimeError, OSError, ValueError, KeyError):
                cases += 1
            else:
                raise AssertionError("Reader accepted candidate drift: " + label)

        def change_manifest(path, edit):
            data = json.loads((path / "manifest.json").read_text())
            edit(data)
            (path / "manifest.json").write_text(json.dumps(data) + "\n")

        rejected("checksum", lambda p: (p / "manifest.json").write_bytes(
            (p / "manifest.json").read_bytes() + b"\n"))
        rejected("foreign-format", lambda p: change_manifest(p, lambda d: d.update(format="unreviewed")), rehash=True)
        rejected("foreign-parent", lambda p: change_manifest(p, lambda d: d.update(parent_commit="0" * 40)), rehash=True)
        rejected("unreviewed-pin", lambda p: change_manifest(p, lambda d: d["native_source_pins"].update(
            {"compress.c": "0" * 64})), rehash=True)
        rejected("extra-target", lambda p: change_manifest(p, lambda d: d["candidate"].update(
            {"player/Notallowed": "0" * 64})), rehash=True)
        rejected("source-inventory", lambda p: change_manifest(p, lambda d: d["source_inputs"].pop(
            "src_3.00/global.c")), rehash=True)
        rejected("binary", lambda p: (p / release.BINARY).write_bytes(b"not the replayed executable"))
        rejected("reader-module", lambda p: (p / "src_3.00/hd_home_record.c").write_bytes(b"changed\n"))
        rejected("unlisted-native-source", lambda p: (p / "src_3.00/global.c").write_bytes(b"changed\n"))
        rejected("extra-native-source", lambda p: (p / "src_3.00/unreviewed.c").write_bytes(b"int extra;\n"))

        def linked(path):
            item = path / "src_3.00/hd_home_record.h"
            item.unlink()
            item.symlink_to(args.candidate.resolve() / "src_3.00/hd_home_record.h")

        rejected("linked-target", linked)
    assert release.tested_manifest(args.candidate, args.checksum) == original
    print(f"Home reader release guard checks passed: {cases}; original candidate unchanged.")


if __name__ == "__main__":
    main()
