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
    entrance_pin = stage.native.digest((world / "rooms/r01000").read_bytes())
    updates, before, _, _ = stage.plan(world, writer, entrance_pin)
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
            stage.plan(world, writer, entrance_pin)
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



def verify_release(world, source, candidate, manifest, cc):
    manifest_path = candidate / "manifest.json"
    raw = manifest_path.read_bytes()
    pin = stage.native.digest(raw)
    entrance_pin = stage.native.digest((world / "rooms/r01000").read_bytes())
    assert stage.verify_candidate(world, source, candidate, pin, cc, entrance_pin) == manifest

    def refused(checksum, entrance=entrance_pin):
        try:
            stage.verify_candidate(world, source, candidate, checksum, cc, entrance)
        except ValueError:
            return
        raise AssertionError("Unreviewed candidate or world accepted")

    refused("0" * 64)
    table = candidate / stage.MONSTER_FILE
    original_table = table.read_bytes()
    changed = bytearray(original_table)
    changed[1184] ^= 1
    table.write_bytes(changed)
    try:
        refused(pin)
        forged = json.loads(raw)
        forged["candidate"][stage.MONSTER_FILE] = stage.native.digest(changed)
        forged_raw = json.dumps(forged).encode()
        manifest_path.write_bytes(forged_raw)
        # Self-consistent rehashes cannot replace the reviewed content plan.
        refused(stage.native.digest(forged_raw))
    finally:
        table.write_bytes(original_table)
        manifest_path.write_bytes(raw)

    entry = world / "rooms/r01000"
    original = entry.read_bytes()
    revised = bytearray(original)
    # The native room visit counter is mutable. Change only a byte of the
    # existing track text's unused padding instead of introducing an exit,
    # entity, or unparseable trailer.
    revised[180] ^= 1
    entry.write_bytes(revised)
    try:
        refused(pin)
        live_pin = stage.native.digest(revised)
        # Even a separately reviewed entrance cannot authorize the old
        # package: the new entrance bytes require a newly staged manifest.
        refused(pin, live_pin)
        with tempfile.TemporaryDirectory(prefix="oceancrest-reviewed-entrance-") as tmp:
            fresh = Path(tmp) / "candidate"
            live = stage.stage(world, source, fresh, cc, live_pin)
            fresh_pin = stage.native.digest((fresh / "manifest.json").read_bytes())
            assert live["baseline"]["rooms/r01000"] == live_pin
            assert stage.verify_candidate(world, source, fresh, fresh_pin, cc, live_pin) == live
            assert (fresh / "rooms/r01000").read_bytes()[:480] == revised[:480]
    finally:
        entry.write_bytes(original)
    assert stage.verify_candidate(world, source, candidate, pin, cc, entrance_pin) == manifest
    print("PASS: exact candidate re-derivation, rehash tamper refusal and reviewed entrance reconciliation", flush=True)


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



def saved_hero(hero, world, writer):
    hero.command("save", "Player saved.")
    return json.loads(stage.emit(writer, "inspect-trailhero", world / "player/Trailhero"))


def defeat(hero, owner, world, writer, monster, room_id, *, corpses=False):
    """Use the real level-one fighter and native melee, with test-only healing.

    The founder restores the test character's HP/MP but never attacks, edits
    the enemy, grants XP/gold, or changes either character's level.
    """
    before = saved_hero(hero, world, writer)
    if before["level"] != 1 or before["room"] != room_id:
        raise AssertionError("Expected the original level-one test character")
    pattern = re.compile(r"You (?:attack|hit|missed|killed)|Please wait ([1-9][0-9]*) more seconds?\.")
    time.sleep(3.2)
    for _ in range(4):
        response = hero.command("kill " + monster["keyword"], pattern)
        delay = re.search(r"Please wait ([1-9][0-9]*) more seconds?\.", response)
        if not delay:
            break
        if int(delay.group(1)) > 10:
            raise AssertionError("Unexpected native attack cooldown")
        time.sleep(int(delay.group(1)) + 0.2)
    else:
        raise AssertionError("Native attack did not begin")
    # Native counterattacks depend on random rolls and enemy swings.
    # Allow four minutes for the tougher named encounter, without
    # changing damage, cooldowns, drop checks or room timers.
    started = time.monotonic()
    deadline = started + (240 if monster["permanent"] else 120)
    while True:
        # No party or bonus event is active. Only the test fighter contributes
        # damage. The native death handler must grant the full base XP once.
        after = saved_hero(hero, world, writer)
        if after["xp"] != before["xp"]:
            if (after["xp"] - before["xp"] != monster["xp"] or
                    after["gold"] != before["gold"] or after["room"] != room_id):
                raise AssertionError(f"Unexpected native reward or movement for {monster['name']}: {before} -> {after}")
            break
        if after["room"] != room_id or after["hp"] <= 0 or time.monotonic() > deadline:
            raise AssertionError(f"Native combat failed after {time.monotonic()-started:.1f}s for {monster['name']}: {after}")
        owner.command("hdm restore Trailhero", "Restored Trailhero")
        time.sleep(2)
    # Gold is a ground item in this engine. Check the actual saved balance
    # after the native loot command instead of assuming death auto-credits it.
    if corpses:
        corpse = re.compile(r"corpse of (?:an? |the )?" + re.escape(monster["name"]) + r" lies here\. \[corpse (\d+)\]", re.I)
        view = hero.command("look", corpse)
        corpse_id, = corpse.findall(view)
        hero.command("loot corpse " + corpse_id, "loot falls to the ground.")
    hero.command("get gold", re.compile(r"\bgold\b", re.I))
    looted = saved_hero(hero, world, writer)
    if (looted["xp"] != after["xp"] or looted["gold"] - before["gold"] != monster["gold"] or
            looted["room"] != room_id):
        raise AssertionError(f"Unexpected native gold pickup for {monster['name']}: {looted}")
    print(f"PASS: native defeat of {monster['name']} grants {monster['xp']} XP and {monster['gold']} loot gold in {time.monotonic()-started:.1f}s", flush=True)
    return looted


