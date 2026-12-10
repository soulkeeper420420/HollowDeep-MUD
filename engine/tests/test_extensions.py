#!/usr/bin/env python3
"""Compile and exercise the actual extension using original Mordor type headers."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile

parser = argparse.ArgumentParser()
parser.add_argument('--source', type=Path, required=True, help='Original/prepared src_3.00 directory')
parser.add_argument('--cc', default=os.environ.get('CC', 'cc'))
parser.add_argument('--runner')
parser.add_argument('--sanitize', action='store_true')
args = parser.parse_args()
root = Path(__file__).resolve().parent.parent
if not (args.source / 'mstruct.h').is_file():
    parser.error('--source must contain mstruct.h and mtype.h')
with tempfile.TemporaryDirectory(prefix='hollowdeep-extension-') as work:
    work = Path(work)
    headers = work / 'headers'
    headers.mkdir()
    # Never let a native installation's absolute ROOMPATH redirect fixture
    # writes into a real world. Only this scratch copy changes the path.
    (headers / 'mstruct.h').write_bytes((args.source / 'mstruct.h').read_bytes())
    types = (args.source / 'mtype.h').read_text(encoding='latin-1')
    types, replaced = re.subn(r'(?m)^#define ROOMPATH\s+"[^"]*"', '#define ROOMPATH "rooms"', types)
    assert replaced == 1
    (headers / 'mtype.h').write_text(types, encoding='latin-1')
    (headers / 'hd74_xp.h').write_text(
        '#ifndef HD74_XP_H\n#define HD74_XP_H\n'
        'int hd74_verified_remorts(const char *);\n'
        'long hd74_xp_for_life_next(int, int);\n'
        'int hd74_training_cost_for_remorts(int, int, long *, long *);\n'
        '#endif\n'
    )
    for native in (False, True):
        label = 'private' if native else 'portable'
        executable = work / f'extension-test-{label}'
        runtime = work / label
        runtime.mkdir()
        flags = ['-std=gnu99', '-Wall', '-Wextra', '-Werror',
                 '-I', str(headers), '-I', str(args.source.resolve()),
                 '-I', str(root / 'extensions')]
        if native:
            flags.append('-DHD74_PRIVATE_NATIVE')
        if args.sanitize:
            flags += ['-g', '-O1', '-fsanitize=address,undefined', '-fno-omit-frame-pointer']
        subprocess.run([args.cc, *flags, str(root / 'tests/extension_test.c'),
                        str(root / 'extensions/hollowdeep.c'), '-o', str(executable)], check=True)
        invocation = ([args.runner] if args.runner else []) + [str(executable), str(runtime)]
        subprocess.run(invocation, check=True, timeout=20)
