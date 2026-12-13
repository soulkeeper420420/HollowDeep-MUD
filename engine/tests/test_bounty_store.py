#!/usr/bin/env python3
"""Exercise bounty transactions against native serialization and receipt framing.

The source is the exact staged native tree. All paths are confined to a fresh
temporary directory; compression and atomic publication expose fault boundaries.
"""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--source", required=True, type=Path)
parser.add_argument("--cc", default=os.environ.get("CC", "cc"))
parser.add_argument("--runner")
parser.add_argument("--sanitize", action="store_true")
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]

with tempfile.TemporaryDirectory(prefix="hollowdeep-bounty-store-") as temporary:
    work = Path(temporary)
    for name in ("mstruct.h", "files3.c", "treasure_receipt.h", "treasure_receipt.c", "hd_pet_roster.h"):
        (work / name).write_bytes((args.source / name).read_bytes())
    types = (args.source / "mtype.h").read_text(encoding="latin-1")
    types, count = re.subn(r'(?m)^#define PLAYERPATH\s+"[^"]*"', '#define PLAYERPATH "player"', types)
    if count != 1:
        parser.error("Expected exactly one native PLAYERPATH definition")
    (work / "mtype.h").write_text(types, encoding="latin-1")
    (work / "mextern.h").write_text(
        '#include <stdlib.h>\n#include <stdio.h>\nextern int count_obj();\n'
        'extern int count_inv();\nextern void merror();\nextern int talk_crt_act();\n')
    flags = ['-m32', '-std=gnu99', '-Wall', '-Wextra', '-Werror', '-O2', '-DHD74_PRIVATE_NATIVE',
             '-I', str(work), '-I', str(root / 'extensions')]
    if args.sanitize:
        flags += ['-g', '-O1', '-fsanitize=address,undefined', '-fno-omit-frame-pointer']
    old_flags = [flag for flag in flags if flag != '-Werror']
    subprocess.run([args.cc, *old_flags, '-Wno-parentheses', '-Wno-unused-parameter',
                    '-Wno-unused-variable', '-ffunction-sections', '-fdata-sections',
                    '-c', str(work / 'files3.c'), '-o', str(work / 'files3.o')], check=True)
    executable = work / 'bounty-store-test'
    subprocess.run([args.cc, *flags, str(root / 'tests/bounty_store_test.c'),
                    str(root / 'extensions/hd_home_record.c'), str(work / 'treasure_receipt.c'),
                    str(work / 'files3.o'), '-Wl,--gc-sections', '-o', str(executable)], check=True)
    invocation = ([args.runner] if args.runner else []) + [str(executable), str(work)]
    subprocess.run(invocation, check=True, timeout=30)
