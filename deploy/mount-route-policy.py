#!/usr/bin/env python3
"""Prepare a narrow native mount-route source transformation, never activate it.

The input must already contain the reviewed ordinary room/exit policy hooks
and the native atomic home store. Explicitly reviewed full predecessor
inventory and private replay remain mandatory for staging or installation.
"""
import argparse
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MODULES = ("command2.c", "command6.c")
STORE = "hd_home_store.inc"


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError("Unexpected mount-route integration anchor: " + old[:100])
    return text.replace(old, new, 1)


def transform(snapshot):
    updated = dict(snapshot)
    header = (ROOT / "engine/extensions/hd_flags.h").read_text()
    probe = (HERE / "mount-route-state.inc").read_text()
    if "hd_player_store.c" not in snapshot or STORE not in snapshot:
        raise RuntimeError("Private native mount-aware character store is required")
    store = snapshot[STORE].decode("latin-1")
    if ("int hd_home_travel_ready(" not in store or "hd79_ad_four_snapshot(" not in store or
            "hd_mount_route_state(" in store or
            '#include "hd_home_store.inc"' not in snapshot["hd_player_store.c"].decode("latin-1")):
        raise RuntimeError("The reviewed atomic home/mount store is required")
    updated[STORE] = (store.rstrip() + "\n\n" + probe).encode("latin-1")
    for name, edge in (("command2.c", "xp->ext"), ("command6.c", "ext_ptr")):
        text = snapshot[name].decode("latin-1")
        anchor = ("int policy = hd_route_status(ply_ptr->parent_rom->rom_num, "
                  + edge + "->name, sizeof " + edge + "->name, " + edge + "->room);")
        replacement = ("int policy = hd_route_checked(ply_ptr->parent_rom->rom_num, "
                       + edge + "->name, sizeof " + edge + "->name, " + edge +
                       "->room, hd_mount_route_state, ply_ptr);")
        if "hd_mount_route_state(" in text:
            raise RuntimeError("Mount route policy already installed")
        text = replace_once(text, anchor, replacement)
        declaration = "extern int hd_mount_route_state(void *);\n"
        text = replace_once(text, '#include "mstruct.h"', '#include "mstruct.h"\n' + declaration)
        updated[name] = text.encode("latin-1")
    # Native revisions can inline the flag bank header in the help/bounty
    # modules. This transform deliberately requires a single shared, reviewed
    # header for room/exit policy. An inlined revision needs reconciliation,
    # rather than a blind replacement that could change unrelated flags.
    if any('#include "hd_flags.h"' not in updated[name].decode("latin-1") for name in MODULES):
        raise RuntimeError("Native route hooks must use the reviewed shared flag header")
    if "hd_flags.h" not in snapshot or b"HD_ROOM_SANCTUARY" not in snapshot["hd_flags.h"]:
        raise RuntimeError("Review the room/exit and sanctuary predecessor first")
    updated["hd_flags.h"] = header.encode()
    return updated


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Private staged source directory, not a live realm")
    parser.add_argument("output", type=Path, help="Fresh directory for changed source files")
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    output = args.output.resolve()
    if output.exists() or output == source or source in output.parents:
        parser.error("Use a fresh directory outside the input source")
    paths = (*MODULES, STORE, "hd_player_store.c", "hd_flags.h")
    snapshot = {name: (source / name).read_bytes() for name in paths}
    changed = transform(snapshot)
    output.mkdir(mode=0o700, exist_ok=False)
    for name in paths:
        if changed[name] != snapshot[name]:
            (output / name).write_bytes(changed[name])
