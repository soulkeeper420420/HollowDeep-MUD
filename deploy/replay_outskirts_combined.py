#!/usr/bin/env python3
"""Test the exact combined native release in a disposable loopback-only realm.

Only bounded reviewed room/template files are copied from the world.
Every character and collection record in the replay is synthetic. The
worker cannot issue a receipt without both complete native route/combat
replay and collection checks, plus the exhaustive native reward harness.
"""
import argparse
import json
import os
from pathlib import Path
import re
import signal
import socket
import struct
import subprocess
import sys
from types import SimpleNamespace

import activate_outskirts_combined as release
import replay_outskirts as routes
import outskirts_book_hooks as registry
import test_outskirts_bestiary as regression

coast, support = release.coast, release.support
iso,home=routes.iso,routes.home


def checksum(kills,drops):
    value=2166136261
    for k,d in zip(kills,drops):
        value=((((value^k)*16777619)&0xffffffff)^d)*16777619&0xffffffff
    return value


def encode(kills,drops):
    return struct.pack("<"+"I"*(2+2*len(kills)),1,*kills,*drops,checksum(kills,drops))


def decode(raw,count):
    if len(raw)!=4*(2+2*count):
        raise ValueError("Unexpected synthetic collection record length")
    fields=struct.unpack("<"+"I"*(2+2*count),raw)
    kills,drops=fields[1:count+1],fields[count+1:-1]
    if fields[0]!=1 or checksum(kills,drops)!=fields[-1]:
        raise ValueError("Synthetic collection checksum mismatch")
    return kills,drops


class Collections:
    ORDER=("before","wander","guardian","restart","respawn")

    def __init__(self,root,owner_uid=65534):
        self.root=root
        self.scope="portable" if owner_uid is None else "private"
        data=root/"hollowdeep-data"
        self.legacy=data/"bestiary-Trailhero.v1"
        self.new=data/"outskirts-bestiary-Trailhero.v1"
        self.owner=data/"outskirts-bestiary-Realmkeeper.v1"
        self.legacy_bytes=encode([1]+[0]*17,[1]+[0]*17)
        # This seed is a synthetic original-format discovery, not a copy of
        # a production player's book.
        with self.legacy.open("xb") as f:
            f.write(self.legacy_bytes)
        if owner_uid is not None:
            os.chown(self.legacy,owner_uid,owner_uid)
        self.legacy.chmod(0o600)
        self.labels=[]
        self.first=None
        self.final=None

    def preserved(self):
        if iso.regular(self.legacy).read_bytes()!=self.legacy_bytes:
            raise AssertionError("The original book was modified by the new collection")
        if self.owner.exists() or self.owner.is_symlink():
            raise AssertionError("Observer unexpectedly acquired personal collection records")

    def observe(self,label,hero,owner):
        if len(self.labels)>=len(self.ORDER) or label!=self.ORDER[len(self.labels)]:
            raise AssertionError("Incomplete or reordered private collection replay")
        self.preserved()
        hero.command("bestiary","1/18 discovered")
        owner.command("bestiary outskirts","0/29 discovered")
        if label=="before":
            if self.new.exists() or self.new.is_symlink():
                raise AssertionError("New synthetic character already has outskirts progress")
            hero.command("bestiary outskirts","0/29 discovered")
        else:
            raw=iso.regular(self.new).read_bytes()
            kills,drops=decode(raw,29)
            # The first pack room supplies Sand hopper (slot 0); the next
            # room supplies Brassback (slot 2). No other kill may be credited.
            expected=[0]*29
            expected[0]=1
            if label!="wander":
                expected[2]=1
            if tuple(expected)!=kills or any(
                    d & ~(4 if i==2 else 3 if i==0 else 0)
                    or (not kills[i] and d) for i,d in enumerate(drops)):
                raise AssertionError("Unexpected outskirts kill or gear credit")
            if label=="wander":
                self.first=drops[0]
            elif self.first!=drops[0]:
                raise AssertionError("The earlier recorded drop state changed")
            count=1 if label=="wander" else 2
            hero.command("bestiary outskirts",f"{count}/29 discovered")
            for index in (0,) if count==1 else (0,2):
                entry=registry.registry()[index]
                view=hero.command("bestiary outskirts "+entry[5],
                                  entry[4]+" | Kills: 1")
                flags=drops[index]
                # Verify whichever item was actually rolled. Do not force
                # a signature on the real native server; exact rates are
                # checked separately for every roll by the native harness.
                if flags:
                    choice=(registry.SIGNATURE[entry[6]] if flags==4 else
                            registry.RARE[entry[3]] if flags==2 else
                            registry.TRAIL[entry[1]-1])
                    if choice[0] not in view or flags not in (1,2,4):
                        raise AssertionError("Observed equipment did not match the native registry")
                    if (label=="wander" and index==0) or (label=="guardian" and index==2):
                        hero.command("look",re.compile(re.escape(choice[0]),re.I))
                elif "No equipment recorded yet." not in view:
                    raise AssertionError("Failed loot roll was recorded as equipment")
            if label=="guardian":
                self.final=raw
            if label in ("restart","respawn") and raw!=self.final:
                raise AssertionError("New collection changed across server restart")
        self.preserved()
        self.labels.append(label)
        print("PASS:",self.scope,"collection checkpoint",label,flush=True)

    def finish(self):
        self.preserved()
        if tuple(self.labels)!=self.ORDER or iso.regular(self.new).read_bytes()!=self.final:
            raise AssertionError("Combined collection replay incomplete")


