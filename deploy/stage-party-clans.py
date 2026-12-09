#!/usr/bin/env python3
"""Build the party and clans update from the verified live mount-era source."""
import argparse
import fcntl
import importlib.util
import json
import os
import re
import shutil
import subprocess
import stat
import tempfile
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

def activate(output, checksum, helpers, *, targets=TARGETS, baseline_binary=support.ACTIVE_BINARY,
             journal="party-clans", allow_existing_clans=False, verify_world=None):
    if os.geteuid() != 0:
        raise RuntimeError("Run activation from the authorized root console")
    support.protected_dir(output)
    raw = support.regular(output / "manifest.json")
    if support.digest(raw) != checksum:
        raise RuntimeError("Candidate manifest differs from the tested checksum")
    manifest = json.loads(raw)
    if set(manifest["baseline"]) != targets or set(manifest["candidate"]) != targets:
        raise RuntimeError("Unexpected native release file list")
    if manifest["baseline"]["src_3.00/frp.new"] != baseline_binary:
        raise RuntimeError("Unexpected baseline executable")
    files = {name: support.regular(output / name) for name in sorted(targets)}
    if {name: support.digest(data) for name, data in files.items()} != manifest["candidate"]:
        raise RuntimeError("Candidate files differ from the tested manifest")
    support.protected_dir(helpers)
    for name, expected in support.HELPER_HASHES.items():
        if support.digest(support.regular(helpers / name)) != expected:
            raise RuntimeError("Native activation helper differs from the reviewed version")
    loader = importlib.util.spec_from_file_location("mount_installer", helpers / "install-mount-release.py")
    installer = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(installer)
    native = installer.native
    native.RECORD = native.CONFIG / (journal + ".json")
    native.PAYLOAD_SHA256 = checksum
    world = native.BASE / "world"
    fd = os.open(native.CONFIG / "native-update.lock", os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, "wb") as lock:
        metadata = os.fstat(lock.fileno())
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != 0 or metadata.st_mode & 0o077:
            raise RuntimeError("The native update lock is not protected")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        account, public = installer.verify_host()
        for name in dict.fromkeys(("native-update", "mount-release", "kista-entrance", "party-clans", journal)):
            record = native.CONFIG / (name + ".json")
            if record.exists() or record.is_symlink():
                if json.loads(support.regular(record)).get("status") not in ("complete", "rolled-back"):
                    raise RuntimeError("A previous native activation needs review")

        def verify(expected):
            for directory in ("src_3.00", "help", "hollowdeep-data"):
                native.directory(world / directory)
            for name, hash_value in expected.items():
                if hash_at(world, name) != hash_value:
                    raise RuntimeError(f"Native release readback mismatch: {name}")

        def verify_baseline():
            verify(manifest["baseline"])
            if verify_world is not None:
                verify_world(world)

        already = all(hash_at(world, name) == digest for name, digest in manifest["candidate"].items())
        if already:
            print("PARTY CLANS ALREADY LIVE")
            return
        verify_baseline()
        if not allow_existing_clans and hash_at(world, "hollowdeep-data/clans.db") is not None:
            raise RuntimeError("An existing player clans database needs review before activation")
        native.require_empty()
        parent = native.BASE / ".updates"
        support.protected_dir(parent)
        release = Path(tempfile.mkdtemp(prefix=journal + "-", dir=parent))

        def install():
            binary = files.pop(installer.BINARY)
            native.activate({"engine": {}, "world_updates": files}, release, binary, account,
                            public, presence=True, before_install=verify_baseline,
                            verify_installed=lambda: verify(manifest["candidate"]))

        support.activate_with_browser(native, install)
        print(f"PARTY CLANS LIVE. Private rollback backup: {release / 'backup'}")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--apply", nargs=2, metavar=("TESTED_SHA256", "REVIEWED_HELPERS"))
    args = parser.parse_args()
    if args.apply:
        checksum, directory = args.apply
        if not re.fullmatch("[0-9a-f]{64}", checksum):
            parser.error("Supply a SHA-256 verified in the private native replay")
        activate(args.output, checksum, Path(directory))
    else:
        stage(args.world.resolve(strict=True), args.output)

if __name__ == "__main__":
    main()
