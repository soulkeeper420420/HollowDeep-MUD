#!/usr/bin/env python3
"""Build the party and clans update from the verified live mount-era source."""
import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTENSIONS = ROOT / "engine/extensions"
SOURCE_NAMES = ("Makefile", "global.c", "creature.c", "hollowdeep_staff.c",
                "hollowdeep_social.c", "hollowdeep_social.h")
TARGETS = {f"src_3.00/{name}" for name in (*SOURCE_NAMES, "frp.new")} | {"help/help.240", "help/help.241"}
FLAGS = """
NECROMANCER_PLAYTEST DEITY_PLAYTEST CORPSE_PLAYTEST PET_STORE_PLAYTEST PET_RUNTIME_PLAYTEST WARLOCK_PLAYTEST
STATUS_ANSI_PLAYTEST STATUS_HUD_PLAYTEST BREATH_STORE_PLAYTEST BREATH_MOVE_CHECKPOINT_TEST
BREATH_TRAVEL_PLAYTEST REST_BREATH_PLAYTEST MOUNT_STORE_PLAYTEST MOUNT_ACTION_PLAYTEST MOUNT_COMMAND_PLAYTEST
MOUNT_STABLECHECK_PLAYTEST MOUNT_PRESENCE_STORE_PLAYTEST MOUNT_TRIPLE_COMMAND_PLAYTEST MOUNT_WORLD_IDENTITY_PLAYTEST
MOUNT_LIFECYCLE_PLAYTEST MOUNT_TRUSTED_SPAWN_PLAYTEST MOUNT_AD_PRIVATE_FLEET MOUNT_AD_DEATH_GATE MOUNT_AD_FOUR_STORE
MOUNT_AD_COMBAT_DEATH MOUNT_AD_AUTH_ACTION MOUNT_AD_ACTION_CAS MOUNT_AD_CREATURE_ACTION MOUNT_AD_PLAYER_ACTION
""".split()
spec = importlib.util.spec_from_file_location("native_release_helpers", ROOT / "deploy/kista-entrance.py")
support = importlib.util.module_from_spec(spec)
spec.loader.exec_module(support)

def replace(text, before, after):
    if text.count(before) != 1:
        raise RuntimeError(f"Unexpected native source anchor: {before!r}")
    return text.replace(before, after, 1)

def hash_at(world, relative):
    file = world / relative
    if file.exists() or file.is_symlink():
        return support.digest(support.regular(file))
    return None

def symbols(binary):
    data = subprocess.check_output(["nm", "-g", "--defined-only", str(binary)], text=True)
    return {row.split()[-1] for row in data.splitlines() if len(row.split()) >= 3}

def stage(world, output):
    if world in output.resolve().parents or output.exists():
        raise RuntimeError("Expected a new output directory outside the live world")
    baseline = {name: hash_at(world, name) for name in sorted(TARGETS)}
    if baseline["src_3.00/frp.new"] != support.ACTIVE_BINARY:
        raise RuntimeError("Live native executable differs from the reviewed baseline")
    if any(baseline[key] is not None for key in TARGETS if "hollowdeep_social." in key or key.startswith("help/")):
        raise RuntimeError("A new clan source or help file already exists")
    output.mkdir(mode=0o700)
    native_source = world / "src_3.00"
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    for path in native_source.iterdir():
        if path.name == "Makefile" or path.suffix in (".c", ".h", ".inc", ".S"):
            (source / path.name).write_bytes(support.regular(path))
    for name in ("hollowdeep_social.c", "hollowdeep_social.h"):
        shutil.copyfile(EXTENSIONS / name, source / name)

    def patch(name, transform):
        file = source / name
        file.write_bytes(transform(file.read_bytes().decode("latin1")).encode("latin1"))

    def commands(text):
        if re.search(r'\{\s*"[^"]+"\s*,\s*(240|241)\s*,', text):
            raise RuntimeError("Clan command numbers are already in use")
        text = replace(text, '#include "hollowdeep_help.h"',
                       '#include "hollowdeep_help.h"\n#include "hollowdeep_social.h"')
        anchor = '\t{ "skills", 97, skills },'
        return replace(text, anchor, anchor + '\n\t{ "hclan", 240, hclan },\n\t{ "hparty", 241, hparty },')

    def rewards(text):
        text = replace(text, '#include "hollowdeep_bonus.h"',
                       '#include "hollowdeep_bonus.h"\n#include "hollowdeep_social.h"')
        anchor = '    if(crt_ptr->type == MONSTER) {\n#ifdef HD_CORPSE_PLAYTEST'
        text = replace(text, anchor, '    if(crt_ptr->type == MONSTER) {\n'
                       '        struct hd_party_rewards party;\n        hd_party_begin(crt_ptr, &party);\n'
                       '#ifdef HD_CORPSE_PLAYTEST')
        return replace(text, '                expdiv = (crt_ptr->experience * ep->damage) /\n'
                       '                    MAX(crt_ptr->hpmax,1);\n'
                       '                expdiv = MIN(expdiv, crt_ptr->experience);\n'
                       '                expdiv = hd_bonus_xp(ply_ptr, expdiv);',
                       '                expdiv = hd_party_base_xp(crt_ptr, ep);\n'
                       '                expdiv = hd_party_xp(&party, ply_ptr, expdiv, hd_bonus_xp(ply_ptr, expdiv));')

    def storage(text):
        old = 'strcmp(name, "builders.db") && strcmp(name, "bonus.db")'
        if text.count(old) != 2:
            raise RuntimeError("Unexpected native sidecar allowlist")
        return text.replace(old, old + ' && strcmp(name, "clans.db")')

    patch("global.c", commands)
    patch("creature.c", rewards)
    patch("hollowdeep_staff.c", storage)
    patch("Makefile", lambda text: replace(text, 'frp.new: $(OBJECTS)',
                                          'OBJECTS += hollowdeep_social.o\n\nfrp.new: $(OBJECTS)'))

    help_dir = output / "help"
    help_dir.mkdir(mode=0o700)
    for name in ("help.240", "help.241"):
        shutil.copyfile(EXTENSIONS / name, help_dir / name)
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source), *(name + "=1" for name in FLAGS), "frp.new"],
                       check=True, stdout=log, stderr=subprocess.STDOUT, timeout=180)
    candidate = source / "frp.new"
    binary = support.regular(candidate)
    added = {"hparty", "hclan", "hd_party_begin", "hd_party_base_xp", "hd_party_xp"}
    if not binary.startswith(b"\x7fELF\x01") or any(marker in binary for marker in
            (b"adfixture", b"hd79_ad_four_store_test_award", b"HD79_AD_SPAWN_FAIL")):
        raise RuntimeError("Candidate executable format or fixture guard failed")
    if symbols(candidate) != symbols(native_source / "frp.new") | added:
        raise RuntimeError("Native public symbols differ outside the five new party and clan symbols")
    if any(hash_at(world, name) != expected for name, expected in baseline.items()):
        raise RuntimeError("Live source changed while staging")
    raw = (json.dumps({"baseline": baseline, "candidate": {name: hash_at(output, name) for name in sorted(TARGETS)}},
                      sort_keys=True, indent=2) + "\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print("PRIVATE PARTY CLANS CANDIDATE", support.digest(raw), flush=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    stage(args.world.resolve(strict=True), args.output)

if __name__ == "__main__":
    main()
