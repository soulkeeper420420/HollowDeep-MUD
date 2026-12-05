#!/usr/bin/env python3
"""Build and activate the deed and ranking update on the current native game."""
import argparse
import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("party_release", ROOT / "deploy/stage-party-clans.py")
party = importlib.util.module_from_spec(spec)
spec.loader.exec_module(party)

BASELINE = "dc0a18d34336c06a52529b544909334a1a7dfdb76b015954840c0fd78c907754"
NEW_SOURCES = ("hollowdeep_social.c", "hollowdeep_social.h", "hd_clan_deed_store.inc")
TARGETS = {f"src_3.00/{name}" for name in
           ("Makefile", "creature.c", "hd_player_store.c", "frp.new", *NEW_SOURCES)}
TARGETS |= {"help/help.240", "help/help.241"}

def stage(world, output):
    if world in output.resolve().parents or output.exists():
        raise RuntimeError("Expected a new output directory outside the live world")
    baseline = {name: party.hash_at(world, name) for name in sorted(TARGETS)}
    if baseline["src_3.00/frp.new"] != BASELINE or baseline["src_3.00/hd_clan_deed_store.inc"] is not None:
        raise RuntimeError("Live binary or deed receipt source differs from the reviewed baseline")
    output.mkdir(mode=0o700)
    live_source = world / "src_3.00"
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    for path in live_source.iterdir():
        if path.name == "Makefile" or path.suffix in (".c", ".h", ".inc", ".S"):
            data = party.support.regular(path)
            if b"ffffffffffffffffffffffffffffff85" in data:
                raise RuntimeError("The native deed receipt slot is already reserved")
            (source / path.name).write_bytes(data)
    for name in NEW_SOURCES:
        shutil.copyfile(party.EXTENSIONS / name, source / name)

    def edit(name, anchor, replacement):
        path = source / name
        path.write_bytes(party.replace(path.read_bytes().decode("latin1"), anchor, replacement).encode("latin1"))

    edit("Makefile", "OBJECTS += hollowdeep_social.o",
         "CFLAGS += -DHD_CLAN_NATIVE_DEEDS\nOBJECTS += hollowdeep_social.o")
    edit("creature.c", "obj_ptr->value = hd_bonus_gold(crt_ptr->gold);",
         "obj_ptr->value = hd_party_gold(&party, crt_ptr->gold, hd_bonus_gold(crt_ptr->gold));")
    edit("hd_player_store.c", '#include "hd79_ad_spawn_journal.h"',
         '#include "hd79_ad_spawn_journal.h"\n#include "hollowdeep_social.h"')
    edit("hd_player_store.c", "        || !strcmp(claim, HD79_AD_SPAWN_JOURNAL_ID)",
         "        || !strcmp(claim, HD79_AD_SPAWN_JOURNAL_ID)\n        || !strcmp(claim, HD_CLAN_DEED_ID)")
    edit("hd_player_store.c", '#include "hd79_ad_buy_horse.inc"',
         '#include "hd79_ad_buy_horse.inc"\n#include "hd_clan_deed_store.inc"')

    (output / "help").mkdir(mode=0o700)
    for name in ("help.240", "help.241"):
        shutil.copyfile(party.EXTENSIONS / name, output / "help" / name)
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(name + "=1" for name in party.FLAGS), "frp.new"],
                       check=True, stdout=log, stderr=subprocess.STDOUT, timeout=180)
    binary = party.support.regular(source / "frp.new")
    extra = {"hd_clan_deed_read", "hd_clan_deed_purchase", "hd_party_gold"}
    if not binary.startswith(b"\x7fELF\x01") or any(marker in binary for marker in
            (b"adfixture", b"hd79_ad_four_store_test_award", b"HD79_AD_SPAWN_FAIL")):
        raise RuntimeError("Native executable format or fixture guard failed")
    if party.symbols(source / "frp.new") != party.symbols(live_source / "frp.new") | extra:
        raise RuntimeError("Unexpected native symbol change")
    if any(party.hash_at(world, key) != digest for key, digest in baseline.items()):
        raise RuntimeError("Live files changed while staging")
    manifest = {"baseline": baseline, "candidate": {key: party.hash_at(output, key) for key in sorted(TARGETS)}}
    data = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(data)
    print("PRIVATE CLAN DEEDS CANDIDATE", party.support.digest(data), flush=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--apply", nargs=2, metavar=("TESTED_SHA256", "REVIEWED_HELPERS"))
    args = parser.parse_args()
    if not args.apply:
        stage(args.world.resolve(strict=True), args.output)
        return
    checksum, helpers = args.apply
    if not re.fullmatch("[a-f0-9]{64}", checksum):
        parser.error("Supply the checksum verified by the private native replay")
    party.activate(args.output, checksum, Path(helpers), targets=TARGETS,
                   baseline_binary=BASELINE, journal="clan-deeds", allow_existing_clans=True)

if __name__ == "__main__":
    main()
