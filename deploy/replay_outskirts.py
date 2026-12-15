"""Replay all four new routes on the unchanged, isolated realm executable."""
import json
import os
from pathlib import Path
import re
import secrets
import socket
import struct
import subprocess
import sys
import time
from types import SimpleNamespace

from oceancrest_balance import trail, runtime, iso, home
import outskirts as coast


def play(world, manifest, reader, log, *, isolation=iso, combat=True, observe=None):
    def checkpoint(label, hero, owner):
        if observe is not None:
            observe(label, hero, owner)
    port=runtime.available_port(None)
    password=secrets.token_hex(6)
    clients=[]
    process=None
    rows=manifest["rows"]
    fountain="Oceancrest Memorial Fountain"
    access=manifest["access"]
    owner_prompt=(re.compile(r"HP -?\d+/\d+ \| MP -?\d+/\d+ \| Breath --: ")
                  if isolation else runtime.PLAIN_PROMPT)

    def launch(new=False):
        nonlocal process
        if isolation:
            process=subprocess.Popen(["/bin/hollowdeep",str(port),"-r"],cwd=world,
                stdin=subprocess.DEVNULL,stdout=log,stderr=log,
                preexec_fn=isolation.jail(world),env=isolation.child_environment())
        else:
            process=subprocess.Popen([str(world/coast.BINARY),str(port),"-r"],cwd=world,
                stdin=subprocess.DEVNULL,stdout=log,stderr=log,
                env=dict(os.environ,HOLLOWDEEP_BIND="127.0.0.1"))
        for name,prompt in (("Trailhero",isolation.PROMPT if isolation else runtime.PROMPT),
                            ("Realmkeeper",owner_prompt)):
            c=runtime.connect(port,process,[password],prompt_pattern=prompt)
            clients.append(c)
            if new:
                trail.create_fighter(c,name,password,isolation)
                if name=="Trailhero":
                    c.command("clear noauto","Auto attack mode enabled.")
            else:
                c.login(name,password,welcome=(name+" the " if isolation or name=="Realmkeeper"
                                               else "Hollowdeep: original Mordor 3.00"))
        return clients

    def stop():
        for client in clients:
            client.quit()
        runtime.wait_for_completed_quit(port,process,[password])
        clients.clear()
        runtime.stop(process)

    def move(command, destination, room):
        trail.travel(hero,command,destination)
        # Several original streets have identical names. A name match alone
        # must never certify that the player reached the correct location.
        if trail.saved_hero(hero,world,reader)["room"]!=room:
            raise AssertionError(f"Wrong saved room after {command}: expected {room}")

    def street_walk(route, returning=False):
        for step in (reversed(access[route]) if returning else access[route]):
            if returning:
                move("go "+step["return_direction"],step["return_name"],step["return_room"])
            else:
                move("go "+step["direction"],step["name"],step["room"])

    try:
        hero,owner=launch(True)
        checkpoint("before",hero,owner)
        if "streets" in manifest:
            for number,street in manifest["streets"].items():
                owner.command("hdm goto "+number,"Teleported Realmkeeper to room "+number)
                owner.command("look",street["name"])
                if "boss" in street:
                    owner.command("look",re.compile(re.escape(street["boss"]["name"]),re.I))
            print("PASS: 15 original streets and four permanent city encounters",flush=True)
        owner.command("hdm goto 1000","Teleported Realmkeeper to room 1000")
        owner.command("hdm bring Trailhero","Teleported Trailhero to room 1000")
        hero.command("save","Player saved.")
        if "streets" in manifest:
            owner.command("hdm goto 1007","Teleported Realmkeeper to room 1007")
            owner.command("hdm bring Trailhero","Teleported Trailhero to room 1007")
            start=time.monotonic()
            while "grain sparrow" not in hero.command("look","Main Street").lower():
                if time.monotonic()-start>240:
                    raise AssertionError("Street encounter did not arrive")
                time.sleep(2)
            print("PASS: natural street encounter on Main Street",flush=True)
            owner.command("hdm goto 1000","Teleported Realmkeeper to room 1000")
            owner.command("hdm bring Trailhero","Teleported Trailhero to room 1000")
        for row in rows:
            if not row["back"]:
                street_walk(row["exit"])
            move("go "+(row["exit"] if not row["back"] else "deeper"),row["name"],row["number"])
            if row.get("boss"):
                hero.command("look",re.compile(re.escape(row["boss"]["name"]),re.I))
            if not row["onward"]:
                move("go back",rows[row["number"]-coast.FIRST-1]["name"],row["number"]-1)
                move("out",row["entry_name"],row["entry"])
                street_walk(row["exit"],returning=True)
                hero.command("look",fountain)
                print("PASS: route",row["exit"],"and return",flush=True)
        street_walk("dunes")
        move("go dunes",rows[0]["name"],rows[0]["number"])
        start=time.monotonic()
        while True:
            view=hero.command("look",rows[0]["name"])
            if re.search(r"(?:two|three|2|3) sand hoppers just arrived",view,re.I):
                break
            if time.monotonic()-start>240:
                raise AssertionError("No simultaneous pack observed")
            time.sleep(1)
        print("PASS: natural multi-monster arrival",flush=True)
        if not combat:
            stop()
            return
        owner.command("hdm goto 8950","Teleported Realmkeeper to room 8950")
        trail.defeat(hero,owner,world,reader,rows[0]["wander"],8950,corpses=isolation is not None)
        checkpoint("wander",hero,owner)
        row=rows[1]
        boss=row["boss"]
        move("go deeper",row["name"],row["number"])
        owner.command("hdm goto 8951","Teleported Realmkeeper to room 8951")
        reward=trail.defeat(hero,owner,world,reader,boss,8951,corpses=isolation is not None)
        checkpoint("guardian",hero,owner)
        trail.assert_absent(hero,row["name"],boss["name"])
        save="hbuild name "+row["name"]
        owner.command(save,"Room 8951 name saved.")
        timer=trail.permanent_state(world,manifest,8951)
        if (timer[:2]!=(boss["id"],row["interval"]) or timer[3:]!=(0,None)
                or not 0<=time.time()-timer[2]<60):
            raise AssertionError("Permanent death timer missing")
        stop()
        hero,owner=launch()
        trail.assert_absent(hero,row["name"],boss["name"])
        if trail.permanent_state(world,manifest,8951)!=timer:
            raise AssertionError("Timer changed at restart")
        saved=trail.saved_hero(hero,world,reader)
        if (saved["xp"],saved["gold"],saved["room"])!=(reward["xp"],reward["gold"],8951):
            raise AssertionError("Earned rewards or saved room changed on restart")
        checkpoint("restart",hero,owner)
        stop()
        # Age only the stopped jail's room. Do not alter the actual interval.
        path=world/coast.path(8951)
        data=bytearray(path.read_bytes())
        layout=manifest["native_layout"]
        struct.pack_into("<i",data,layout["perm"]+layout["ltime"],int(time.time())-timer[1]-2)
        path.write_bytes(data)
        hero,owner=launch()
        for _ in range(3):
            hero.command("look",re.compile(boss["name"],re.I))
        owner.command(save,"Room 8951 name saved.")
        state=trail.permanent_state(world,manifest,8951)
        if state[:2]!=timer[:2] or state[3:]!=(1,boss["name"]):
            raise AssertionError("Incorrect respawn count")
        checkpoint("respawn",hero,owner)
        stop()
        print("PASS: restart, death timer and single respawn",flush=True)
    finally:
        for client in clients:
            client.close()
        if process:
            runtime.stop(process)


