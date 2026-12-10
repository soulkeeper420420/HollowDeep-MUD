#!/usr/bin/env python3
"""Stage the reviewed remort release without replacing live-only game systems.

Historical adapters and activation-helper pins are unchanged. Missing or
changed reviewed inputs stop staging. Only the exact privately replayed
manifest may be activated.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[1]
PARENT = "bd166f4c0d2132d4703bf87d167b3971a3453027"
BASELINE_BINARY = "b78681e8d2335749e31965db53996d3189f31e7c2e8848eceafbf48316dc1a8f"
BINARY = "src_3.00/frp.new"
FORMAT = "hollowdeep-remort-progression-v1"
NEW_MODULES = ("hollowdeep_remort.c", "hollowdeep_remort.h",
               "hd_remort_store.inc", "hd_remort_store.h")
PUBLIC_DIFF_MODULES = ("hollowdeep.c",)
PATCHED_MODULES = ("global.c", "Makefile", "hd_player_store.c", "io.c", "player.c", "command1.c",
                   "atomic_player_snapshot.c", "hd_necro_skeleton.c", "hd_conjure_runtime.c",
                   "hollowdeep_help.c", *PUBLIC_DIFF_MODULES)
HELP_NAMES = ("help.201", "help.243", "help.85", "help.46")
NEW_HELP_NAMES = ("help.201", "help.243")
ROOM_PATH = "rooms/r02048"
ROUTE_PATHS = {"rooms/r02034", "rooms/r02047", ROOM_PATH}
TARGETS = {BINARY, ROOM_PATH,
           *(f"src_3.00/{name}" for name in NEW_MODULES + PATCHED_MODULES),
           *(f"help/{name}" for name in HELP_NAMES)}
NEW_TARGETS = {*(f"src_3.00/{name}" for name in NEW_MODULES),
               *(f"help/{name}" for name in NEW_HELP_NAMES)}
REVIEWED_PATHS = {f"engine/extensions/{name}"
                  for name in (*NEW_MODULES, *PUBLIC_DIFF_MODULES, "hollowdeep_help.c", *HELP_NAMES)}
BUILDER_PATH = "engine/bard_trainer.py"
PREVIOUS_JOURNAL = Path("/etc/hollowdeep/class-progression.json")
PREVIOUS_PAYLOAD_SHA256 = "67a45eebdf01572212be7b8f5ac33e7aba852ab9950ab027e17f76590df6069d"
HELP_PROGRESSION_LINE = b"Progression: hclass progress | hclass trainer | hprogress | remort status\\n"
HELP_BANNER_END = b"This index lists registered commands and aliases; each command enforces its requirements.\\n"
NATIVE_HELP_BANNER_PREFIX = b"Skills: skills | Staff/building: dmcommands | Rules: help policy\\n"

# These whole-file pins refer to the checked current private source, not to the
# older portable source kit. An incomplete configuration stops every stage or
# apply operation before files are created or activation is delegated.
LIVE_SOURCE_SHA256 = {
    "global.c": "a1a65b22216dd59be36675f5c6806c4a810208a42f1ebdf368da27202cac4c2a",
    "Makefile": "8fb1dbbc6e3bbf9c30237942132a87fae9edfdefa81064b4314185976a119081",
    "hd_player_store.c": "aad0bd2206fb8c4da40530003b1c91e01e649db8d57282702a868f9b63dc4cc0",
    "io.c": "83c7f4a9a1cc2f33bb1c93a2419f27f3a846b9a384f91d5de16fd0888361e398",
    "player.c": "91a096ca6f12bdaaee555c5734b4d4748936f0ccba4a030a035b5f40678c392b",
    "command1.c": "678281576f81ffd1f2c594a96912ffb6b1528c87302d0fd6c7bcd70f84d5a333",
    "atomic_player_snapshot.c": "20f570c93e84de1f5fb57d80556accd690ef1c23600641e4df25f69e5bf9bfa2",
    "hollowdeep.c": "7e1aa64fab6b8775a4f6cbd5e4d0d238c643349af1a0f1eddeb67162bc1afe5c",
    "hollowdeep_help.c": "515204e892dae25090236d1e7ce54db63119c6960991a36639895381547233db",
    "hd_necro_skeleton.c": "f6be8cb97bcd22a411b458645ff31beb587c1af992787413cbf1f30b02492d62",
    "hd_conjure_runtime.c": "133e5f96b47e96ff82607d118586118af3d94a9fc9d01477a450e5f7fa54b3c5",
}
ROOM_BASELINE_SHA256 = "a95c9959b80f6db146105b6c94fd48c77a4ea91686098b210d7fd58307bd6d43"
ROUTE_BASELINE_SHA256 = {
    "rooms/r02034": "ae8484da0f3b8cfd06e86ac3c4a9ccb5d843af1999d2090814cf3092bdd51f15",
    "rooms/r02047": "9a1a319c3c429d681d80c2bf1bcba15d4a0e67731fda03e3eb999533397b67b0",
    ROOM_PATH: ROOM_BASELINE_SHA256,
}
CORE_REPLACEMENTS = {
    "io.c": (
        (b"\t\t\tuninit_ply(Ply[fd].ply);\n\t\t\tsave_ply(Ply[fd].ply->name, Ply[fd].ply);\n",
         b"\t\t\tuninit_ply(Ply[fd].ply);\n#ifdef HD74_PRIVATE_NATIVE\n"
         b"\t\t\tif (!hd_remort_pending_reload(Ply[fd].ply))\n#endif\n"
         b"\t\t\t\tsave_ply(Ply[fd].ply->name, Ply[fd].ply);\n"),
        (b"\tif(Numwaiting && Numplayers < MAXPLAYERS) {\n",
         b"#ifdef HD74_PRIVATE_NATIVE\n\thd_remort_forget(fd);\n#endif\n"
         b"\tif(Numwaiting && Numplayers < MAXPLAYERS) {\n"),
    ),
    "player.c": (
        (b"#ifdef HD_NECROMANCER_PLAYTEST\n\thd_necro_skeleton_logout(ply_ptr);\n#endif\n",
         b"#ifdef HD_NECROMANCER_PLAYTEST\n#ifdef HD74_PRIVATE_NATIVE\n"
         b"\tif (!hd_remort_pending_reload(ply_ptr))\n#endif\n"
         b"\t\thd_necro_skeleton_logout(ply_ptr);\n#endif\n"),
        (b"\tchar \till, prot = 1; \t/*character is prot in a pharm room */\n\n\tt = time(0);\n",
         b"\tchar \till, prot = 1; \t/*character is prot in a pharm room */\n\n"
         b"#ifdef HD74_PRIVATE_NATIVE\n\tif (hd_remort_pending_reload(ply_ptr)) return;\n#endif\n"
         b"\tt = time(0);\n"),
    ),
    "command1.c": (
        (b"#ifdef HD_PET_RUNTIME_PLAYTEST\n        hd_necro_skeleton_checkpoint_all();\n#endif\n",
         b"#ifdef HD_PET_RUNTIME_PLAYTEST\n#ifdef HD74_PRIVATE_NATIVE\n"
         b"        if (!Ply[fd].ply || !hd_remort_pending_reload(Ply[fd].ply))\n#endif\n"
         b"            hd_necro_skeleton_checkpoint_all();\n#endif\n"),
        (b"\thd79_rest_before_command(Ply[fd].ply,cmdlist[cmdno].cmdstr);\n",
         b"#ifdef HD74_PRIVATE_NATIVE\n"
         b'\tif (strcmp(cmdlist[cmdno].cmdstr, "remort") &&\n'
         b'\t    strcmp(cmdlist[cmdno].cmdstr, "rebirth") &&\n'
         b'\t    strcmp(cmdlist[cmdno].cmdstr, "hprogress"))\n#endif\n'
         b"\t\thd79_rest_before_command(Ply[fd].ply,cmdlist[cmdno].cmdstr);\n"),
    ),
    "hd_necro_skeleton.c": (
        (b"        checkpoint(session, &expired);\n    }\n    session->owner = NULL;\n",
         b"#ifdef HD74_PRIVATE_NATIVE\n"
         b"        if (!hd_remort_pending_reload(owner))\n#endif\n"
         b"            checkpoint(session, &expired);\n    }\n    session->owner = NULL;\n"),
    ),
    "hd_conjure_runtime.c": (
        (b"    sync_vitals(s);\n    destroy(s);\n    memset(s,0,sizeof *s);\n",
         b"#ifdef HD74_PRIVATE_NATIVE\n"
         b"    if (!hd_remort_pending_reload(owner))\n#endif\n"
         b"        sync_vitals(s);\n    destroy(s);\n    memset(s,0,sizeof *s);\n"),
    ),
}
ADDED_SYMBOLS = frozenset({"hd_remort", "hd_remort_progress", "hd_remort_build_reset",
                           "hd_remort_pending_reload", "hd_remort_forget", "hd_store_remort",
                           "hd_store_remort_read", "hd_remort_blocks_save"})
DISCONNECT_SYMBOL = "hd_remort_pending_reload"
FORBIDDEN_MARKERS = (b"adfixture", b"hd79_ad_four_store_test_award", b"HD79_AD_SPAWN_FAIL",
                     b"HOLLOWDEEP_SYNTHETIC_REMORT_REPLAY")

spec = importlib.util.spec_from_file_location("remort_previous_release", ROOT / "deploy/stage-class-progression.py")
previous = importlib.util.module_from_spec(spec)
spec.loader.exec_module(previous)
party = previous.party


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require_reviewed_configuration():
    if (set(LIVE_SOURCE_SHA256) != set(PATCHED_MODULES) or
            any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)
                for value in LIVE_SOURCE_SHA256.values()) or
            not isinstance(ROOM_BASELINE_SHA256, str) or
            not re.fullmatch(r"[0-9a-f]{64}", ROOM_BASELINE_SHA256) or
            set(ROUTE_BASELINE_SHA256) != ROUTE_PATHS or
            ROUTE_BASELINE_SHA256.get(ROOM_PATH) != ROOM_BASELINE_SHA256 or
            any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)
                for value in ROUTE_BASELINE_SHA256.values()) or
            set(CORE_REPLACEMENTS) != {"io.c", "player.c", "command1.c",
                                      "hd_necro_skeleton.c", "hd_conjure_runtime.c"} or
            any(not replacements for replacements in CORE_REPLACEMENTS.values()) or
            any(not isinstance(pair, tuple) or len(pair) != 2 or
                not all(isinstance(value, bytes) and value for value in pair) or pair[0] == pair[1]
                for replacements in CORE_REPLACEMENTS.values() for pair in replacements) or
            not isinstance(ADDED_SYMBOLS, frozenset) or not ADDED_SYMBOLS or
            not isinstance(DISCONNECT_SYMBOL, str) or DISCONNECT_SYMBOL not in ADDED_SYMBOLS):
        raise RuntimeError("The remort release still has pending reviewed pins, symbols or disconnect patches.")


def git(*arguments):
    return subprocess.check_output(["git", "-C", str(ROOT), *arguments])


def reviewed_inputs(parent):
    if parent != PARENT or not re.fullmatch(r"[0-9a-f]{40}", parent or ""):
        raise RuntimeError("Supply the exact reviewed parent commit for the remort release.")
    if git("rev-parse", "--verify", parent + "^{commit}").decode().strip() != parent:
        raise RuntimeError("The reviewed parent commit is not available in this checkout.")
    if git("status", "--porcelain", "--untracked-files=normal").strip():
        raise RuntimeError("Use a clean checkout of the reviewed remort release commit.")
    commit = git("rev-parse", "HEAD").decode().strip()
    subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor", parent, commit], check=True)
    changed = set(git("diff", "--no-renames", "--name-only", parent, commit,
                      "--", "engine/extensions/").decode().splitlines())
    if not changed or not changed <= REVIEWED_PATHS:
        raise RuntimeError("The release changes unexpected native extension paths.")
    patch = git("diff", "--no-ext-diff", "--no-textconv", "--no-renames", "-U1", parent,
                commit, "--", *(f"engine/extensions/{name}" for name in PUBLIC_DIFF_MODULES))
    if not patch:
        raise RuntimeError("The reviewed trainer and progression guidance patch is missing.")
    files = {name: git("show", f"{commit}:engine/extensions/{name}")
             for name in (*NEW_MODULES, *HELP_NAMES)}
    files["reviewed_hollowdeep.c"] = git("show", f"{commit}:engine/extensions/hollowdeep.c")
    files["reviewed_hollowdeep_help.c"] = git("show", f"{commit}:engine/extensions/hollowdeep_help.c")
    validate_reviewed_help(git("show", f"{parent}:engine/extensions/hollowdeep_help.c"),
                           files["reviewed_hollowdeep_help.c"])
    files["bard_trainer.py"] = git("show", f"{commit}:{BUILDER_PATH}")
    if any(not data for data in files.values()):
        raise RuntimeError("A reviewed release input is empty.")
    if party.support.regular(ROOT / BUILDER_PATH) != files["bard_trainer.py"]:
        raise RuntimeError("The trainer room adapter differs from the committed reviewed source.")
    return commit, patch, files


def pinned_source(name, data):
    expected = LIVE_SOURCE_SHA256.get(name)
    if not isinstance(expected, str) or digest(data) != expected:
        raise RuntimeError(f"The complete live source differs from its reviewed pin: {name}")
    return data


def replace_once(data, before, after, label):
    if data.count(before) != 1:
        raise RuntimeError(f"The reviewed native source boundary changed: {label}")
    return data.replace(before, after, 1)


def validate_reviewed_help(before, after):
    # The portable helper has a shorter banner than the current native game.
    # Accept only this exact reviewed public addition, then adapt the pinned
    # native banner separately rather than applying a mismatched public hunk.
    if HELP_PROGRESSION_LINE in before or after != replace_once(
            before, HELP_BANNER_END, HELP_PROGRESSION_LINE + HELP_BANNER_END,
            "reviewed public help banner"):
        raise RuntimeError("The public help helper changed outside the reviewed progression line.")


def patch_help(data):
    pinned_source("hollowdeep_help.c", data)
    if HELP_PROGRESSION_LINE in data:
        raise RuntimeError("The native help banner already contains progression guidance.")
    return replace_once(data, NATIVE_HELP_BANNER_PREFIX + HELP_BANNER_END,
                        NATIVE_HELP_BANNER_PREFIX + HELP_PROGRESSION_LINE + HELP_BANNER_END,
                        "expanded native help banner")


def patch_commands(data):
    pinned_source("global.c", data)
    if (re.search(rb'\{\s*"(?:remort|rebirth)"\s*,', data) or
            re.search(rb'\{\s*"[^"]+"\s*,\s*243\s*,', data) or
            b'"hollowdeep_remort.h"' in data):
        raise RuntimeError("A remort command, help number or header is already registered.")
    data = replace_once(data, b"#ifdef HD74_PRIVATE_NATIVE\nextern int hd74_progress();\n#endif\n",
                        b'#ifdef HD74_PRIVATE_NATIVE\n#include "hollowdeep_remort.h"\n#endif\n',
                        "progress handler declarations")
    return replace_once(data, b'\t{ "hprogress", 201, hd74_progress },\n',
                        b'\t{ "hprogress", 201, hd_remort_progress },\n'
                        b'\t{ "remort", 243, hd_remort },\n'
                        b'\t{ "rebirth", 243, hd_remort },\n', "progress command registration")


def patch_makefile(data):
    pinned_source("Makefile", data)
    if b"hollowdeep_remort.o" in data:
        raise RuntimeError("The remort object is already in the native build.")
    return replace_once(data, b"frp.new: $(OBJECTS)",
                        b"OBJECTS += hollowdeep_remort.o\n\nfrp.new: $(OBJECTS)", "native object list")


def patch_store(data):
    pinned_source("hd_player_store.c", data)
    if b'"hd_remort_store.inc"' in data or not data.endswith(b"\n"):
        raise RuntimeError("The native remort store include boundary changed.")
    return data + b'\n#ifdef HD74_PRIVATE_NATIVE\n#include "hd_remort_store.inc"\n#endif\n'


def patch_atomic_snapshot(data):
    pinned_source("atomic_player_snapshot.c", data)
    if b"hd_remort_blocks_save" in data:
        raise RuntimeError("The remort cleanup write fence is already present.")
    data = replace_once(data, b'#include "atomic_player_snapshot.h"\n',
                        b'#include "atomic_player_snapshot.h"\n#ifdef HD74_PRIVATE_NATIVE\n'
                        b'extern int hd_remort_blocks_save(const char *);\n#endif\n',
                        "atomic writer declaration")
    return replace_once(data,
                        b"        size == 0 || size > HD_PLAYER_COMPRESSED_LIMIT) return HD_SNAPSHOT_ERROR;\n",
                        b"        size == 0 || size > HD_PLAYER_COMPRESSED_LIMIT) return HD_SNAPSHOT_ERROR;\n"
                        b"#ifdef HD74_PRIVATE_NATIVE\n"
                        b"    if (hd_remort_blocks_save(name)) return HD_SNAPSHOT_ERROR;\n#endif\n",
                        "atomic writer before opening player directory")


def patch_runtime(name, data):
    pinned_source(name, data)
    if name not in CORE_REPLACEMENTS or not CORE_REPLACEMENTS[name]:
        raise RuntimeError("The no-save runtime change has not been reviewed.")
    if b'"hollowdeep_remort.h"' in data:
        raise RuntimeError("The remort runtime header is already present.")
    data = replace_once(data, b'#include "mextern.h"\n',
                        b'#include "mextern.h"\n#ifdef HD74_PRIVATE_NATIVE\n'
                        b'#include "hollowdeep_remort.h"\n#endif\n', f"{name} include list")
    for number, (before, after) in enumerate(CORE_REPLACEMENTS[name], 1):
        data = replace_once(data, before, after, f"{name} runtime change {number}")
    return data


def trainer_array(data):
    start = b"static const short TRAINER_ROOMS[] = {\n"
    if data.count(start) != 1:
        raise RuntimeError("The reviewed public trainer array is missing or duplicated.")
    offset = data.index(start)
    end = data.find(b"\n};", offset)
    if end < 0:
        raise RuntimeError("The public trainer array has no complete closing boundary.")
    return data[offset:end + 3]


def validate_guidance(data, reviewed):
    current, expected = trainer_array(data), trainer_array(reviewed)
    if current != expected or re.findall(rb"\b2048\b", current) != [b"2048"]:
        raise RuntimeError("The staged trainer directory differs from the reviewed Bard coverage.")


def trainer_adapter():
    spec = importlib.util.spec_from_file_location("remort_bard_trainer", ROOT / BUILDER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if (module.ROOM_PATH != ROOM_PATH or
            {f"rooms/r{number:05d}" for number in module.ROUTE_IDS} != ROUTE_PATHS):
        raise RuntimeError("The trainer adapter targets unexpected native rooms.")
    return module


def world_inputs(world, bard):
    if (world / "rooms").is_symlink() or not (world / "rooms").is_dir():
        raise RuntimeError("The native rooms directory is not available.")
    updates, baselines = bard.plan_world_update(world, expected_sha256=ROOM_BASELINE_SHA256)
    if set(updates) != {ROOM_PATH} or set(baselines) != ROUTE_PATHS:
        raise RuntimeError("The trainer adapter returned unexpected room inventories.")
    if baselines != ROUTE_BASELINE_SHA256:
        raise RuntimeError("The trainer route differs from the reviewed live baseline.")
    party.support.check_builder_ranges(world, bard.ROUTE_IDS)
    return updates, baselines


def validate_binary(candidate, baseline):
    data = party.support.regular(candidate)
    if (len(data) < 20 or data[:7] != b"\x7fELF\x01\x01\x01" or data[18:20] != b"\x03\x00" or
            any(marker in data for marker in FORBIDDEN_MARKERS)):
        raise RuntimeError("The candidate is not the expected ELF32 engine or contains test fixtures.")
    if party.symbols(candidate) != party.symbols(baseline) | ADDED_SYMBOLS:
        raise RuntimeError("Native public symbols differ outside the reviewed remort additions.")


def validate_native_linkage(source):
    remort = previous.undefined_symbols(source / "hollowdeep_remort.o")
    store = previous.undefined_symbols(source / "hd_player_store.o")
    snapshot = previous.undefined_symbols(source / "atomic_player_snapshot.o")
    runtime = {name: previous.undefined_symbols(source / (name + ".o"))
               for name in ("io", "player", "command1", "hd_necro_skeleton", "hd_conjure_runtime")}
    if not {"hd_store_remort", "hd_store_remort_read"} <= remort or "save_ply" in remort:
        raise RuntimeError("The remort handler did not compile against the atomic remort store.")
    if not {"hd_remort_build_reset", "hd_atomic_player_snapshot"} <= store:
        raise RuntimeError("The remort store lacks the reviewed reset builder or atomic snapshot linkage.")
    if "hd_remort_blocks_save" not in snapshot:
        raise RuntimeError("The atomic snapshot writer lacks the remort cleanup write fence.")
    if (any(DISCONNECT_SYMBOL not in symbols for symbols in runtime.values()) or
            "hd_remort_forget" not in runtime["io"]):
        raise RuntimeError("A no-save guard is not linked into its native runtime object.")


def check_live_dependencies(world, manifest, output, bard):
    previous.check_live_source(world, manifest["source_inputs"])
    helper = "src_3.00/hollowdeep_help.c"
    if party.support.regular(output / helper) != patch_help(party.support.regular(world / helper)):
        raise RuntimeError("The candidate help helper is not the exact reviewed native banner transformation.")
    updates, baselines = world_inputs(world, bard)
    if baselines != manifest["world_inputs"]:
        raise RuntimeError("The public trainer route changed after staging.")
    if any(party.support.regular(output / name) != data for name, data in updates.items()):
        raise RuntimeError("The candidate trainer room is not the exact reviewed transformation.")


def stage(world, output, parent):
    require_reviewed_configuration()
    world = world.resolve(strict=True)
    if output.exists() or output.is_symlink() or world == output.resolve() or world in output.resolve().parents:
        raise RuntimeError("Use a new private staging directory outside the live world.")
    commit, patch, reviewed = reviewed_inputs(parent)
    baseline = {name: party.hash_at(world, name) for name in sorted(TARGETS)}
    if baseline[BINARY] != BASELINE_BINARY:
        raise RuntimeError("The native engine differs from the reviewed current release.")
    if any(baseline[name] is not None for name in NEW_TARGETS):
        raise RuntimeError("A new remort source or help target already exists.")
    if any(baseline[name] is None for name in TARGETS - NEW_TARGETS):
        raise RuntimeError("An expected native source, help or trainer room is missing.")
    snapshot = previous.snapshot_source(world)
    for name in PATCHED_MODULES:
        pinned_source(name, snapshot[name])
    if "hd_player_store.h" not in snapshot:
        raise RuntimeError("The current native player-store header is missing.")
    edited = {"global.c": patch_commands(snapshot["global.c"]),
              "Makefile": patch_makefile(snapshot["Makefile"]),
              "hd_player_store.c": patch_store(snapshot["hd_player_store.c"]),
              "atomic_player_snapshot.c": patch_atomic_snapshot(snapshot["atomic_player_snapshot.c"]),
              "hollowdeep_help.c": patch_help(snapshot["hollowdeep_help.c"])}
    edited.update({name: patch_runtime(name, snapshot[name]) for name in CORE_REPLACEMENTS})
    bard = trainer_adapter()
    rooms, room_inputs = world_inputs(world, bard)
    inputs = previous.source_hashes(snapshot)
    output.mkdir(mode=0o700)
    source = output / "src_3.00"
    source.mkdir(mode=0o700)
    for name, data in snapshot.items():
        (source / name).write_bytes(data)
    for name, data in edited.items():
        (source / name).write_bytes(data)
    subprocess.run(["patch", "--batch", "--forward", "--fuzz=0", "-p3", "-d", str(source)],
                   input=patch, check=True, timeout=30)
    validate_guidance((source / "hollowdeep.c").read_bytes(), reviewed["reviewed_hollowdeep.c"])
    for name in NEW_MODULES:
        (source / name).write_bytes(reviewed[name])
    (output / "help").mkdir(mode=0o700)
    for name in HELP_NAMES:
        (output / "help" / name).write_bytes(reviewed[name])
    (output / "rooms").mkdir(mode=0o700)
    for name, data in rooms.items():
        (output / name).write_bytes(data)
    with (output / "build.log").open("wb") as log:
        subprocess.run(["make", "-s", "-j2", "-C", str(source),
                        *(name + "=1" for name in party.FLAGS), "frp.new"],
                       check=True, stdout=log, stderr=subprocess.STDOUT, timeout=180)
    validate_binary(output / BINARY, world / BINARY)
    validate_native_linkage(source)
    manifest = {"format": FORMAT, "parent_commit": parent, "source_commit": commit,
                "source_patch_sha256": digest(patch), "source_inputs": inputs,
                "world_inputs": room_inputs, "native_source_pins": LIVE_SOURCE_SHA256,
                "trainer_adapter_sha256": digest(reviewed["bard_trainer.py"]),
                "baseline": baseline,
                "candidate": {name: party.hash_at(output, name) for name in sorted(TARGETS)}}
    check_live_dependencies(world, manifest, output, bard)
    if any(party.hash_at(world, name) != value for name, value in baseline.items()):
        raise RuntimeError("Live release inputs changed during staging.")
    serialized = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (output / "manifest.json").write_bytes(serialized)
    print("PRIVATE REMORT PROGRESSION CANDIDATE", digest(serialized), flush=True)
    return manifest


def tested_manifest(output, checksum):
    require_reviewed_configuration()
    if not re.fullmatch(r"[0-9a-f]{64}", checksum or ""):
        raise RuntimeError("Supply the manifest checksum verified in the private native replay.")
    raw = party.support.regular(output / "manifest.json")
    if digest(raw) != checksum:
        raise RuntimeError("The candidate manifest differs from the privately tested checksum.")
    manifest = json.loads(raw)
    if (manifest.get("format") != FORMAT or manifest.get("parent_commit") != PARENT or
            manifest.get("native_source_pins") != LIVE_SOURCE_SHA256 or
            not re.fullmatch(r"[0-9a-f]{40}", manifest.get("source_commit", "")) or
            not re.fullmatch(r"[0-9a-f]{64}", manifest.get("source_patch_sha256", "")) or
            not re.fullmatch(r"[0-9a-f]{64}", manifest.get("trainer_adapter_sha256", ""))):
        raise RuntimeError("The candidate release provenance differs from this adapter.")
    baseline, candidate, inputs, rooms = (manifest.get(name, {})
                                        for name in ("baseline", "candidate", "source_inputs", "world_inputs"))
    if not all(isinstance(value, dict) for value in (baseline, candidate, inputs, rooms)):
        raise RuntimeError("The candidate manifest has invalid file inventories.")
    if (set(baseline) != TARGETS or set(candidate) != TARGETS or
            baseline[BINARY] != BASELINE_BINARY or set(rooms) != ROUTE_PATHS or
            rooms != ROUTE_BASELINE_SHA256 or baseline[ROOM_PATH] != ROOM_BASELINE_SHA256):
        raise RuntimeError("The candidate release file list or native baseline changed.")
    for name, value in baseline.items():
        if ((name in NEW_TARGETS and value is not None) or
                (name not in NEW_TARGETS and not isinstance(value, str)) or
                (value is not None and not re.fullmatch(r"[0-9a-f]{64}", value))):
            raise RuntimeError("The baseline inventory contains an unexpected file or hash.")
    if (not inputs or any(Path(name).parent != Path("src_3.00") or
                          not previous.source_name(Path(name).name) or
                          not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)
                          for name, value in inputs.items()) or
            any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)
                for value in rooms.values())):
        raise RuntimeError("The dependency inventory contains an unexpected path or hash.")
    for name, expected in LIVE_SOURCE_SHA256.items():
        if inputs.get(f"src_3.00/{name}") != expected or baseline[f"src_3.00/{name}"] != expected:
            raise RuntimeError("The native source inventory does not match its reviewed pins.")
    if any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value) or
           party.hash_at(output, name) != value for name, value in candidate.items()):
        raise RuntimeError("Candidate files differ from the privately tested manifest.")
    return manifest


def check_previous_release():
    party.support.protected_dir(PREVIOUS_JOURNAL.parent)
    record = json.loads(party.support.regular(PREVIOUS_JOURNAL))
    if record.get("status") != "complete" or record.get("payload_sha256") != PREVIOUS_PAYLOAD_SHA256:
        raise RuntimeError("The previous class-progression activation is not the reviewed complete release.")


def activate(output, checksum, helpers):
    manifest = tested_manifest(output, checksum)
    bard = trainer_adapter()
    if digest(party.support.regular(ROOT / BUILDER_PATH)) != manifest["trainer_adapter_sha256"]:
        raise RuntimeError("The trainer room adapter differs from the privately replayed release.")

    def verify_world(world):
        # party.activate calls this while holding its protected native update
        # lock, both before the idle-server gate and immediately before install.
        check_previous_release()
        check_live_dependencies(world, manifest, output, bard)

    party.activate(output, checksum, helpers, targets=TARGETS, baseline_binary=BASELINE_BINARY,
                   journal="remort-progression", allow_existing_clans=True, verify_world=verify_world)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("stage")
    prepare.add_argument("world", type=Path)
    prepare.add_argument("output", type=Path)
    prepare.add_argument("--parent", required=True)
    publish = commands.add_parser("apply")
    publish.add_argument("output", type=Path)
    publish.add_argument("checksum")
    publish.add_argument("helpers", type=Path)
    args = parser.parse_args()
    if args.command == "stage":
        stage(args.world, args.output, args.parent)
    else:
        activate(args.output, args.checksum, args.helpers)


if __name__ == "__main__":
    main()
