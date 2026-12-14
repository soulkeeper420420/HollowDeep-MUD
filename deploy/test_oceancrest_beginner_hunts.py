#!/usr/bin/env python3
"""Verify Oceancrest world candidate and load its encounters on disposable ELF32."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import struct
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


stage = load("oceancrest_stage", HERE / "stage-oceancrest-beginner-hunts.py")
runtime = load("oceancrest_runtime", ROOT / "engine/tests/test_runtime.py")
manage = load("oceancrest_manage", ROOT / "engine/manage.py")


def verify_records(world, output, manifest, writer):
    rows, monsters = stage.load_plan()
    sizes, ids = manifest["native_layout"], manifest["monster_ids"]
    updates, before, _, _ = stage.plan(world, writer)
    assert set(updates) == stage.TARGETS and set(before) == stage.TARGETS
    assert manifest["baseline"] == before
    assert all((output / name).read_bytes() == data and
               stage.native.digest(data) == manifest["candidate"][name]
               for name, data in updates.items())
    assert (world / "rooms/r01000").read_bytes() != updates["rooms/r01000"]
    original = (world / "rooms/r01000").read_bytes()
    old, old_end = stage.native._exits(1000, original)
    new, new_end = stage.native._exits(1000, updates["rooms/r01000"])
    assert new[:-1] == old and updates["rooms/r01000"][:480] == original[:480]
    assert updates["rooms/r01000"][new_end:] == original[old_end:]
    assert new[-1] == stage.native._exit("hunttrail", stage.FIRST)
    table = updates[stage.MONSTER_FILE]
    assert len(table) == 100 * 1184
    occupied = set()
    for monster in monsters:
        slot = ids[monster["key"]] % 100
        record = stage.emit(writer, "monster", monster["name"], monster["keyword"], monster["description"],
                            monster["level"], monster["hp"], monster["xp"], monster["gold"],
                            monster["dice"], monster["sides"], monster["armor"], monster["thaco"],
                            int(monster["permanent"]))
        assert table[slot * 1184:(slot + 1) * 1184] == record and record[:80].split(b"\0")[0] == monster["name"].encode()
        occupied.add(slot)
    for slot in set(range(100)) - occupied:
        assert table[slot * 1184:(slot + 1) * 1184] == bytes(1184)
    for row in rows:
        path = f"rooms/r{row['id']:05d}"
        raw = updates[path]
        assert struct.unpack_from("<10h", raw, sizes["random"]) == (ids[row["wandering"][0]],) * 10
        assert raw[sizes["traffic"]] == 35
        perm = sizes["perm"]
        target = ids[row["permanent"][0]] if row["permanent"] else 0
        assert struct.unpack_from("<h", raw, perm + sizes["misc"])[0] == target
        assert struct.unpack_from("<i", raw, perm + sizes["interval"])[0] == row["permanent_respawn_seconds"]
        assert raw[perm + sizes["timer_bytes"]:perm + 10 * sizes["timer_bytes"]] == bytes(9 * sizes["timer_bytes"])
        records, end = stage.native._exits(row["id"], raw)
        assert records[0] == stage.native._exit("out", stage.ENTRY)
        assert len(stage.native._descriptions(raw, end)) == 3
    print("PASS: 15 native templates, 10 tiered random tables, five permanent timers and preserved fountain", flush=True)

    def refuses():
        try:
            stage.plan(world, writer)
        except ValueError:
            return
        raise AssertionError("Unsafe world collision accepted")

    for name, data in ((stage.MONSTER_FILE, b"occupied"), ("rooms/r08920", b"occupied")):
        path = world / name
        assert not path.exists()
        path.write_bytes(data)
        try:
            refuses()
            assert path.read_bytes() == data
        finally:
            path.unlink()
    other = world / "rooms/r01001"
    original_other = other.read_bytes()
    changed = bytearray(original_other)
    struct.pack_into("<h", changed, sizes["random"], stage.FIRST_TEMPLATE)
    other.write_bytes(changed)
    try:
        refuses()
    finally:
        other.write_bytes(original_other)
    data = world / "hollowdeep-data"
    data.mkdir(exist_ok=True)
    builders = data / "builders.db"
    assert not builders.exists()
    builders.write_text("HOLLOWDEEP_BUILDERS 1 1\nTrailbuilder 8920 8949\n")
    try:
        refuses()
    finally:
        builders.unlink()
    fountain = world / "rooms/r01000"
    fountain.write_bytes(original + b"changed")
    try:
        refuses()
    finally:
        fountain.write_bytes(original)
    print("PASS: occupied template file/room, existing monster reference, builder reservation and changed entrance refused", flush=True)


def travel(client, command, destination):
    """Retry only a real, bounded native movement cooldown."""
    response_pattern = re.compile(re.escape(destination) +
                                  r"|Please wait ([1-9][0-9]*) more seconds?\.")
    deadline = time.monotonic() + 15
    while True:
        result = client.command(command, response_pattern)
        cooldown = re.search(r"Please wait ([1-9][0-9]*) more seconds?\.", result)
        if cooldown is None:
            if destination not in result:
                raise AssertionError("Expected the exact destination")
            return result
        delay = int(cooldown.group(1)) + 0.1
        if time.monotonic() + delay > deadline:
            raise AssertionError("Native movement cooldown exceeded retry bound")
        time.sleep(delay)


def smoke(world, manifest, log_path):
    exe = world / "src_3.00/frp.new"
    password = secrets.token_hex(6)
    process = None
    clients = []
    rows, monsters = stage.load_plan()
    by_key = {m["key"]: m for m in monsters}
    port = runtime.available_port(None)
    with log_path.open("wb") as log:
        try:
            env = dict(os.environ, HOLLOWDEEP_BIND="127.0.0.1")
            process = subprocess.Popen([str(exe), str(port), "-r"], cwd=world, env=env,
                                       stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
            hero = runtime.connect(port, process, [password])
            clients.append(hero)
            hero.create("Trailhero", password)
            owner = runtime.connect(port, process, [password], prompt_pattern=runtime.PLAIN_PROMPT)
            clients.append(owner)
            owner.create("Realmkeeper", password)
            owner.command("hdm goto 1000", "Teleported Realmkeeper to room 1000")
            owner.command("hdm bring Trailhero", "Teleported Trailhero to room 1000")
            hero.command("look", "Oceancrest Memorial Fountain")
            travel(hero, "go hunttrail", rows[0]["name"])
            # Native random updates require an occupied room. Test the actual
            # table and traffic, without accelerating the reviewed candidate.
            deadline = time.monotonic() + 110
            wander = by_key[rows[0]["wandering"][0]]["name"]
            while True:
                answer = hero.command("look", rows[0]["name"])
                if wander.casefold() in answer.casefold():
                    break
                if time.monotonic() >= deadline:
                    raise AssertionError("Native wandering monster did not spawn")
                time.sleep(2)
            print("PASS: native wandering Wharf rat appears on the occupied starter trail", flush=True)
            for row in rows[1:]:
                travel(hero, "east", row["name"])
                if row["permanent"]:
                    name = by_key[row["permanent"][0]]["name"]
                    hero.command("look", re.compile(re.escape(name), re.I))
            travel(hero, "out", "Oceancrest Memorial Fountain")
            travel(hero, "go hunttrail", rows[0]["name"])
            travel(hero, "out", "Oceancrest Memorial Fountain")
            print("PASS: actual native traversal through all ten levels, all five permanent encounters and safe return", flush=True)
        finally:
            for client in clients:
                client.close()
            runtime.stop(process)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--cc", default="gcc")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="oceancrest-beginners-") as tmp:
        folder = Path(tmp)
        world = manage.prepare_archive(args.archive.resolve(strict=True), folder / "world", "Realmkeeper")
        source = world / "src_3.00"
        writer = folder / "writer"
        stage.compile_writer(source, writer, args.cc)
        manifest = stage.stage(world, source, args.output, args.cc)
        verify_records(world, args.output, manifest, writer)
        for name in stage.TARGETS:
            shutil.copyfile(args.output / name, world / name)
        subprocess.run([sys.executable, str(ROOT / "engine/manage.py"), "build", "--work", str(world), "--cc", args.cc],
                       check=True, timeout=240)
        smoke(world, manifest, folder / "engine.log")
        assert all(stage.native.digest((args.output / name).read_bytes()) == manifest["candidate"][name]
                   for name in stage.TARGETS)
        print("PASS: reviewed candidate unchanged after disposable native test", flush=True)


if __name__ == "__main__":
    main()