def main():
    if os.getuid() or os.getpid()!=1:
        raise RuntimeError("Use a fresh mount, network and PID namespace")
    subprocess.run(["mount","--make-rprivate","/"],check=True)
    iso.loopback()
    if {n for _,n in socket.if_nameindex()}!={"lo"}:
        raise RuntimeError("Unexpected network device")
    candidate=Path(sys.argv[1]).resolve(strict=True)
    output=Path(sys.argv[2]).resolve()
    iso.safe_output(output,candidate)
    digest=sys.argv[3]
    manifest=coast.verify(coast.WORLD,candidate,digest)
    output.mkdir(mode=0o700)
    source=coast.WORLD/"src_3.00"
    reader=output/"reader"
    subprocess.run(["gcc","-m32","-std=gnu99","-DTRAIL_REPLAY","-I",str(source),
        str(coast.HERE/"oceancrest-native-records.c"),str(source/"compress.o"),"-o",str(reader)],check=True)
    root=home.prepare_rootfs(coast.WORLD,reader,output,SimpleNamespace(BINARY=coast.BINARY),[])
    for path in ["rooms/r00001","rooms/r00757","rooms/r01000","objmon/m00","objmon/o00"]:
        (root/path).write_bytes(iso.regular(coast.WORLD/path).read_bytes())
        os.chown(root/path,65534,65534)
    # Copy only the exact street records whose graph and hashes were reviewed
    # during staging. The four modified entrance records are overlaid below.
    for path,sha in manifest["street_hashes"].items():
        raw=coast.stage.read_candidate_file(coast.WORLD,path,coast.native.MAX_ROOM_BYTES)
        if coast.native.digest(raw)!=sha:
            raise RuntimeError("Reviewed city street changed")
        dest=root/path
        dest.write_bytes(raw)
        os.chown(dest,65534,65534)
    for path,sha in manifest["candidate"].items():
        dest=root/path
        dest.write_bytes(coast.stage.read_candidate_file(candidate,path,coast.native.MAX_ROOM_BYTES))
        os.chown(dest,65534,65534)
        if iso.digest(dest)!=sha:
            raise RuntimeError("Trial copy differs")
    if iso.digest(root/"bin/hollowdeep")!=coast.ENGINE:
        raise RuntimeError("Trial executable changed")
    with (output/"engine.log").open("xb") as log:
        play(root,manifest,reader,log)
    if iso.digest(root/"bin/hollowdeep")!=coast.ENGINE:
        raise RuntimeError("Trial executable changed")
    if coast.verify(coast.WORLD,candidate,digest)!=manifest:
        raise RuntimeError("Reviewed world or candidate changed during replay")
    (output/"result.json").write_text(json.dumps(dict(status="passed",manifest=digest,binary=coast.ENGINE,
        test="outskirts",routes=sorted(manifest["access"]),
        rooms=len(manifest["rows"]),checks=["natural-pack","melee-rewards","permanent-death-timer","single-respawn"]),
        sort_keys=True)+"\n")


if __name__=="__main__":
    main()
