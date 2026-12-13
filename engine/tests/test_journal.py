#!/usr/bin/env python3
"""Exercise personal Quest Journal views with real saved Chronicle files."""
import argparse
import os
from pathlib import Path
import shlex
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--cc", default=os.environ.get("CC", "cc"))
    parser.add_argument("--runner")
    parser.add_argument("--m32", action="store_true")
    parser.add_argument("--sanitize", action="store_true")
    args = parser.parse_args()
    source = args.source.resolve()
    if not all((source / name).is_file() for name in ("mstruct.h", "mtype.h")):
        parser.error("--source must contain native mstruct.h and mtype.h headers")
    engine = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="hollowdeep-journal-") as temporary:
        root = Path(temporary)
        for native in (False, True):
            label = "native" if native else "portable"
            run = root / label
            run.mkdir()
            executable = root / (label + "-test")
            flags = ["-std=gnu99", "-Wall", "-Wextra", "-Werror",
                     "-I", str(engine / "extensions"), "-I", str(source)]
            if native:
                flags.append("-DHD_JOURNAL_BOUNTIES")
            if args.m32:
                flags.append("-m32")
            if args.sanitize:
                flags += ["-g", "-O1", "-fsanitize=address,undefined", "-fno-omit-frame-pointer"]
            subprocess.run([*shlex.split(args.cc), *flags,
                            str(engine / "tests/journal_test.c"),
                            str(engine / "extensions/hollowdeep.c"),
                            "-o", str(executable)], check=True, timeout=60)
            command = (shlex.split(args.runner) if args.runner else []) + [str(executable), str(run)]
            subprocess.run(command, check=True, timeout=30)


if __name__ == "__main__":
    main()
