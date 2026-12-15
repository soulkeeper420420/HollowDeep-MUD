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


def play(world, manifest, reader, log):
    port=runtime.available_port(None)
    password=secrets.token_hex(6)
    clients=[]
    process=None
    rows=manifest["rows"]
    fountain="Oceancrest Memorial Fountain"
    access=manifest["access"]
    owner_prompt=re.compile(r"HP -?\d+/\d+ \| MP -?\d+/\d+ \| Breath --: ")

    def launch(new=False):
        nonlocal process
        process=subprocess.Popen(["/bin/hollowdeep",str(port),"-r"],cwd=world,
            stdin=subprocess.DEVNULL,stdout=log,stderr=log,
            preexec_fn=iso.jail(world),env=iso.child_environment())
        for name,prompt in (("Trailhero",iso.PROMPT),("Realmkeeper",owner_prompt)):
            c=runtime.connect(port,process,[password],prompt_pattern=prompt)
            clients.append(c)
            if new:
                trail.create_fighter(c,name,password,iso)
                if name=="Trailhero":
                    c.command("clear noauto","Auto attack mode enabled.")
            else:
                c.login(name,password,welcome=name+" the ")
        return clients

    def stop():
        for client in clients:
            client.quit()
        runtime.wait_for_completed_quit(port,process,[password])
        clients.clear()
        runtime.stop(process)

    def street_walk(route, returning=False):
        for step in (reversed(access[route]) if returning else access[route]):
            if returning:
                trail.travel(hero,"go "+step["return_direction"],step["return_name"])
            else:
                trail.travel(hero,"go "+step["direction"],step["name"])

    try:
        hero,owner=launch(True)
        owner.command("hdm goto 1000","Teleported Realmkeeper to room 1000")
        owner.command("hdm bring Trailhero","Teleported Trailhero to room 1000")
        hero.command("save","Player saved.")
        for row in rows:
            if not row["back"]:
                street_walk(row["exit"])
            trail.travel(hero,"go "+(row["exit"] if not row["back"] else "deeper"),row["name"])
            if row.get("boss"):
                hero.command("look",re.compile(re.escape(row["boss"]["name"]),re.I))
            if not row["onward"]:
                trail.travel(hero,"go back",rows[row["number"]-coast.FIRST-1]["name"])
                trail.travel(hero,"out",row["entry_name"])
                street_walk(row["exit"],returning=True)
                hero.command("look",fountain)
                print("PASS: route",row["exit"],"and return",flush=True)
        street_walk("dunes")
        trail.travel(hero,"go dunes",rows[0]["name"])
        start=time.monotonic()
        while True:
            view=hero.command("look",rows[0]["name"])
            if re.search(r"(?:two|three|2|3) sand hoppers just arrived",view,re.I):
                break
            if time.monotonic()-start>240:
                raise AssertionError("No simultaneous pack observed")
            time.sleep(1)
        print("PASS: natural multi-monster arrival",flush=True)
        owner.command("hdm goto 8950","Teleported Realmkeeper to room 8950")
        trail.defeat(hero,owner,world,reader,rows[0]["wander"],8950,corpses=True)
        row=rows[1]
        boss=row["boss"]
        trail.travel(hero,"go deeper",row["name"])
        owner.command("hdm goto 8951","Teleported Realmkeeper to room 8951")
        trail.defeat(hero,owner,world,reader,boss,8951,corpses=True)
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
        test="outskirts",routes=sorted(access for access in manifest["access"]),
        rooms=len(manifest["rows"]),checks=["natural-pack","melee-rewards","permanent-death-timer","single-respawn"]),
        sort_keys=True)+"\n")


if __name__=="__main__":
    main()
