#!/usr/bin/env python3
"""Stage the Kista annex, then activate only the privately tested room records."""
import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
import re
import stat
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ENTRANCE = 2002
ANNEX = (8910, 8911, 8912, 8913)
ROOMS = (ENTRANCE, *ANNEX)
PATHS = {f"rooms/r{room:05d}" for room in ROOMS}
ACTIVE_BINARY = "39271cb50775589def9732baff5bf77a4be1353fffa10c4d7d92e9c7cd59a980"
HELPER_HASHES = {
    "install-mount-release.py": "5562ce2b7efab5d639e067292c309934afacca3c64f0944b444892cd0976d762",
    "update-native.py": "1a74952fcb36271e5ec57048c094ae1884bade52417655318b9d45f2c366a1b5",
}
PLAN = Path(__file__).with_suffix(".json")
EXIT_COUNT_OFFSET = 480
EXIT_FLAGS_OFFSET = 22
CLOSABLE = 1 << 5
CLOSED = 1 << 3
BROWSER_UNIT = "hollowdeep-browser.service"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def regular(path):
    if path.is_symlink() or not path.is_file():
        raise RuntimeError(f"Expected a regular file at {path}")
    return path.read_bytes()


def protected_dir(path):
    st = path.stat(follow_symlinks=False)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o022:
        raise RuntimeError(f"Expected a protected root directory at {path}")


def replace_exits(data, records, parser):
    original, end = parser.original_exits(data)
    if end != EXIT_COUNT_OFFSET + 4 + 44 * len(original) or any(len(record) != 44 for record in records):
        raise RuntimeError("Unexpected native exit record format")
    edited = data[:EXIT_COUNT_OFFSET] + struct.pack("<i", len(records)) + b"".join(records) + data[end:]
    actual, after = parser.original_exits(edited)
    if list(actual) != records or edited[after:] != data[end:]:
        raise RuntimeError("Native room exit round-trip failed")
    return edited


def check_builder_ranges(world, rooms=ROOMS):
    store = world / "hollowdeep-data/builders.db"
    if not store.exists() and not store.is_symlink():
        return
    data = regular(store)
    fields = data.decode("ascii").split()
    if len(fields) < 3 or fields[:2] != ["HOLLOWDEEP_BUILDERS", "1"]:
        raise RuntimeError("Unexpected builder registry format")
    count = int(fields[2])
    if count < 0 or count > 128 or len(fields) != 3 + 3 * count:
        raise RuntimeError("Unexpected builder registry length")
    for n in range(3, len(fields), 3):
        first, last = map(int, fields[n+1:n+3])
        if not 2 <= first <= last:
            raise RuntimeError("Invalid builder room range")
        if any(first <= room <= last for room in rooms):
            raise RuntimeError("A builder assignment overlaps the Kista release")


def check_baseline(world, baseline):
    rooms = world / "rooms"
    if rooms.is_symlink() or not rooms.is_dir():
        raise RuntimeError("Unexpected live rooms directory")
    if digest(regular(rooms / "r02002")) != baseline:
        raise RuntimeError("Live Kista changed since the entrance was reviewed")
    if any((rooms / f"r{rid:05d}").exists() or (rooms / f"r{rid:05d}").is_symlink() for rid in ANNEX):
        raise RuntimeError("An annex room ID is in use")
    check_builder_ranges(world)


def stage(world, builder, output):
    config = json.loads(regular(PLAN))
    entry = config["entrance"]
    if (entry["room"], entry["direction"], entry["returnDirection"]) != (ENTRANCE, "north", "south"):
        raise RuntimeError("Unexpected Kista entrance")
    check_baseline(world, entry["baseline"])
    sys.path.insert(0, str(builder))
    import app
    area = app.area
    parser = area.r51
    rooms = app.clean(config["plan"])
    if set(rooms) != set(ANNEX) or config["doors"] != [{"rooms": [8911, 8912], "state": "closed"}]:
        raise RuntimeError("The reviewed annex layout differs")
    files = {}
    for room, plan in sorted(rooms.items()):
        data, checks = app.build(room, plan)
        if not all(checks.values()):
            raise RuntimeError(f"Native serializer rejected room {room}")
        records, _ = parser.original_exits(data)
        records = list(records)
        if room == ANNEX[0]:
            if any(parser.fields(record)["direction"] == "south" for record in records):
                raise RuntimeError("Stable Lane's return exit is occupied")
            records.append(area.make_exit("south", ENTRANCE))
        if room in (8911, 8912):
            other = 8912 if room == 8911 else 8911
            matches = [i for i, record in enumerate(records) if parser.fields(record)["destination"] == other]
            if len(matches) != 1:
                raise RuntimeError("A gate side lacks a single native exit")
            i = matches[0]
            record = records[i]
            if record[EXIT_FLAGS_OFFSET] != 0:
                raise RuntimeError("A gate exit already carries flags")
            records[i] = record[:EXIT_FLAGS_OFFSET] + bytes([CLOSABLE | CLOSED]) + record[EXIT_FLAGS_OFFSET+1:]
        files[f"rooms/r{room:05d}"] = replace_exits(data, records, parser)

    old = regular(world / "rooms/r02002")
    if digest(old) != entry["baseline"]:
        raise RuntimeError("Live stable changed while staging")
    records, _ = parser.original_exits(old)
    if [parser.fields(record) for record in records] != [
        {"direction": "west", "destination": 2001}, {"direction": "east", "destination": 2003}
    ]:
        raise RuntimeError("Existing Kista links differ from the reviewed layout")
    files["rooms/r02002"] = replace_exits(old, [*records, area.make_exit("north", ANNEX[0])], parser)
    if {area.parse(data)["id"] for data in files.values()} != set(ROOMS):
        raise RuntimeError("The native room IDs differ from the release plan")

    output.mkdir(mode=0o700)
    (output / "rooms").mkdir(mode=0o700)
    for name, data in files.items():
        (output / name).write_bytes(data)
    manifest = {"baseline": entry["baseline"], "sha256": {key: digest(data) for key, data in files.items()}}
    raw = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    (output / "manifest.json").write_bytes(raw)
    print("KISTA NATIVE CANDIDATE SHA256", digest(raw))


