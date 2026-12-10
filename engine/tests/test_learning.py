#!/usr/bin/env python3
"""Test native-type scroll learning with confirmed, rejected and uncertain saves."""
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

with tempfile.TemporaryDirectory(prefix='hollowdeep-learning-test-') as temporary:
    work = Path(temporary)
    # This stand-in controls the transaction outcome; production includes the
    # real private store header and uses its atomic save implementation.
    (work / 'hd_player_store.h').write_text(
        '#ifndef LEARNING_TEST_STORE_H\n#define LEARNING_TEST_STORE_H\n'
        '#include "mstruct.h"\n'
        '#define HD_STORE_OK 0\n#define HD_STORE_UNCERTAIN (-2)\n'
        'int hd_store_save_live_player(const char *name, creature *player);\n'
        '#endif\n'
    )
    for native in (False, True):
        label = 'native' if native else 'portable'
        module = work / f'learning-{label}.o'
        executable = work / f'learning-{label}'
        flags = ['-std=gnu99', '-Wall', '-Wextra', '-Werror',
                 '-I', str(work), '-I', str(args.source.resolve()),
                 '-I', str(root / 'extensions')]
        if native:
            flags.append('-DHD74_PRIVATE_NATIVE')
        if args.sanitize:
            flags += ['-g', '-O1', '-fsanitize=address,undefined', '-fno-omit-frame-pointer']
        subprocess.run([args.cc, *flags, '-c', str(root / 'extensions/hollowdeep_learning.c'),
                        '-o', str(module)], check=True)
        symbols = subprocess.check_output(['nm', '-g', '--defined-only', str(module)], text=True)
        exported = {row.split()[-1] for row in symbols.splitlines() if row.split()}
        compiler_helpers = {name for name in exported if re.fullmatch(
            r'__x86\.get_pc_thunk\.(?:ax|bx|cx|dx|si|di|bp)', name)}
        assert exported - compiler_helpers == {'hd_study', 'hd_scrolls'}, exported
        subprocess.run([args.cc, *flags, str(root / 'tests/learning_test.c'), str(module),
                        '-o', str(executable)], check=True)
        invocation = ([args.runner] if args.runner else []) + [str(executable), str(work)]
        subprocess.run(invocation, check=True, timeout=20)
