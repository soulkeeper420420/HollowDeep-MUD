#!/usr/bin/env python3
"""Exercise the real elite module against native headers and controlled combat.

The harness owns only synthetic creatures and objects. It never starts a MUD,
reads player saves or changes any world. A host can pass --m32 for the exact
production ABI; --sanitize enables AddressSanitizer and UndefinedBehaviorSanitizer.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shlex
import subprocess
import tarfile
import tempfile

ARCHIVE_SHA256 = "05fa24e9d475636bb77020e00a3c2b77a21516af63eef7baf6779ffc1f75e0c0"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--source", type=Path)
    inputs.add_argument("--archive", type=Path)
    parser.add_argument("--cc", default=os.environ.get("CC", "cc"))
    parser.add_argument("--runner")
    parser.add_argument("--m32", action="store_true")
    parser.add_argument("--sanitize", action="store_true")
    args = parser.parse_args()
    engine = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="hollowdeep-elite-test-") as temporary:
        directory = Path(temporary)
        if args.archive:
            if hashlib.sha256(args.archive.read_bytes()).hexdigest() != ARCHIVE_SHA256:
                parser.error("The original Mordor archive checksum differs")
            source = directory / "headers"
            source.mkdir()
            with tarfile.open(args.archive, "r:gz") as bundle:
                for name in ("mstruct.h", "mtype.h"):
                    member = bundle.getmember("src_3.00/" + name)
                    if not member.isfile():
                        parser.error("The archive header is not a regular file")
                    (source / name).write_bytes(bundle.extractfile(member).read())
        else:
            source = args.source.resolve()
        if not all((source / name).is_file() for name in ("mstruct.h", "mtype.h")):
            parser.error("Native mstruct.h and mtype.h are required")
        flags = ["-std=gnu99", "-Wall", "-Wextra", "-Werror", "-I", str(source),
                 "-I", str(engine / "extensions")]
        if args.m32:
            flags += ["-m32"]
        if args.sanitize:
            flags += ["-g", "-O1", "-fsanitize=address,undefined", "-fno-omit-frame-pointer"]
        executable = directory / "elite-test"
        subprocess.run([*shlex.split(args.cc), *flags,
                        str(engine / "tests/elite_test.c"),
                        str(engine / "extensions/hollowdeep_elite.c"),
                        "-o", str(executable)], check=True, timeout=60)
        command = (shlex.split(args.runner) if args.runner else []) + [str(executable)]
        subprocess.run(command, check=True, timeout=45)


if __name__ == "__main__":
    main()