def is_active(unit):
    return subprocess.run(["systemctl", "is-active", "--quiet", unit], check=False).returncode == 0


def activate_with_browser(native, deploy):
    # The bridge requires the game unit and systemd stops it when the game stops.
    restore_browser = is_active(BROWSER_UNIT)
    try:
        deploy()
    finally:
        if restore_browser and is_active(native.UNIT) and not is_active(BROWSER_UNIT):
            native.read_command("systemctl", "start", BROWSER_UNIT)


def activate(output, checksum, helpers):
    protected_dir(output)
    protected_dir(output / "rooms")
    raw = regular(output / "manifest.json")
    if digest(raw) != checksum:
        raise RuntimeError("Candidate manifest differs from the tested manifest")
    manifest = json.loads(raw)
    if set(manifest["sha256"]) != PATHS or manifest["baseline"] != json.loads(regular(PLAN))["entrance"]["baseline"]:
        raise RuntimeError("Candidate manifest differs from the reviewed layout")
    files = {name: regular(output / name) for name in sorted(PATHS)}
    if {name: digest(data) for name, data in files.items()} != manifest["sha256"]:
        raise RuntimeError("Candidate room bytes differ from the tested files")

    protected_dir(helpers)
    for name, expected in HELPER_HASHES.items():
        if digest(regular(helpers / name)) != expected:
            raise RuntimeError("Expected the reviewed native mount activation helper")
    spec = importlib.util.spec_from_file_location("mount_installer", helpers / "install-mount-release.py")
    installer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(installer)
    native = installer.native
    if os.geteuid() != 0:
        raise RuntimeError("Run activation from the authorized root console")
    native.RECORD = native.CONFIG / "kista-entrance.json"
    native.PAYLOAD_SHA256 = checksum
    world = native.BASE / "world"
    lock = os.open(native.CONFIG / "native-update.lock", os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(lock, "wb") as lock_file:
        lock_info = os.fstat(lock_file.fileno())
        if not stat.S_ISREG(lock_info.st_mode) or lock_info.st_uid != 0 or lock_info.st_mode & 0o077:
            raise RuntimeError("Native update lock is not protected")
        fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        account, public = installer.verify_host()
        for record in ("native-update.json", "mount-release.json", "kista-entrance.json"):
            path = native.CONFIG / record
            if path.exists() or path.is_symlink():
                if json.loads(regular(path)).get("status") not in ("complete", "rolled-back"):
                    raise RuntimeError("A previous native activation needs review")
        binary = regular(world / installer.BINARY)
        if digest(binary) != ACTIVE_BINARY:
            raise RuntimeError("The live binary differs from the tested native build")

        def readback():
            installer.verify_running_binary()
            if digest(regular(world / installer.BINARY)) != ACTIVE_BINARY:
                raise RuntimeError("The active game executable changed")
            for name, data in files.items():
                if regular(world / name) != data:
                    raise RuntimeError(f"Native room readback differs: {name}")

        if all((world / name).is_file() and not (world / name).is_symlink()
               and regular(world / name) == data for name, data in files.items()):
            readback()
            print("KISTA ENTRANCE ALREADY ACTIVE")
            return
        check_baseline(world, manifest["baseline"])
        native.require_empty()
        updates = native.BASE / ".updates"
        protected_dir(updates)
        release = Path(tempfile.mkdtemp(prefix="kista-entrance-", dir=updates))
        def install():
            native.activate({"engine": {}, "world_updates": files}, release, binary, account, public,
                            presence=True, before_install=lambda: check_baseline(world, manifest["baseline"]),
                            verify_installed=readback)

        activate_with_browser(native, install)
        print(f"KISTA ENTRANCE LIVE. Private rollback backup: {release / 'backup'}")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    prepare = sub.add_parser("stage")
    for arg in ("world", "builder", "output"):
        prepare.add_argument(arg, type=Path)
    publish = sub.add_parser("apply")
    publish.add_argument("output", type=Path)
    publish.add_argument("sha256")
    publish.add_argument("helpers", type=Path)
    args = cli.parse_args()
    if args.action == "stage":
        stage(args.world.resolve(strict=True), args.builder.resolve(strict=True), args.output)
    elif re.fullmatch("[a-f0-9]{64}", args.sha256):
        activate(args.output, args.sha256, args.helpers)
    else:
        cli.error("Supply the privately tested SHA-256")


if __name__ == "__main__":
    main()
