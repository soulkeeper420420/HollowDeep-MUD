#!/usr/bin/env python3
"""Exercise the real bounty command/kill module at its atomic-store boundary.

Uses original or prepared native headers, deterministic time and independent
synthetic players. No live world, account, credential or save is used.
"""
import argparse
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--cc", default=os.environ.get("CC", "cc"))
    parser.add_argument("--runner")
    parser.add_argument("--sanitize", action="store_true")
    parser.add_argument("--m32", action="store_true", help="Compile for the production ELF32 ABI")
    args = parser.parse_args()
    source = args.source.resolve()
    for name in ("mstruct.h", "mtype.h"):
        if not (source / name).is_file():
            parser.error("--source must contain the native mstruct.h and mtype.h headers")
    engine = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="hollowdeep-bounty-test-") as temporary:
        executable = Path(temporary) / "bounty-test"
        # Link the actual native structural validator, without importing the
        # disk store whose transactions are controlled independently here.
        store = (engine / "extensions/hd_bounty_store.inc").read_text()
        pieces = []
        for name in ("HD_BOUNTY_WIRE_WORDS", "HD_BOUNTY_MAGIC", "HD_BOUNTY_VERSION"):
            match = re.search(r"^#define " + name + r" .+$", store, re.M)
            if not match:
                raise ValueError(f"Missing native bounty wire definition: {name}")
            pieces.append(match[0])
        required = re.search(r"^static const unsigned bounty_required\[.*?;", store, re.M | re.S)
        if not required:
            raise ValueError("Missing native per-contract progress bounds")
        pieces.append(required[0])
        for name in ("bounty_cycle_limit", "bounty_words", "hd_bounty_record_valid"):
            match = re.search(r"^(?:static )?(?:void|int|uint32_t) " + name + r"\(.*?^\}", store, re.M | re.S)
            if not match:
                raise ValueError(f"Missing native bounty validator function: {name}")
            pieces.append(match[0])
        validator = Path(temporary) / "native-validator.c"
        validator.write_text('#include "hollowdeep_bounty.h"\n#include <string.h>\n' + "\n".join(pieces))
        flags = ["-std=gnu99", "-Wall", "-Wextra", "-Werror",
                 "-DHD_BOUNTY_TEST_TIME", "-I", str(source),
                 "-I", str(engine / "extensions")]
        if args.m32:
            flags += ["-m32"]
        if args.sanitize:
            flags += ["-g", "-O1", "-fsanitize=address,undefined", "-fno-omit-frame-pointer"]
        subprocess.run([*shlex.split(args.cc), *flags,
                        str(engine / "tests/bounty_test.c"),
                        str(engine / "extensions/hollowdeep_bounty.c"),
                        str(validator),
                        "-o", str(executable)], check=True, timeout=60)
        command = (shlex.split(args.runner) if args.runner else []) + [str(executable)]
        subprocess.run(command, check=True, timeout=30, cwd=temporary)
        # Compile against the actual store comparison and transition checks.
        guard = validator.read_text()
        for name in ("bounty_same", "bounty_transition"):
            match = re.search(r"^static int " + name + r"\(.*?^\}", store, re.M | re.S)
            if not match:
                raise ValueError(f"Missing native transition function: {name}")
            guard += "\n" + match[0]
        (Path(temporary) / "regional-validator.inc").write_text(guard)
        regional = Path(temporary) / "bounty-regional-test"
        subprocess.run([*shlex.split(args.cc), *flags,
                        "-I", temporary, str(engine / "tests/bounty_regional_test.c"),
                        "-o", str(regional)], check=True, timeout=60)
        command = (shlex.split(args.runner) if args.runner else []) + [str(regional)]
        subprocess.run(command, check=True, timeout=30)


if __name__ == "__main__":
    main()
