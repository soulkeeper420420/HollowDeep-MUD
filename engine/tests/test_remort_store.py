#!/usr/bin/env python3
"""Exercise the native remort transaction and read-only status boundaries."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source', type=Path, required=True)
parser.add_argument('--cc', default=os.environ.get('CC', 'cc'))
parser.add_argument('--runner')
parser.add_argument('--sanitize', action='store_true')
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
if not (args.source / 'mstruct.h').is_file():
    parser.error('--source must contain the original/prepared native headers')

with tempfile.TemporaryDirectory(prefix='hollowdeep-remort-store-') as temporary:
    work = Path(temporary)
    headers = work / 'headers'
    headers.mkdir()
    # Even a supplied native header with an absolute PLAYERPATH cannot direct
    # a fixture into an existing save directory. All writes are in this root.
    (headers / 'mstruct.h').write_bytes((args.source / 'mstruct.h').read_bytes())
    types = (args.source / 'mtype.h').read_text(encoding='latin-1')
    types, count = re.subn(r'(?m)^#define PLAYERPATH\s+"[^"]*"',
                           '#define PLAYERPATH "player"', types)
    if count != 1:
        parser.error('expected one native PLAYERPATH definition')
    (headers / 'mtype.h').write_text(types, encoding='latin-1')
    (headers / 'hd74_xp.h').write_text(
        '#ifndef REMORT_TEST_XP_H\n#define REMORT_TEST_XP_H\n'
        '#define HD74_LEVEL_CAP 60\n#endif\n'
    )
    flags = ['-std=gnu99', '-Wall', '-Wextra', '-Werror', '-DHD74_PRIVATE_NATIVE',
             '-DHD_PET_STORE_PLAYTEST',
             '-DHD79_BREATH_STORE_PLAYTEST', '-DHD79_AD_FOUR_STORE_PLAYTEST',
             '-DHD79_AD_ACTION_CAS_PLAYTEST', '-DHD79_AD_PLAYER_ACTION_PLAYTEST',
             '-I', str(headers), '-I', str(root / 'extensions')]
    if args.sanitize:
        flags += ['-g', '-O1', '-fsanitize=address,undefined', '-fno-omit-frame-pointer']
    executable = work / 'remort-store-test'
    subprocess.run([args.cc, *flags, str(root / 'tests/remort_store_test.c'),
                    '-o', str(executable)], check=True)
    invocation = ([args.runner] if args.runner else []) + [str(executable), str(work)]
    subprocess.run(invocation, check=True, timeout=20)
