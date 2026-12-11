#!/usr/bin/env python3
"""Exercise the home command/access boundary with the actual native parser."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--source", type=Path, required=True)
parser.add_argument("--cc", default=os.environ.get("CC", "cc"))
parser.add_argument("--runner")
parser.add_argument("--sanitize", action="store_true")
parser.add_argument("--clan-halls", action="store_true")
args = parser.parse_args()
source = args.source.resolve()
root = Path(__file__).resolve().parents[1]


def extract(pattern, text):
    found = re.search(pattern, text, re.M | re.S)
    if not found:
        raise ValueError("Reviewed native parser/enemy boundary missing")
    return found.group()


globals_c = (source / "global.c").read_text(encoding="latin-1")
commands_c = (source / "command1.c").read_text(encoding="latin-1")
creature_c = (source / "creature.c").read_text(encoding="latin-1")
native = '#include "mstruct.h"\n#include <string.h>\n#include <ctype.h>\n#include <stdlib.h>\n'
native += extract(r'^char\s+article\[.*?= \{.*?\};', globals_c) + "\n"
native += extract(r'^void parse\(str, cmnd\).*?^\}', commands_c) + "\n"
native += extract(r'^int is_enm_crt\(.*?^\}', creature_c) + "\n"

with tempfile.TemporaryDirectory(prefix="hollowdeep-home-runtime-") as temporary:
    work = Path(temporary)
    (work / "native.c").write_text(native)
    (work / "hd_player_store.h").write_text(
        '#ifndef HOME_RUNTIME_STORE_H\n#define HOME_RUNTIME_STORE_H\n'
        '#include "mstruct.h"\n#define HD_STORE_OK 0\n#define HD_STORE_FAILURE (-1)\n'
        '#define HD_STORE_UNCERTAIN (-2)\n'
        'int hd_store_save_live_player(const char *, creature *);\n#endif\n')
    flags = ["-std=gnu99", "-I", str(work), "-I", str(source), "-I", str(root / "extensions")]
    if args.sanitize:
        flags += ["-g", "-O1", "-fsanitize=address,undefined", "-fno-omit-frame-pointer"]
    native_object = work / "native.o"
    subprocess.run([args.cc, *flags, "-c", str(work / "native.c"), "-o", str(native_object)], check=True)
    for enabled in (False, True):
        label = "native" if enabled else "portable"
        strict = [*flags, "-Wall", "-Wextra", "-Werror", "-Dtime=home_runtime_time"]
        if enabled:
            strict += ["-DHD74_PRIVATE_NATIVE", "-DHD_HOME_NATIVE"]
            if args.clan_halls:
                strict += ["-DHD_CLAN_HALLS"]
        module = work / f"home-{label}.o"
        executable = work / f"home-{label}"
        subprocess.run([args.cc, *strict, "-c", str(root / "extensions/hollowdeep_home.c"), "-o", str(module)], check=True)
        subprocess.run([args.cc, *strict, str(root / "tests/home_runtime_test.c"), str(module), str(native_object), "-o", str(executable)], check=True)
        subprocess.run(([args.runner] if args.runner else []) + [str(executable)], check=True, timeout=30)
