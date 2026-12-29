"""Materialize disconnected native navigation records on a fresh private stage.

Compile C room/exit constants against actual 32-bit headers and extract raw
sections; no executable or generated code runs. Reproduce exact reservation
against the protected source world before making a new stage. No spawn, NPC,
loot, quest, spell, optional-exit or entrance activation in this milestone.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

from audit_world import get_abi
from reserve_region import (canonical,digest,private_read,read_pinned,require,
                            reserve,strict_json,write_new_private,SHA)

ROOM_BYTES=480
EXIT_BYTES=44
FLAGS_OFFSET=184
ROOM_FLAGS=0x18 # RNOKIL=11, RNOTEL=12 within byte 1

def text_bytes(value,maximum,label):
    require(isinstance(value,str) and bool(value),label+" missing")
    try:raw=value.encode("ascii")
    except UnicodeEncodeError:raise ValueError(label+" must be ASCII") from None
    require(len(raw)<maximum and all(32<=b<=126 or (b==10 and label=="description") for b in raw),
            label+" exceeds field or contains unsafe control")
    return raw

def literal(raw):
    # Encode every byte, including quote/backslash, as its own C escape.
    return '"'+''.join('\\x%02x'%b for b in raw)+'"'

def int32(value):return struct.pack("<i",value)
def short(value):return struct.pack("<h",value)

def room_fields(manifest,plan):
    rooms=manifest["rooms"];mapping=plan["mapping"]["rooms"]
    require(set(mapping)=={r["key"] for r in rooms},"room mapping differs")
    data=[];deferred=[]
    for r in rooms:
        rid=mapping[r["key"]];title=text_bytes(r["title"],80,"room title")
        desc=text_bytes(r["description"],4096,"description")
        links=[]
        for direction,e in sorted(r["exits"].items()):
            if "optional" in e:
                deferred.append(dict(source=rid,direction=direction,destination=mapping[e["to"]],
                                     capability=e["optional"],enabled=False))
                continue
            links.append((text_bytes(direction,20,"exit name"),mapping[e["to"]]))
        require(links and len(links)<=10,"ordinary exit count outside reviewed bounds")
        data.append(dict(number=rid,title=title,desc=desc,links=links,safe=r["safe"]))
    return data,deferred

def compile_records(fields,source_dir,abi,work:Path):
    # Only validated literal data reaches the generated translation unit.
    # Compile against exact private candidate headers, never infer offsets
    # from the host's 64-bit compiler or load a supplied shared library.
    source=work/"records.c";obj=work/"records.o";rr=work/"rooms.bin";ee=work/"exits.bin"
    assertions='''
#include "mstruct.h"
#define ASSERT(e) _Static_assert((e),#e)
ASSERT(sizeof(void*)==4 && sizeof(long)==4);
ASSERT(sizeof(room)==480 && sizeof(exit_)==44);
ASSERT(__builtin_offsetof(room,rom_num)==0 && __builtin_offsetof(room,name)==2);
ASSERT(__builtin_offsetof(room,flags)==184 && __builtin_offsetof(exit_,room)==20);
ASSERT(RNOKIL==11 && RNOTEL==12);
ASSERT(RMAX==%d && CMAX==%d && OMAX==%d);
'''%(abi["RMAX"],abi["CMAX"],abi["OMAX"])
    lines=[assertions,'const room hd_rooms[] __attribute__((section(".hd_rooms"),used,aligned(1))) = {']
    for r in fields:
        lines.append('{.rom_num=%d,.name=%s,.flags={[RNOKIL/8]=(1U<<(RNOKIL%%8))|(1U<<(RNOTEL%%8))}},'%
                     (r["number"],literal(r["title"])))
    lines+=['};','const exit_ hd_exits[] __attribute__((section(".hd_exits"),used,aligned(1))) = {']
    for r in fields:
        for direction,dest in r["links"]:
            lines.append('{.name=%s,.room=%d},'%(literal(direction),dest))
    lines.append('};')
    source.write_text("\n".join(lines)+"\n",encoding="ascii")
    subprocess.run(["cc","-m32","-std=gnu11","-Wall","-Wextra","-Werror","-fno-pic","-fno-pie","-I",str(source_dir.resolve()),"-c",str(source),"-o",str(obj)],
                   check=True,capture_output=True,timeout=30)
    elf=obj.read_bytes()
    require(elf[:6]==b"\x7fELF\x01\x01" and struct.unpack_from("<H",elf,18)[0]==3,"not little-endian ELF32 i386")
    reloc=subprocess.check_output(["readelf","-r",str(obj)],text=True,timeout=10)
    require("There are no relocations" in reloc,"unexpected native record relocations")
    subprocess.run(["objcopy","--dump-section",f".hd_rooms={rr}","--dump-section",f".hd_exits={ee}",str(obj)],
                   check=True,capture_output=True,timeout=15)
    room_bytes=rr.read_bytes();exit_bytes=ee.read_bytes()
    require(len(room_bytes)==len(fields)*ROOM_BYTES and
            len(exit_bytes)==sum(len(r["links"]) for r in fields)*EXIT_BYTES,"native data section width changed")
    return room_bytes,exit_bytes

def zero_filled_expected(size,patches):
    data=bytearray(size)
    for offset,raw in patches:data[offset:offset+len(raw)]=raw
    return bytes(data)

def build_files(fields,room_bytes,exit_bytes):
    files={};cursor=0
    for i,r in enumerate(fields):
        header=room_bytes[i*ROOM_BYTES:(i+1)*ROOM_BYTES]
        expected=zero_filled_expected(ROOM_BYTES,[(0,short(r["number"])),(2,r["title"]),
                                                  (FLAGS_OFFSET+1,bytes([ROOM_FLAGS]))])
        # Prove no pointer fields, monster tables, timers, hidden exits or
        # additional flags have been written by the native ABI compiler.
        require(header==expected,"unexpected native room fields")
        exits=[]
        for name,to in r["links"]:
            actual=exit_bytes[cursor:cursor+EXIT_BYTES];cursor+=EXIT_BYTES
            require(actual==zero_filled_expected(EXIT_BYTES,[(0,name),(20,short(to))]),"unexpected exit fields")
            exits.append(actual)
        # Native read_rom format: room, exits, zero embedded mobs, zero
        # items, then short/long/object descriptions with explicit lengths.
        short_text=r["title"]+b"\0";long_text=r["desc"]+b"\0"
        body=header+int32(len(exits))+b"".join(exits)+bytes(8)
        body+=int32(len(short_text))+short_text+int32(len(long_text))+long_text+int32(0)
        files[f"rooms/r{r['number']:05d}"]=body
    require(cursor==len(exit_bytes),"unused exit data")
    return files

def read_room(raw):
    """Independent exact decoder for the new empty-room subset."""
    require(len(raw)>=ROOM_BYTES+24,"short room")
    rid=struct.unpack_from("<h",raw,0)[0]
    title=raw[2:82].split(b"\0",1)[0];p=ROOM_BYTES
    def readint():
        nonlocal p
        require(p+4<=len(raw),"truncated native count")
        n=struct.unpack_from("<i",raw,p)[0];p+=4;return n
    n=readint();require(0<n<=10,"invalid exit count")
    links={}
    for _ in range(n):
        require(p+EXIT_BYTES<=len(raw),"truncated native exit")
        e=raw[p:p+EXIT_BYTES];p+=EXIT_BYTES
        name=e[:20].split(b"\0",1)[0]
        require(name and name not in links,"invalid exit name")
        links[name]=struct.unpack_from("<h",e,20)[0]
    require(readint()==0 and readint()==0,"unexpected native entities")
    texts=[]
    for _ in range(3):
        n=readint();require(0<=n<=4096 and p+n<=len(raw),"invalid native description")
        t=raw[p:p+n];p+=n;require(not n or (t[-1]==0 and b"\0" not in t[:-1]),"invalid description framing")
        texts.append(t[:-1] if n else b"")
    require(p==len(raw) and texts[0]==title and texts[1] and not texts[2],"room trailer mismatch")
    return rid,title,links,texts[1]

def bind_population(manifest,plan,deferred):
    m=plan["mapping"];rooms=m["rooms"]
    monsters=[]
    for mob in manifest["monsters"]:
        monsters.append(dict(rule_key=manifest["region"]+":"+mob["key"],template_id=m["monsters"][mob["key"]],
            kind=mob["kind"],level=mob["level"],habitat=[{"room":rooms[k],"cap":next(r["room_cap"] for r in manifest["rooms"] if r["key"]==k)} for k in mob["habitat"]],
            pack=mob["pack"],seconds=mob["seconds"],persist_clock=mob["persist_clock"],
            rare_variant_permyriad=mob["rare_variant_permyriad"],stat_budget=mob["stat_budget"],
            loot=[dict(item_id=m["items"][x["item"]],chance_permyriad=x["chance_permyriad"]) for x in mob["loot"]],enabled=False))
    npcs=[dict(template_id=m["npcs"][npc["key"]],room=rooms[npc["room"]],services=npc["services"],enabled=False) for npc in manifest["npcs"]]
    return dict(schema=1,region=manifest["region"],zone_cap=manifest["zone_cap"],enabled=False,
                population=monsters,npcs=npcs,items=[dict(template_id=m["items"][i["key"]],kind=i["kind"],role=i["role"],rarity=i["rarity"],expires=False,enabled=False) for i in manifest["items"]],
                optional_exits=deferred,quests_enabled=False,learning_enabled=False)

def materialize(manifest_raw,plan,source_dir,abi):
    manifest=strict_json(manifest_raw)
    require(plan["status"]=="private-reservation-plan-only" and plan["external_connection"] is None and
            plan["manifest_sha256"]==digest(manifest_raw) and not plan["activation_authorized"],"unverified region reservation")
    fields,deferred=room_fields(manifest,plan)
    with tempfile.TemporaryDirectory(prefix="hd-nav-") as td:
        rb,eb=compile_records(fields,source_dir,abi,Path(td))
    files=build_files(fields,rb,eb)
    for r in fields:
        number,title,links,desc=read_room(files[f"rooms/r{r['number']:05d}"])
        require((number,title,links,desc)==(r["number"],r["title"],dict(r["links"]),r["desc"]),"native readback differs")
    files["population-plan.json"]=canonical(bind_population(manifest,plan,deferred))
    meta=dict(schema=1,region=manifest["region"],status="disconnected-empty-navigation-stage",
              room_count=len(fields),ordinary_directed_links=sum(len(r["links"]) for r in fields),
              deferred_optional_directed_links=len(deferred),counts=plan["counts"],
              reservation_sha256=digest(canonical(plan)),candidate_abi_sha256=digest(canonical(abi)),
              files={name:digest(raw) for name,raw in sorted(files.items())},
              active_combat_templates=0,active_npcs=0,active_items=0,external_connection=None,
              activation_authorized=False)
    files["stage-manifest.json"]=canonical(meta)
    return files,meta

def write_stage(destination,files,world):
    require(not destination.resolve().is_relative_to(world.resolve()),"stage must be outside protected world")
    # No overwrite, no following links, cleanup only our newly reserved root.
    destination.mkdir(mode=0o700)
    try:
        (destination/"rooms").mkdir(mode=0o700)
        for name,raw in files.items():write_new_private(destination/name,raw,world)
    except BaseException:
        shutil.rmtree(destination)
        raise

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("world","installed_src","candidate_src","manifest","review","references","reservation","destination"):p.add_argument(arg,type=Path)
    p.add_argument("--review-sha256",required=True);p.add_argument("--reservation-sha256",required=True)
    p.add_argument("--builders",type=Path);p.add_argument("--verify-sha256")
    a=p.parse_args()
    _,review_raw=read_pinned(a.review,a.review_sha256)
    _,reservation_raw=read_pinned(a.reservation,a.reservation_sha256)
    installed,target=get_abi(a.installed_src),get_abi(a.candidate_src)
    raw=private_read(a.manifest)
    plan=reserve(a.world,installed,target,a.builders or a.world/"hollowdeep-data/builders.db",raw,review_raw,private_read(a.references))
    require(canonical(plan)==reservation_raw,"private reservation differs from exact reproducible plan")
    files,meta=materialize(raw,plan,a.candidate_src,target)
    sha=digest(files["stage-manifest.json"])
    if a.verify_sha256:
        require(SHA.fullmatch(a.verify_sha256) and sha==a.verify_sha256,"stage checksum differs")
        require(a.destination.is_dir() and not a.destination.is_symlink() and not (a.destination/"rooms").is_symlink(),"unsafe stage")
        actual={p.relative_to(a.destination).as_posix() for p in a.destination.rglob("*") if not p.is_dir() or p.is_symlink()}
        require(actual==set(files),"stage file inventory differs")
        require(all(private_read(a.destination/name)==data for name,data in files.items()),"stage bytes differ")
    else:write_stage(a.destination,files,a.world)
    print(json.dumps({"region":meta["region"],"room_count":meta["room_count"],"ordinary_directed_links":meta["ordinary_directed_links"],
        "deferred_optional_directed_links":meta["deferred_optional_directed_links"],"stage_sha256":sha,
        "verified":bool(a.verify_sha256),"active_combat_templates":0,"activation_authorized":False},sort_keys=True))
if __name__=="__main__":main()