def permanent_state(world, manifest, room_id):
    sizes = manifest["native_layout"]
    raw = (world / f"rooms/r{room_id:05d}").read_bytes()
    _, end = stage.native._exits(room_id, raw)
    base = sizes["perm"]
    count = struct.unpack_from("<i", raw, end)[0]
    if not 0 <= count <= 1:
        raise AssertionError("Unexpected permanent creature count in saved test room")
    name = raw[end+4:end+84].split(b"\0", 1)[0].decode("ascii") if count else None
    return (struct.unpack_from("<h", raw, base + sizes["misc"])[0],
            struct.unpack_from("<i", raw, base + sizes["interval"])[0],
            struct.unpack_from("<i", raw, base + sizes["ltime"])[0], count, name)


def assert_absent(hero, room_name, monster):
    answer = hero.command("look", room_name)
    visible = answer.rsplit(room_name, 1)[-1]
    if monster.casefold() in visible.casefold():
        raise AssertionError("Defeated permanent returned before its native timer expired")


def create_fighter(client, name, password, isolation, *, profession='fighter'):
    if not isolation:
        return client.create(name, password)
    # The private realm asks for status colour after race selection.
    client.read_until("Please enter name: ", label="private character creation")
    steps = [
        (name, 'Did I get that right? '),
        ('y', 'Hit return: '),
        ('', 'Male or Female: '),
        ('m', 'Choose one: '),
        (profession, 'Use ## ## ## ## ##\n: '),
        ('14 10 12 10 8', 'Sharp, Thrusting, Blunt, Pole, Missile.\n: '),
        ('sharp', 'Chaotic or Lawful: '),
        ('lawful', 'Choose one: '),
        ('human', 'colored status? (yes/no): '),
        ('no', 'Choose a password (up to 14 chars): '),
    ]
    for number, (line, expected) in enumerate(steps, 1):
        client.send(line)
        client.read_until(expected, label=f'create {name}, step {number}')
    if client.echo:
        raise runtime.SmokeFailure('new character password prompt did not disable client echo')
    client.send(password)
    client.read_until("Type 'welcome'", prompt=True, label=f'finish creating {name}')
    if not client.echo:
        raise runtime.SmokeFailure('client echo was not restored after character creation')


