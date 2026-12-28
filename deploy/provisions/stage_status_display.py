#!/usr/bin/env python3
"""Stage read-only hunger/thirst displays against a reviewed native source.
Only emits command4.c and an input/output SHA manifest in a new directory.
It does not replace a native binary, modify a realm, or invoke the game.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re


def once(text, before, after):
    if text.count(before) != 1:
        raise ValueError("missing or duplicate native display anchor: " + before)
    return text.replace(before, after, 1)


def transform(raw):
    source = raw.decode("latin-1")
    if "hd_provision_show" in source:
        raise ValueError("existing survival display hook; inspect before staging")
    include = '#include "provision_native.h"'
    if source.count(include) > 1:
        raise ValueError("duplicate provision header")
    if include not in source:
        source = once(source, '#include "mextern.h"', '#include "mextern.h"\n'+include)
    health = re.search(r"^int health\(ply_ptr, cmnd\)\s*\n.*?^\}", source, re.M | re.S)
    info = re.search(r"^int info\(ply_ptr, cmnd\)\s*\n.*?^\}", source, re.M | re.S)
    if not health or not info or health.end() >= info.start():
        raise ValueError("unrecognized native health/information command bodies")
    # Preserve the original health/score text and the blindness early return.
    score = health.group()
    if "Hit Points" not in score or "Magic Points" not in score or "Gold Pieces" not in score:
        raise ValueError("unrecognized native score display")
    tail = re.search(r"(?m)^(\s*)return\(0\);\s*\n\}$", score)
    if not tail or score.count("return(0);") != 2 or "PBLIND" not in score:
        raise ValueError("unrecognized normal or blind score exit")
    updated_score = score[:tail.start()] + tail.group(1) + "hd_provision_show(ply_ptr);\n" + tail.group()
    sheet = info.group()
    # The original and previously released HollowDeep sheet use separate exact
    # anchors. Never insert into info_2, staff *info, or the spell page.
    anchors = ('hd_sheet_section(fd, "Proficiencies");', 'print(fd, "Proficiencies:\\n");')
    matching = [a for a in anchors if sheet.count(a)==1]
    if len(matching)!=1 or sheet.count("F_SET(ply_ptr, PREADI);")!=1 or sheet.index(matching[0])>sheet.index("F_SET(ply_ptr, PREADI);"):
        raise ValueError("unrecognized native character sheet/pager anchor")
    if "Hit Points" not in sheet or "Magic Points" not in sheet:
        raise ValueError("unrecognized native sheet vitality section")
    # In the private sheet variant preserve the exact deployed sheet-body
    # include (its regression fixture checks bytes). Append before the pager.
    insert = "F_SET(ply_ptr, PREADI);" if matching[0].startswith("hd_sheet_section") else matching[0]
    updated_sheet = once(sheet, insert, "hd_provision_show(ply_ptr);\n    "+insert)
    source = source[:info.start()] + updated_sheet + source[info.end():]
    source = source[:health.start()] + updated_score + source[health.end():]
    return source.encode("latin-1")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def stage(input_path, output_path, expected):
    inp = Path(input_path).resolve(strict=True)
    out = Path(output_path).absolute()
    if out.exists() or inp.parent == out.resolve() or inp.parent in out.resolve().parents:
        raise ValueError("new output directory required outside input source")
    if not inp.is_file() or Path(input_path).is_symlink():
        raise ValueError("regular native command4.c required")
    raw=inp.read_bytes()
    if not re.fullmatch("[a-f0-9]{64}",expected) or sha(raw)!=expected:
        raise ValueError("reviewed native source checksum mismatch")
    result=transform(raw)
    out.mkdir(mode=0o700)
    (out/"command4.c").write_bytes(result)
    (out/"manifest.json").write_text(json.dumps({"input_sha256":sha(raw),"output_sha256":sha(result)},indent=2)+"\n")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command4",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--expected-sha256",required=True)
    args=parser.parse_args()
    stage(args.command4,args.output,args.expected_sha256)
