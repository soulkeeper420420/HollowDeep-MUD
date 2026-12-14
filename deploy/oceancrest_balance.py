"""Single isolated, unassisted native melee trial. Never activates a world."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import time
from types import SimpleNamespace

import test_oceancrest_beginner_hunts as trail

home = trail.load("balance_home", trail.HERE / "replay-home-ownership.py")
iso = home.isolation
runtime = trail.runtime
CLASSES = "assassin barbarian bard cleric fighter mage monk necromancer paladin ranger thief warlock".split()
FOES = {"rat": ("wander-1", 8920), "rustclaw": ("permanent-2", 8921)}
BINARY = "src_3.00/frp.new"
END = re.compile(r"You killed |killed you\.|You have died|Trailhero (?:was killed|died)", re.I)


def fight(root, reader, output, profession, foe):
    key, room = FOES[foe]
    rows, monsters = trail.stage.load_plan()
    mob = next(m for m in monsters if m["key"] == key)
    port = runtime.available_port(None)
    password = secrets.token_hex(6)
    with (output / "engine.log").open("xb") as log:
        process = subprocess.Popen(["/bin/hollowdeep", str(port), "-r"], cwd=root,
                                   stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                   preexec_fn=iso.jail(root), env=iso.child_environment())
    clients = []
    try:
        hero = runtime.connect(port, process, [password], prompt_pattern=iso.PROMPT)
        clients.append(hero)
        trail.create_fighter(hero, "Trailhero", password, iso, profession=profession)
        hero.command("clear noauto", "Auto attack mode enabled.")
        owner = runtime.connect(port, process, [password], prompt_pattern=re.compile(
            r"HP -?\d+/\d+ \| MP -?\d+/\d+ \| Breath --: "))
        clients.append(owner)
        trail.create_fighter(owner, "Realmkeeper", password, iso)
        owner.command("hdm goto 1000", "Teleported Realmkeeper to room 1000")
        owner.command("hdm bring Trailhero", "Teleported Trailhero to room 1000")
        hero.command("save", "Player saved.")
        for row in rows[:room-8919]:
            trail.travel(hero, "go hunttrail" if row["id"] == 8920 else "east", row["name"])
        deadline = time.monotonic() + 240
        while mob["name"].casefold() not in hero.command("look", rows[room-8920]["name"]).casefold():
            if time.monotonic() > deadline:
                raise RuntimeError("No target spawned")
            time.sleep(2)
        before = trail.saved_hero(hero, root, reader)
        if before["level"] != 1 or before["room"] != room or before["hp"] != before["maxhp"]:
            raise RuntimeError("Invalid starting character")
        time.sleep(3.2)
        started = time.monotonic()
        opening = hero.command("kill " + foe, re.compile(r"You (?:attack|hit|missed|killed)"))
        result = END.search(opening)
        if not result:
            result = END.search(hero.read_until(END, timeout=240, label="unassisted combat"))
        won = result.group().lower().startswith("you killed")
        data = dict(profession=profession, foe=foe, start_hp=before["hp"],
                    outcome="win" if won else "death", seconds=round(time.monotonic()-started, 1))
        if won:
            after = trail.saved_hero(hero, root, reader)
            if after["xp"] - before["xp"] != mob["xp"] or after["room"] != room or after["hp"] < 1:
                raise RuntimeError("Inconsistent victory")
            data.update(end_hp=after["hp"], xp=mob["xp"])
        return data
    finally:
        for client in clients:
            client.close()
        iso.stop(process)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("candidate", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("manifest")
    p.add_argument("binary")
    p.add_argument("profession", choices=CLASSES + ["replay", "loot", "rarity", "sets", "hunts", "bestiary"])
    p.add_argument("foe", choices=FOES, nargs="?")
    p.add_argument("--engine", type=Path, default=Path("/srv/hollowdeep/world"))
    args = p.parse_args()
    if (args.profession in ("replay", "loot", "rarity", "sets", "hunts", "bestiary")) != (args.foe is None):
        p.error("Use a class and target, or replay alone")
    if os.getuid() or os.getpid() != 1:
        raise RuntimeError("Use a fresh unshare mount, network and PID namespace")
    subprocess.run(["mount", "--make-rprivate", "/"], check=True)
    iso.loopback()
    if {n for _, n in socket.if_nameindex()} != {"lo"}:
        raise RuntimeError("Expected isolated loopback")
    world = Path("/srv/hollowdeep/world")
    output = args.output.resolve()
    candidate = args.candidate.resolve(strict=True)
    iso.safe_output(output, candidate)
    if iso.digest(iso.regular(args.engine / BINARY)) != args.binary:
        raise RuntimeError("Unexpected native executable")
    raw = trail.stage.read_candidate_file(candidate, "manifest.json", 65536)
    if trail.stage.native.digest(raw) != args.manifest:
        raise RuntimeError("Candidate mismatch")
    manifest = json.loads(raw)
    if set(manifest["candidate"]) != trail.stage.TARGETS or manifest["plan_sha256"] != iso.digest(trail.stage.PLAN):
        raise RuntimeError("World inventory mismatch")
    output.mkdir(mode=0o700, exist_ok=False)
    source = args.engine / "src_3.00"
    reader = output / "reader"
    subprocess.run(["gcc", "-m32", "-std=gnu99", "-DTRAIL_REPLAY", "-I", str(source),
                    str(trail.HERE / "oceancrest-native-records.c"), str(source / "compress.o"),
                    "-o", str(reader)], check=True)
    root = home.prepare_rootfs(args.engine, reader, output, SimpleNamespace(BINARY=BINARY), [])
    for path in ["rooms/r00001", "rooms/r00757", "objmon/m00", "objmon/o00"]:
        (root / path).write_bytes(iso.regular(world / path).read_bytes())
        os.chown(root / path, 65534, 65534)
    for path, sha in manifest["candidate"].items():
        dest = root / path
        dest.write_bytes(trail.stage.read_candidate_file(candidate, path, trail.stage.native.MAX_ROOM_BYTES))
        os.chown(dest, 65534, 65534)
        if iso.digest(dest) != sha:
            raise RuntimeError("Trial copy differs")
    if iso.digest(root / "bin/hollowdeep") != args.binary:
        raise RuntimeError("Trial engine differs")
    if args.profession in ("replay", "loot", "rarity", "sets", "hunts", "bestiary"):
        trail.smoke(root, manifest, reader, output / "engine.log", isolation=iso,
                    loot=args.profession != "replay", rarity=args.profession in ("rarity", "sets", "hunts", "bestiary"),
                    sets=args.profession in ("sets", "hunts", "bestiary"), bestiary=args.profession == "bestiary")
        data = {"status": "passed", "test": "oceancrest-" + ("restart" if args.profession == "replay" else args.profession)}
    else:
        data = fight(root, reader, output, args.profession, args.foe)
    if iso.digest(root / "bin/hollowdeep") != args.binary:
        raise RuntimeError("Trial engine changed during replay")
    data.update(manifest=args.manifest, binary=args.binary)
    (output / "result.json").write_text(json.dumps(data, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