def smoke(world, manifest, writer, log_path, isolation=None, *, loot=False, rarity=False, sets=False, bestiary=False):
    exe = world / "src_3.00/frp.new"
    password = secrets.token_hex(6)
    process = None
    clients = []
    rows, monsters = stage.load_plan()
    by_key = {m["key"]: m for m in monsters}
    owner_prompt = (re.compile(r"HP -?\d+/\d+ \| MP -?\d+/\d+ \| Breath --: ")
                    if isolation else runtime.PLAIN_PROMPT)
    port = runtime.available_port(None)
    with log_path.open("wb") as log:
        try:
            env = dict(os.environ, HOLLOWDEEP_BIND="127.0.0.1")
            def connect():
                if isolation:
                    return runtime.connect(port, process, [password], prompt_pattern=isolation.PROMPT)
                return runtime.connect(port, process, [password])

            def launch():
                if isolation:
                    return subprocess.Popen(["/bin/hollowdeep", str(port), "-r"], cwd=world,
                                            stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                            preexec_fn=isolation.jail(world), env=isolation.child_environment())
                return subprocess.Popen([str(exe), str(port), "-r"], cwd=world, env=env,
                                        stdin=subprocess.DEVNULL, stdout=log, stderr=log)

            process = launch()
            hero = connect()
            clients.append(hero)
            create_fighter(hero, "Trailhero", password, isolation)
            hero.command("clear noauto", "Auto attack mode enabled.")
            if bestiary:
                hero.command("bestiary", "0/18 discovered")
            owner = runtime.connect(port, process, [password], prompt_pattern=owner_prompt)
            clients.append(owner)
            create_fighter(owner, "Realmkeeper", password, isolation)
            owner.command("hdm goto 1000", "Teleported Realmkeeper to room 1000")
            owner.command("hdm bring Trailhero", "Teleported Trailhero to room 1000")
            hero.command("look", "Oceancrest Memorial Fountain")
            if isolation:
                hero.command("save", "Player saved.")
            travel(hero, "go hunttrail", rows[0]["name"])
            # Native random updates require an occupied room. Test the actual
            # table and traffic, without accelerating the reviewed candidate.
            deadline = time.monotonic() + 180
            wander = by_key[rows[0]["wandering"][0]]["name"]
            while True:
                answer = hero.command("look", rows[0]["name"])
                if wander.casefold() in answer.casefold():
                    break
                if time.monotonic() >= deadline:
                    raise AssertionError("Native wandering monster did not spawn")
                time.sleep(2)
            print("PASS: native wandering Wharf rat appears on the occupied starter trail", flush=True)
            defeat(hero, owner, world, writer, by_key["wander-1"], rows[0]["id"], corpses=isolation is not None)
            if bestiary:
                hero.command("bestiary rat", "Wharf rat | Kills: 1")
            for row in rows[1:]:
                travel(hero, "east", row["name"])
                if row["permanent"]:
                    name = by_key[row["permanent"][0]]["name"]
                    hero.command("look", re.compile(re.escape(name), re.I))
            travel(hero, "out", "Oceancrest Memorial Fountain")
            travel(hero, "go hunttrail", rows[0]["name"])
            travel(hero, "out", "Oceancrest Memorial Fountain")
            print("PASS: actual native traversal through all ten levels, all five permanent encounters and safe return", flush=True)

            # Test one actual named death and its fixed-room respawn logic.
            boss_room = rows[1]
            boss = by_key["permanent-2"]
            travel(hero, "go hunttrail", rows[0]["name"])
            travel(hero, "east", boss_room["name"])
            owner.command("hdm goto 8921", "Teleported Realmkeeper to room 8921")
            reward = defeat(hero, owner, world, writer, boss, boss_room["id"], corpses=isolation is not None)
            if loot:
                hero.command("get shellguard", re.compile("you get .*Rustclaw shellguard", re.I))
                if rarity:
                    hero.command("inv", re.compile(r"(Guarded|Tempered) Rustclaw shellguard", re.I))
                    roll = re.compile(r"Rarity:\s+Signature\s+Affix:\s+(?:Guarded \(\+1 AC\)|Tempered \(\+60 durability\))")
                    detail = hero.command("identify shellguard", roll)
                    original = roll.search(detail).group(0)
                    if sets and "Set: Wharfguard (0/3 worn)" not in detail:
                        raise AssertionError("Carried piece counted or missing set")
                    expected = "5 AC" if "Guarded" in original else "160/160"
                    if expected not in detail:
                        raise AssertionError("Rolled bonus missing from the native totals")
                hero.command("wear shellguard", re.compile("you wear .*Rustclaw shellguard", re.I))
                hero.command("equipment", re.compile("Rustclaw shellguard", re.I))
                if sets:
                    hero.command("id shellguard", re.compile(r"Wharfguard .1/3 worn"))
                print("PASS: looted and equipped Rustclaw shellguard", flush=True)
            assert_absent(hero, boss_room["name"], boss["name"])
            # The native builder saves PERMONLY via the ordinary room writer.
            # Keep the identical name and test the real death timestamp.
            owner.command("hbuild name " + boss_room["name"], "Room 8921 name saved.")
            timer = permanent_state(world, manifest, boss_room["id"])
            if (timer[:2] != (manifest["monster_ids"]["permanent-2"], boss_room["permanent_respawn_seconds"]) or
                    timer[3:] != (0, None) or not 0 <= time.time() - timer[2] < 60):
                raise AssertionError(f"Native permanent death timer not saved: {timer}")

            def disconnect():
                hero.quit()
                owner.quit()
                runtime.wait_for_completed_quit(port, process, [password])
                clients.clear()
                runtime.stop(process)

            def reconnect():
                nonlocal process, hero, owner
                process = launch()
                hero = connect()
                clients.append(hero)
                hero.login("Trailhero", password, welcome="Trailhero the " if isolation else "Hollowdeep: original Mordor 3.00")
                owner = runtime.connect(port, process, [password], prompt_pattern=owner_prompt)
                clients.append(owner)
                owner.login("Realmkeeper", password, welcome="Realmkeeper the ")

            disconnect()
            reconnect()
            assert_absent(hero, boss_room["name"], boss["name"])
            if loot:
                equipped = hero.command("equipment", re.compile("Rustclaw shellguard", re.I))
                if equipped.lower().count("rustclaw shellguard") != 1:
                    raise AssertionError("Unexpected equipped shellguard count")
                hero.command("inv", re.compile("watch sword", re.I))
                if rarity:
                    hero.command("id shellguard", original)
                    print("PASS: affix and rarity survived equip and restart", flush=True)
                if sets:
                    hero.command("id shellguard", re.compile(r"Wharfguard .1/3 worn"))
                    print("PASS: worn set count survived restart", flush=True)
                if bestiary:
                    hero.command("bestiary", "2/18 discovered")
                    hero.command("bestiary rustclaw", "Signature: Rustclaw shellguard")
                    hero.command("bestiary drops", "Rustclaw | Kills: 1")
                    hero.command("bestiary rare", "Rare 0/3")
                    owner.command("bestiary", "0/18 discovered")
                    print("PASS: personal bestiary and observed loot survived restart", flush=True)
                print("PASS: signature armor remained equipped after restart", flush=True)
            saved = saved_hero(hero, world, writer)
            if (saved["xp"], saved["gold"], saved["room"]) != (reward["xp"], reward["gold"], boss_room["id"]):
                raise AssertionError("Native restart changed earned rewards or saved room")
            if permanent_state(world, manifest, boss_room["id"]) != timer:
                raise AssertionError("Permanent death timer changed across restart")
            print("PASS: defeated permanent remains absent after restart; player rewards persist", flush=True)
            disconnect()

            # Age ONLY the stopped disposable room's last-death timestamp.
            # This exercises the true production respawn interval/check
            # without waiting 11 minutes or changing the candidate itself.
            path = world / f"rooms/r{boss_room['id']:05d}"
            raw = bytearray(path.read_bytes())
            offset = manifest["native_layout"]["perm"] + manifest["native_layout"]["ltime"]
            struct.pack_into("<i", raw, offset, int(time.time()) - timer[1] - 2)
            path.write_bytes(raw)
            reconnect()
            hero.command("look", re.compile(re.escape(boss["name"]), re.I))
            for _ in range(3):
                hero.command("look", boss_room["name"])
            owner.command("hbuild name " + boss_room["name"], "Room 8921 name saved.")
            state = permanent_state(world, manifest, boss_room["id"])
            if state[:2] != timer[:2] or state[3:] != (1, boss["name"]):
                raise AssertionError(f"Native respawn missing or duplicated: {state}")
            print("PASS: expired native permanent timer restores exactly one Rustclaw", flush=True)
            disconnect()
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
        entrance_pin = stage.native.digest((world / "rooms/r01000").read_bytes())
        manifest = stage.stage(world, source, args.output, args.cc, entrance_pin)
        verify_records(world, args.output, manifest, writer)
        verify_release(world, source, args.output, manifest, args.cc)
        for name in stage.TARGETS:
            shutil.copyfile(args.output / name, world / name)
        subprocess.run([sys.executable, str(ROOT / "engine/manage.py"), "build", "--work", str(world), "--cc", args.cc],
                       check=True, timeout=240)
        # The portable server is built with -DCOMPRESS. Link its exact
        # codec only into the synthetic test reader, never the world writer.
        reader = folder / "trail-reader"
        subprocess.run([args.cc, "-m32", "-std=gnu99", "-DTRAIL_REPLAY", "-I", str(source),
                        str(HERE / "oceancrest-native-records.c"), str(source / "compress.o"),
                        "-o", str(reader)], check=True, timeout=30)
        smoke(world, manifest, reader, folder / "engine.log")
        assert all(stage.native.digest((args.output / name).read_bytes()) == manifest["candidate"][name]
                   for name in stage.TARGETS)
        print("PASS: reviewed candidate unchanged after disposable native test", flush=True)


if __name__ == "__main__":
    main()
