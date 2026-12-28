#!/usr/bin/env python3
"""Build and play exact public native targeting in a fresh localhost world."""
import argparse
import importlib.util
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import time

from stage_native import stage

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

def run(args):
    manage=module("target_manage",ROOT/"engine/manage.py")
    runtime=module("target_runtime",ROOT/"engine/tests/test_runtime.py")
    with tempfile.TemporaryDirectory(prefix="hollowdeep-target-replay-") as temp:
        base=Path(temp)
        world=manage.prepare_archive(args.archive.resolve(strict=True),base/"world","Realmkeeper")
        cumulative=base/"party-source"
        subprocess.run([sys.executable,"-B",str(ROOT/"deploy/party-finder/stage_native.py"),
                        "--source",str(world/manage.SOURCE_DIR),"--output",str(cumulative)],check=True,timeout=45)
        source=base/"target-source"
        stage(cumulative,source)
        env=os.environ.copy(); env["CC"]=args.cc
        subprocess.run(["sh",str(HERE/"test_native.sh"),str(source)],env=env,check=True,timeout=60)
        fixture=base/"fixture"
        subprocess.run([args.cc,"-std=gnu99","-O2","-Wall","-Wextra","-Werror",
                        "-I",str(source),str(HERE/"replay_fixture.c"),"-o",str(fixture)],check=True,timeout=45)
        with (world/"target-keywords-fixture.marker").open("x") as marker:
            marker.write("target-fixture\n")
        subprocess.run([str(fixture)],cwd=world,check=True,timeout=15)
        build=subprocess.run(["make","-C",str(source),"-j2",f"CC={args.cc}"],
                             stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=240)
        if build.returncode: raise RuntimeError("Staged build failed:\n"+build.stdout[-8000:])
        executable=source/"frp.new"
        if executable.read_bytes()[:5] != b"\x7fELF\x01":
            raise RuntimeError("Expected native ELF32")
        port=runtime.available_port(None)
        passwords=[secrets.token_hex(6) for _ in range(3)]
        env["HOLLOWDEEP_BIND"]="127.0.0.1"
        process=None; clients=[]
        with (base/"engine.log").open("ab") as log:
            try:
                process=subprocess.Popen([str(executable),str(port),"-r"],cwd=world,
                                         env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
                def create(name,password,prompt=runtime.PROMPT):
                    c=runtime.connect(port,process,passwords,prompt_pattern=prompt)
                    clients.append(c); c.create(name,password); return c
                hero=create("Targethero",passwords[0])
                owner=create("Realmkeeper",passwords[1],runtime.PLAIN_PROMPT)
                owner.send("*monster 910")
                owner.command("look bill","You see Barnacle Bill.")
                hero.command("look bill",("You see Barnacle Bill.","A disposable target-keyword test creature."))
                hero.command("look barnacle","You see Barnacle Bill.")
                hero.command("look barn","You see Barnacle Bill.")
                hero.command("look barnacle 2","You don't see that here.")
                owner.command("look barnacle","You don't see that here.")
                owner.command("look bill","You see Barnacle Bill.")
                # The fixture remains harmless. Reaching the native MUNKIL
                # message proves ordinary attack resolved the intended monster.
                deadline=time.monotonic()+45
                while True:
                    reply=hero.command("kill barnacle",re.compile(r"You cannot harm him\.|Please wait [1-9][0-9]* more seconds?\."))
                    if "You cannot harm him." in reply: break
                    if time.monotonic() > deadline: raise RuntimeError("Native attack cooldown did not clear")
                    time.sleep(1)
                # Ensure the new fallback does not intercept the exact old
                # player target in monster-first look dispatch.
                peer=create("Barnacle",passwords[2])
                hero.command("look barnacle",re.compile(r"You see Barnacle the\s+"))
                peer.quit()
                runtime.wait_for_completed_quit(port,process,passwords)
                owner.send("*monster 911")
                owner.command("look bray","You see Barnacle Bray.")
                hero.command("look bray","You see Barnacle Bray.")
                hero.command("look barnacle","You don't see that here.")
                hero.command("look bill","You see Barnacle Bill.")
                # An old case-sensitive match beats the ambiguous fallbacks,
                # and an out-of-range legacy ordinal stays absent.
                owner.send("*monster 912")
                owner.command("look crab","You see barnacle crab.")
                hero.command("look barnacle","You see barnacle crab.")
                hero.command("look barnacle 2","You don't see that here.")
                print("PASS: native look/kill first-word target, legacy keys/ordinal/player and DM behavior, ambiguous refusal")
            finally:
                for client in clients: client.close()
                runtime.stop(process)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive",type=Path,required=True)
    parser.add_argument("--cc",default="gcc")
    try: run(parser.parse_args())
    except (OSError,RuntimeError,subprocess.SubprocessError) as exc:
        raise SystemExit(f"Target replay failed: {exc}")
