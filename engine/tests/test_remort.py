#!/usr/bin/env python3
"""Exercise remort commands with the real native parser/reset math and controlled saves."""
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
source = args.source.resolve()
root = Path(__file__).resolve().parents[1]
if not (source / 'mstruct.h').is_file():
    parser.error('--source must contain the original/prepared native headers')
global_c = (source / 'global.c').read_text(encoding='latin-1')
player_c = (source / 'player.c').read_text(encoding='latin-1')
command_c = (source / 'command1.c').read_text(encoding='latin-1')
creature_c = (source / 'creature.c').read_text(encoding='latin-1')


def extract(pattern, text, label):
    found = re.search(pattern, text, re.S | re.M)
    if not found:
        raise ValueError(f'Native {label} was not found')
    return found.group(0)


# These are the actual legacy functions/tables, not copies of the remort
# implementation. In particular, native parse() strips articles and numbers
# and truncates token strings while preserving the original command.fullstr.
tables = [extract(r'^struct \{\s*short\s+hpstart;.*?\} class_stats\[\d+\] = \{.*?^\};', global_c, 'class stats')]
for name, kind in (('bonus', 'int'), ('level_cycle', 'short'), ('thaco_list', 'short'), ('article', 'char')):
    tables.append(extract(r'^' + kind + r'\s+' + name + r'\[.*?= \{.*?\};', global_c, name))
functions = [extract(r'^void parse\(str, cmnd\).*?^\}', command_c, 'parser')]
functions.append(extract(r'^int is_enm_crt\(.*?^\}', creature_c, 'enemy lookup'))
for name, kind in (('up_level', 'void'), ('compute_ac', 'void'), ('compute_thaco', 'void'),
                   ('mod_profic', 'int'), ('profic', 'int')):
    functions.append(extract(r'^' + kind + ' ' + name + r'\(.*?^\}', player_c, name))
item_header = '#include "hd_item_flags.h"\n' if 'hi_armor(' in '\n'.join(functions) else ''
native_source = ('#include "mstruct.h"\n' + item_header + '#include <ctype.h>\n#include <stdio.h>\n'
                 '#include <stdlib.h>\n#include <string.h>\n'
                 'int profic(creature *, int);\nint mod_profic(creature *);\n' +
                 '\n'.join(tables + functions) + '\n')

with tempfile.TemporaryDirectory(prefix='hollowdeep-remort-test-') as temporary:
    work = Path(temporary)
    (work / 'hd_player_store.h').write_text(
        '#ifndef REMORT_TEST_STORE_H\n#define REMORT_TEST_STORE_H\n'
        '#include "mstruct.h"\n'
        '#define HD_STORE_OK 0\n#define HD_STORE_FAILURE (-1)\n#define HD_STORE_UNCERTAIN (-2)\n'
        '#endif\n'
    )
    (work / 'hd74_xp.h').write_text(
        '#ifndef REMORT_TEST_XP_H\n#define REMORT_TEST_XP_H\n'
        '#define HD74_LEVEL_CAP 60\n'
        'int hd74_verified_remorts(const char *name);\n'
        'long hd74_xp_for_life_next(int level, int remorts);\n'
        'int hd74_training_cost_for_remorts(int level, int remorts, long *xp, long *gold);\n'
        '#endif\n'
    )
    native_path = work / 'native-reset.c'
    native_path.write_text(native_source)
    native_object = work / 'native-reset.o'
    flags = ['-std=gnu99', '-I', str(work), '-I', str(source), '-I', str(root / 'extensions')]
    if args.sanitize:
        flags += ['-g', '-O1', '-fsanitize=address,undefined', '-fno-omit-frame-pointer']
    subprocess.run([args.cc, *flags, '-c', str(native_path), '-o', str(native_object)], check=True)
    for native in (False, True):
        label = 'native' if native else 'portable'
        module = work / f'remort-{label}.o'
        executable = work / f'remort-{label}'
        strict = [*flags, '-Wall', '-Wextra', '-Werror', '-Dtime=remort_test_time']
        if native:
            strict.append('-DHD74_PRIVATE_NATIVE')
        subprocess.run([args.cc, *strict, '-c', str(root / 'extensions/hollowdeep_remort.c'),
                        '-o', str(module)], check=True)
        symbols = subprocess.check_output(['nm', '-g', '--defined-only', str(module)], text=True)
        exported = {row.split()[-1] for row in symbols.splitlines() if row.split()}
        compiler_helpers = {name for name in exported if re.fullmatch(
            r'__x86\.get_pc_thunk\.(?:ax|bx|cx|dx|si|di|bp)', name)}
        assert exported - compiler_helpers == {'hd_remort_build_reset', 'hd_remort', 'hd_remort_progress',
                                                'hd_remort_pending_reload', 'hd_remort_blocks_save',
                                                'hd_remort_forget'}, exported
        subprocess.run([args.cc, *strict, str(root / 'tests/remort_test.c'), str(module),
                        str(native_object), '-o', str(executable)], check=True)
        invocation = ([args.runner] if args.runner else []) + [str(executable)]
        subprocess.run(invocation, check=True, timeout=25)
