"""Inspect real synthetic starters, then benchmark isolated native combat rounds."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import socket
import subprocess
from types import SimpleNamespace

from oceancrest_balance import BINARY, CLASSES, home, iso, runtime, trail

ENGINE = "aba48c59b4bdd8f95f8efab5e679a2f610bb5b548921d8170f2096dd3f7dba70"
MANIFEST = "a7cb8b665a9f9d5944dd99fa974520f59ded609dc46746399e7165af637b6cf7"
TYPES = dict(zip(CLASSES, (1,2,9,3,4,5,10,5,6,7,8,5)))
PROBE = dict(assassin="hide", barbarian="bash", bard="charm", cleric="pray",
             fighter="circle", mage="teach", monk="meditate", necromancer="teach",
             paladin="pray", ranger="haste", thief="peek", warlock="teach")


def build(engine, output):
    fixture = output / "tier-fixture"
    make = output / "tier.mk"
    q = lambda p: shlex.quote(str(p))
    main, obj = output / "main.o", output / "tier.o"
    make.write_text(
        ".PHONY: tier-test\ntier-test:\n"
        f"\t$(CC) $(CFLAGS) -DHD_TIER_FIXTURE -I. -c {q(trail.HERE/'oceancrest-tier-fixture.c')} -o {q(obj)}\n"
        f"\tobjcopy --redefine-sym main=original_main main.o {q(main)}\n"
        f"\t$(CC) $(LDFLAGS) $(filter-out main.o,$(OBJECTS)) {q(main)} {q(obj)} "
        f"-Wl,--wrap=die,--wrap=print,--wrap=broadcast_rom,--wrap=broadcast_rom2 -o {q(fixture)} $(LDLIBS)\n")
    with (output/"build.log").open("xb") as log:
        subprocess.run(["make","-s","-C",str(engine/"src_3.00"),"-f","Makefile","-f",str(make),
                        *(f+"=1" for f in iso.stage.party.FLAGS),"tier-test"],
                       check=True,timeout=45,stdout=log,stderr=subprocess.STDOUT)
    return fixture


def starter(root, folder, profession):
    password = secrets.token_hex(6)
    port = runtime.available_port(None)
    with (folder/"game.log").open("xb") as log:
        proc = subprocess.Popen(["/bin/hollowdeep",str(port),"-r"],cwd=root,
            stdin=subprocess.DEVNULL,stdout=log,stderr=log,env=iso.child_environment(),
            preexec_fn=iso.jail(root))
    client = None
    try:
        client = runtime.connect(port,proc,[password],prompt_pattern=iso.PROMPT)
        trail.create_fighter(client,"Trailhero",password,iso,profession=profession)
        record = {}
        for command in ("skills","spells","inv","eq","look","get axe","wield axe","equipment",PROBE[profession]):
            answer = client.command(command,re.compile(r"\S"),paginate=True)
            record[command] = iso.PROMPT.sub("",answer).strip()
        client.quit()
        runtime.wait_for_completed_quit(port,proc,[password])
        return record
    finally:
        if client:
            client.close()
        iso.stop(proc)


def run(engine, candidate, output, professions, *, binary=ENGINE, create=starter):
    if os.getuid() or os.getpid()!=1:
        raise RuntimeError("Use fresh PID, network and mount namespaces")
    subprocess.run(["mount","--make-rprivate","/"],check=True)
    iso.loopback()
    if {name for _,name in socket.if_nameindex()}!={"lo"}:
        raise RuntimeError("Expected loopback only")
    iso.safe_output(output,candidate)
    if engine in output.parents or iso.digest(iso.regular(engine/BINARY))!=binary:
        raise RuntimeError("Unexpected engine or output path")
    manifest = iso.regular(candidate/"manifest.json")
    if iso.digest(manifest)!=MANIFEST:
        raise RuntimeError("Unexpected encounter data")
    meta=json.loads(manifest.read_text())
    if meta["plan_sha256"]!=iso.digest(trail.stage.PLAN):
        raise RuntimeError("Plan mismatch")
    output.mkdir(mode=0o700)
    fixture=build(engine,output)
    results={}
    for profession in professions:
        folder=output/profession
        folder.mkdir(mode=0o700)
        root=home.prepare_rootfs(engine,fixture,folder,SimpleNamespace(BINARY=BINARY),[])
        for name in ["rooms/r00001","rooms/r00757","objmon/m00","objmon/o00","objmon/m08"]:
            source=candidate if name=="objmon/m08" else Path("/srv/hollowdeep/world")
            dest=root/name
            dest.write_bytes(iso.regular(source/name).read_bytes())
            os.chown(dest,65534,65534)
        if iso.digest(root/"objmon/m08")!=meta["candidate"]["objmon/m08"] or iso.digest(root/"bin/hollowdeep")!=binary:
            raise RuntimeError("Jail copy mismatch")
        record=create(root,folder,profession)
        (folder/"commands.json").write_text(json.dumps(record,indent=2))
        raw=subprocess.check_output(["/bin/ownership-fixture"],cwd=root,timeout=60,
            env=iso.child_environment(),preexec_fn=iso.jail(root),text=True)
        rows=[line.split() for line in raw.splitlines()]
        if len(rows)!=16 or rows[0][:2]!=["starter",str(TYPES[profession])]:
            raise RuntimeError("Unexpected class or incomplete results: "+profession)
        scores=[]
        armed=[]
        for i,mob in enumerate(trail.stage.load_plan()[1],1):
            line=rows[i]
            if line[:3]!=["result",str(i),str(mob["level"])] or len(line)!=6 or not all(0<=int(v)<=100 for v in line[4:]):
                raise RuntimeError("Unexpected tier result")
            scores.append(int(line[4]))
            armed.append(int(line[5]))
        results[profession]=dict(hp=int(rows[0][2]),mp=int(rows[0][3]),saved_items_after_commands=int(rows[0][4]),wins=scores,commands=record, **{("axe_wins" if create is starter else "kit_wins"): armed})
        print(profession,*rows[0][2:],"|",*scores,flush=True)
        print(profession,"axe" if create is starter else "kit",*armed,flush=True)
    (output/"trials.json").write_text(json.dumps(results,indent=2)+"\n")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("engine","candidate","output"):
        parser.add_argument(name,type=Path)
    parser.add_argument("--classes", nargs="+", choices=CLASSES, default=CLASSES)
    args=parser.parse_args()
    run(args.engine.resolve(strict=True),args.candidate.resolve(strict=True),args.output.resolve(), args.classes)
