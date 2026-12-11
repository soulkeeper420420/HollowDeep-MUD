#!/usr/bin/env python3
"""Exercise atomic home mutations with real native object serialization.

All fixture paths are forced into a disposable directory. Atomic/compression
failures are injected; exact candidate runtime replay is a separate gate.
"""
import argparse
import importlib.util
import os
from pathlib import Path
import re
import subprocess
import tempfile


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--source", required=True, type=Path)
parser.add_argument("--receipt-source", type=Path)
parser.add_argument("--cc", default=os.environ.get("CC", "cc"))
parser.add_argument("--runner")
parser.add_argument("--clan-vault", action="store_true")
parser.add_argument("--sanitize", action="store_true")
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("home_codec", root / "home_codec.py")
codec = importlib.util.module_from_spec(spec); spec.loader.exec_module(codec)
receipt_source = args.receipt_source or args.source

with tempfile.TemporaryDirectory(prefix="hollowdeep-home-store-") as temporary:
    work = Path(temporary)
    for name in ("mstruct.h", "files3.c"):
        (work / name).write_bytes((args.source / name).read_bytes())
    types = (args.source / "mtype.h").read_text(encoding="latin-1")
    types, count = re.subn(r'(?m)^#define PLAYERPATH\s+"[^"]*"', '#define PLAYERPATH "player"', types)
    if count != 1:
        parser.error("Expected exactly one PLAYERPATH definition")
    (work / "mtype.h").write_text(types, encoding="latin-1")
    (work / "mextern.h").write_text(
        '#include <stdlib.h>\n#include <stdio.h>\nextern int count_obj();\n'
        'extern int count_inv();\nextern void merror();\nextern int talk_crt_act();\n')
    for name, patcher, compatible in (
        ("treasure_receipt.h", codec.patch_header,
         "2ab89f7f96bdca563d8dabb99f14380b78439c507a0a8c13a748058ea86c9acf"),
        ("treasure_receipt.c", codec.patch_codec,
         "44e5188e120e94361c5d7fb06b4028db0a530ed44394807ab4910c797d0a3896"),
    ):
        data = (receipt_source / name).read_bytes()
        if codec.digest(data) != compatible:
            data = patcher(data)
        (work / name).write_bytes(data)
    (work / "hd_pet_roster.h").write_bytes((receipt_source / "hd_pet_roster.h").read_bytes())
    flags = ['-std=gnu99', '-Wall', '-Wextra', '-Werror', '-O2', '-DHD74_PRIVATE_NATIVE',
             '-I', str(work), '-I', str(root / 'extensions')]
    if args.clan_vault:
        flags.append("-DHD_CLAN_EXPEDITIONS")
    if args.sanitize:
        flags += ['-g', '-O1', '-fsanitize=address,undefined', '-fno-omit-frame-pointer']
    old_flags = [flag for flag in flags if flag != '-Werror']
    subprocess.run([args.cc, *old_flags, '-Wno-parentheses', '-Wno-unused-parameter',
                    '-Wno-unused-variable', '-ffunction-sections', '-fdata-sections',
                    '-c', str(work / 'files3.c'),
                    '-o', str(work / 'files3.o')], check=True)
    executable = work / 'home-store-test'
    subprocess.run([args.cc, *flags, str(root / 'tests/home_store_test.c'),
                    str(root / 'extensions/hd_home_record.c'), str(work / 'treasure_receipt.c'),
                    str(work / 'files3.o'), '-Wl,--gc-sections', '-o', str(executable)], check=True)
    invocation = ([args.runner] if args.runner else []) + [str(executable), str(work)]
    subprocess.run(invocation, check=True, timeout=30)
