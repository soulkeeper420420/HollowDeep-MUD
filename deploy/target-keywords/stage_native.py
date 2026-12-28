#!/usr/bin/env python3
"""Stage the reviewed public creature lookup fallback; never edit live data."""
import argparse
import hashlib
from pathlib import Path
import shutil
import tempfile
import json
import os

HERE = Path(__file__).resolve().parent
PINNED = {
    "creature.c": "fece7657bd1bc16e2ba8e46779ba79dfcd52cb8a6f89acbfd3dcecfa64a573eb",
    "mtype.h": "d6345f8a4b63c7c7b6f33bc699daadd1f75e2a28a9f75ac61044fe5e95943a22",
    "mstruct.h": "0b88d8b0510692c6839fd24226251f09b1f612cb7a3433a5a8eba915886bcfda",
    "room.c": "8aa468aae2b68696165a176ea83f997ac58e6d6049cc0cfe9f7e3462118bc625",
    "player.c": "b655d1b85b3513f2a5122a9a2bb2fc179908c898d87a45e2eaee0b16f8f748fa",
    "command5.c": "f96d28cfa3e00acbc1042f387ae634afcb31fe3dd033a65b159c24b59d6d6752",
    "command2.c": "9a0fdbf44541cabadcb971a7297510bc0cea329c19ec58b912f2e096f8c01d70",
    "combat.c": "fd5c63641329e4bca9ee431a5a2adf0152450f3f155d71de2e01bfc677861287",
    "update.c": "e2be53ecef62627904e3fade7a740402cdf1cba1fe9173d2bcfd38c5d4d53bb3",
}
# The public cumulative Party Finder stage inserts death and tick hooks in
# creature/update, without changing the reviewed matching or visibility.
# These hashes are separate from the original baseline, not arbitrary aliases.
CUMULATIVE = {
    "creature.c": "10f67881ee9348e760e4dc595d5ec92a9983a5b8ed654c8cd0414077c3ac91e1",
    "update.c": "ddc2e6f5fc2fbceff2e948be889eb7e3f3477a19713e583f400080729ae6989a",
}
SUPPORT = "monster_keyword.inc"

def sha(content):
    return hashlib.sha256(content).hexdigest()

def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Expected exactly one reviewed creature lookup anchor")
    return text.replace(old, new, 1)

def transform(raw):
    mode = "public-original"
    pairs = {name: sha(raw[name]) if name in raw else None for name in PINNED}
    if pairs != PINNED:
        if not CUMULATIVE or pairs != {**PINNED, **CUMULATIVE}:
            raise ValueError("Unknown native predecessor; review creature lookup, visibility and combat call paths")
        mode = "public-party-finder"
    if SUPPORT in raw or "Makefile" not in raw:
        raise ValueError("Require unstaged source and its Makefile")
    original = raw["creature.c"].decode("latin-1")
    # Preserve the actual native lookup loop and EQUAL macro byte for byte.
    changed = once(original, "creature *find_crt(ply_ptr, first_ct, str, val)",
                   '#include "monster_keyword.inc"\n\ncreature *find_crt(ply_ptr, first_ct, str, val)')
    changed = once(changed, "    if(found)\n        return(cp->crt);\n    else\n        return(0);",
                   "    if(found)\n        return(cp->crt);\n    if(match == 0)\n        return hd_monster_firstword_fallback(ply_ptr, first_ct, str, val);\n    return(0);")
    makefile = raw["Makefile"].decode("latin-1")
    if "monster_keyword.inc" in makefile or "creature.o" not in makefile:
        raise ValueError("Unknown creature build dependency")
    result = dict(raw)
    result["creature.c"] = changed.encode("latin-1")
    result[SUPPORT] = (HERE / SUPPORT).read_bytes()
    result["Makefile"] = (makefile + "\n# First-word target fallback\ncreature.o: monster_keyword.inc\n").encode("latin-1")
    return mode, result

def stage(source, output):
    source = source.resolve(strict=True)
    output = output.absolute()
    if not source.is_dir() or source == output or source in output.resolve().parents or output.exists() or output.is_symlink():
        raise ValueError("Require a new source-only output directory, outside the source")
    if not output.parent.is_dir():
        raise ValueError("Output parent must exist")
    raw = {}
    for p in source.iterdir():
        if p.name != "Makefile" and p.suffix not in (".c", ".h", ".inc"):
            continue
        if p.is_symlink() or not p.is_file():
            raise ValueError(f"Not a regular source: {p.name}")
        raw[p.name] = p.read_bytes()
    mode, result = transform(raw)
    changes = {name: {"before": sha(raw[name]) if name in raw else None, "after": sha(content)}
               for name, content in result.items() if raw.get(name) != content}
    pending = Path(tempfile.mkdtemp(prefix=".monster-keywords-", dir=output.parent))
    try:
        for name, raw_bytes in result.items():
            (pending / name).write_bytes(raw_bytes)
        (pending / "monster-keyword-stage.json").write_text(json.dumps({"scope": "source-only", "predecessor": mode, "changes": changes}, indent=2) + "\n")
        if output.exists() or output.is_symlink():
            raise ValueError("Output unexpectedly exists")
        os.rename(pending, output)
    finally:
        if pending.exists():
            shutil.rmtree(pending)
    return changes

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        changes = stage(args.source, args.output)
    except (OSError, ValueError) as e:
        parser.exit(1, f"Staging refused: {e}\n")
    print(f"Monster-keyword fallback staged {len(changes)} source changes only.")