def verify(config):
    return release.review(coast.WORLD,Path(config["parent"]),config["parent_pin"],
                          Path(config["rooms"]),config["rooms_pin"],
                          Path(config["engine"]),config["engine_pin"])


def copy(root,relative,data):
    dest=root/relative
    dest.write_bytes(data)
    dest.chmod(0o600)
    os.chown(dest,65534,65534)
    if dest.read_bytes()!=data:
        raise RuntimeError("Isolated reviewed world copy changed")


def worker(path):
    cfg=json.loads(support.regular(path))
    if (os.geteuid()!=0 or os.getpid()!=1 or
            any(iso.namespaces()[name]==cfg["host_namespaces"][name] for name in ("net","mnt","pid"))):
        raise RuntimeError("Require private mount, network and PID namespaces")
    subprocess.run(["mount","--make-rprivate","/"],check=True,timeout=5)
    iso.loopback()
    if {name for _,name in socket.if_nameindex()}!={"lo"}:
        raise RuntimeError("Require loopback-only networking")
    output=path.parent
    checked=verify(cfg)
    world,engine=checked["world"],checked["engine"]
    engine_dir,rooms_dir=Path(cfg["engine"]),Path(cfg["rooms"])
    source=engine_dir/"src_3.00"
    # Compiles against the exact staged native headers and checks all
    # 2,900 valid equipment rolls, including two signature successes/100.
    regression.check(source)
    reader=output/"reader"
    subprocess.run(["gcc","-m32","-std=gnu99","-DTRAIL_REPLAY","-I",str(source),
                    str(coast.HERE/"oceancrest-native-records.c"),
                    str(source/"compress.o"),"-o",str(reader)],check=True,timeout=30)
    root=home.prepare_rootfs(engine_dir,reader,output,SimpleNamespace(BINARY=coast.BINARY),[])
    for relative in ("rooms/r00001","rooms/r00757","objmon/m00","objmon/o00"):
        copy(root,relative,iso.regular(coast.WORLD/relative).read_bytes())
    for relative,sha in world["street_hashes"].items():
        data=coast.stage.read_candidate_file(coast.WORLD,relative,coast.native.MAX_ROOM_BYTES)
        if support.digest(data)!=sha:
            raise RuntimeError("Reviewed city approach changed")
        copy(root,relative,data)
    for relative,sha in world["candidate"].items():
        data=coast.stage.read_candidate_file(rooms_dir,relative,coast.native.MAX_ROOM_BYTES)
        if support.digest(data)!=sha:
            raise RuntimeError("Reviewed world candidate changed")
        copy(root,relative,data)
    binary=root/"bin/hollowdeep"
    if iso.digest(binary)!=engine["candidate"][coast.BINARY]:
        raise RuntimeError("Wrong isolated native executable")
    collection=Collections(root)
    with (output/"engine.log").open("xb") as log:
        routes.play(root,world,reader,log,observe=collection.observe)
    collection.finish()
    if iso.digest(binary)!=engine["candidate"][coast.BINARY] or verify(cfg)!=checked:
        raise RuntimeError("Reviewed release inputs changed during replay")
    with (output/"result.json").open("x") as f:
        json.dump(release.receipt_for(checked),f,sort_keys=True)
        f.write("\n")


def run(args):
    if os.geteuid()!=0:
        raise RuntimeError("Run from the authorized private native host")
    os.umask(0o077)
    engine,rooms=args.engine.resolve(strict=True),args.rooms.resolve(strict=True)
    parent=args.parent.resolve(strict=True)
    for candidate in (engine,rooms):
        if any(candidate==p or p in candidate.parents for p in iso.FORBIDDEN_ROOTS):
            raise RuntimeError("Do not replay from a production directory")
    output=iso.safe_output(args.output,engine)
    iso.safe_output(output,rooms)
    checked=release.review(coast.WORLD,parent,args.parent_sha256,rooms,args.rooms_sha256,
                           engine,args.engine_sha256)
    output.mkdir(mode=0o700)
    path=output/"config.json"
    cfg={"host_namespaces":iso.namespaces(),"parent":str(parent),"parent_pin":args.parent_sha256,
         "rooms":str(rooms),"rooms_pin":args.rooms_sha256,"engine":str(engine),"engine_pin":args.engine_sha256}
    with path.open("x") as f:
        json.dump(cfg,f,sort_keys=True)
    with (output/"replay.log").open("xb") as log:
        process=subprocess.Popen(["unshare","--mount","--net","--pid","--fork","--kill-child=KILL","--mount-proc",
            sys.executable,"-B",str(Path(__file__).resolve()),"--worker",str(path)],
            stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            if process.wait(timeout=1200):
                raise RuntimeError("Review the private combined replay log")
        except subprocess.TimeoutExpired:
            os.killpg(process.pid,signal.SIGKILL)
            process.wait(timeout=5)
            raise
    receipt=output/"result.json"
    if verify(cfg)!=checked:
        raise RuntimeError("Candidate changed during private replay")
    digest=support.digest(support.regular(receipt))
    release.verify_receipt(checked,receipt,digest)
    print("PRIVATE COMBINED REPLAY PASSED",digest,flush=True)


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--worker":
        worker(Path(sys.argv[2]))
    else:
        parser=argparse.ArgumentParser(description=__doc__)
        release.arguments(parser)
        parser.add_argument("output",type=Path)
        run(parser.parse_args())
