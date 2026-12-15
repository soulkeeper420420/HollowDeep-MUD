#!/usr/bin/env python3
"""Build the real native reward and Bestiary hooks in a disposable stock realm.

Public CI cannot reproduce the retained private engine. The same reviewed
collection code and native death/command hooks are compiled together here
to exercise actual game commands, combat, drops and restart. No private
receipt or installation candidate is written.
"""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

import bestiary_hooks
import hunt_hooks
import outskirts_book_hooks
import rarity_hooks
import replay_outskirts as routes
from replay_outskirts_combined import Collections
from test_oceancrest_outskirts import coast, manage, verify


def install_test_hooks(source):
    # Prepare_archive already installs the stock-compatible native party
    # reward hook. Insert the same collection code once, before party reward
    # distribution (while the monster and damage records still exist).
    # The private engine instead uses the reviewed artifact-death anchor.
    creature=source/"creature.c"
    original=creature.read_text(encoding="latin1")
    if "coast_drop(" in original:
        raise ValueError("Portable realm unexpectedly contains the old coast hook")
    anchor='#include "mextern.h"'
    death='        hd_party_begin(crt_ptr, &party);'
    snippet=(coast.HERE/"oceancrest_loot.inc").read_text()
    for hook in (rarity_hooks,hunt_hooks,bestiary_hooks,outskirts_book_hooks):
        snippet=hook.patch("creature.c",snippet)
    text=rarity_hooks.once(original,anchor,anchor+"\n"+snippet)
    text=rarity_hooks.once(text,death,death+"\n        coast_drop(crt_ptr, att_ptr);")
    creature.write_text(text,encoding="latin1")

    table=source/"global.c"
    original=table.read_text(encoding="latin1")
    text=bestiary_hooks.patch("global.c",original)
    text=outskirts_book_hooks.patch("global.c",text)
    table.write_text(text,encoding="latin1")
    print("PASS: exact old/new Bestiary and corpse reward functions inserted into portable native command and death paths",flush=True)


def run(archive,cc):
    with tempfile.TemporaryDirectory(prefix="outskirts-combined-portable-") as tmp:
        folder=Path(tmp)
        world=manage.prepare_archive(archive.resolve(strict=True),folder/"world","Realmkeeper")
        files,manifest=verify(world,folder,cc)
        for relative,data in files.items():
            (world/relative).write_bytes(data)
        source=world/"src_3.00"
        install_test_hooks(source)
        subprocess.run([sys.executable,str(coast.HERE.parent/"engine/manage.py"),
                        "build","--work",str(world),"--cc",cc],check=True,timeout=240)
        reader=folder/"trail-reader"
        subprocess.run([cc,"-m32","-std=gnu99","-DTRAIL_REPLAY","-I",str(source),
                        str(coast.HERE/"oceancrest-native-records.c"),str(source/"compress.o"),
                        "-o",str(reader)],check=True,timeout=30)
        # This fresh unprivileged portable world needs no root ownership
        # changes. The private replay retains its uid 65534 chroot ownership.
        collection=Collections(world,owner_uid=None)
        try:
            with (folder/"engine.log").open("wb") as log:
                routes.play(world,manifest,reader,log,isolation=None,combat=True,
                            observe=collection.observe)
            collection.finish()
        except Exception:
            print((folder/"engine.log").read_text(errors="replace")[-5000:],flush=True)
            raise
        print("PASS: portable native world, actual kills, personal Bestiary, loot, old book and respawn persisted; no private receipt issued",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive",type=Path,required=True)
    parser.add_argument("--cc",default="gcc")
    args=parser.parse_args()
    run(args.archive,args.cc)
