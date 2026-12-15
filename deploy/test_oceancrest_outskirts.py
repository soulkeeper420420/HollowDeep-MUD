#!/usr/bin/env python3
"""Verify all four separated districts on the pinned original world and ABI.

This is a disposable world-layout/record test with optional native socket
replay. Neither mode accesses live records or issues a private receipt.
"""
import argparse
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

import outskirts as coast
from test_oceancrest_beginner_hunts import manage

READER = r'''
#include <stdio.h>
#include <stdlib.h>
#include "mstruct.h"
int main(int argc, char **argv)
{
    creature m;
    FILE *f;
    unsigned i;
    if (argc != 2 || sizeof m != 1184 || MFILESIZE != 100) return 1;
    f=fopen(argv[1],"rb");
    if (!f) return 2;
    for (i=0;i<100;i++) {
        if (fread(&m,sizeof m,1,f)!=1) return 3;
        if (!m.name[0]) continue;
        printf("%u\t%s\t%s\t%d\t%d\t%d\t%ld\t%ld\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\n",
            i,m.name,m.key[0],m.type==MONSTER,m.level,m.hpmax,m.experience,m.gold,
            m.ndice,m.sdice,m.armor,m.thaco,m.numwander,
            !!(m.flags[MNRGLD/8]&(1U<<(MNRGLD%8))),
            !!(m.flags[MAGGRE/8]&(1U<<(MAGGRE%8))),
            !!(m.flags[MPERMT/8]&(1U<<(MPERMT%8))));
    }
    if (fgetc(f)!=EOF || fclose(f)) return 4;
    return 0;
}
'''


def edges(number, raw):
    records, end = coast.native._exits(number, raw)
    return [(coast.native._name(e[:20]), struct.unpack_from("<h",e,20)[0])
            for e in records], end


def verify(world, folder, cc):
    writer=folder/"writer"
    coast.stage.compile_writer(world/"src_3.00",writer,cc)
    routes, streets=coast.access_routes(world)
    # Test pins are derived only from the freshly extracted, pinned stock
    # archive. The private operator supplies independently reviewed pins.
    pins={str(n):streets[coast.path(n)] for n,_ in coast.ENTRANCES.values()}
    files,manifest=coast.plan_world(world,writer,pins)
    rows,mobs=coast.encounters()
    assert manifest["access"]==routes and manifest["street_hashes"]==streets
    assert manifest["rows"]==rows
    targets={coast.path(n) for n,_ in coast.ENTRANCES.values()}
    new_rooms={coast.path(n) for n in range(coast.FIRST,coast.END)}
    assert len(targets)==4 and len(new_rooms)==21
    assert set(files)==targets|new_rooms|{coast.TABLE}
    assert len(files)==26 and coast.path(1000) not in files
    assert set(streets)&set(files)==targets
    assert len([r for r in rows if r["wander"]["pack"]>1])==12
    assert len([r for r in rows if "boss" in r])==8
    assert {r["level"] for r in rows}==set(range(1,16))
    assert all(m["xp"]>0 and m["gold"]>0 for m in mobs)

    for key,(entry,name) in coast.ENTRANCES.items():
        row=next(r for r in rows if r["exit"]==key)
        old=coast.read_room(world,entry)
        fresh=files[coast.path(entry)]
        before,old_end=edges(entry,old)
        after,new_end=edges(entry,fresh)
        assert fresh[:480]==old[:480] and fresh[new_end:]==old[old_end:]
        assert after==before+[(key,row["number"])]
        assert routes[key][-1]["room"]==entry and routes[key][-1]["name"]==name
        current=1000
        for step in routes[key]:
            assert step["return_room"]==current
            current=step["room"]
        assert current==entry
        print(f"PASS: {key} entry at {entry} {name}; {len(routes[key])} existing street steps",flush=True)

    sizes=manifest["native_layout"]
    for row in rows:
        raw=files[coast.path(row["number"])]
        assert raw[sizes["traffic"]]==row["traffic"] in (55,65)
        assert struct.unpack_from("<10h",raw,sizes["random"])==(row["wander"]["id"],)*10
        expected=row.get("boss",{}).get("id",0)
        assert struct.unpack_from("<h",raw,sizes["perm"]+sizes["misc"])[0]==expected
        assert struct.unpack_from("<i",raw,sizes["perm"]+sizes["interval"])[0]==row["interval"]
        got,_=edges(row["number"],raw)
        want=[("out",row["entry"])]
        if row["back"]: want.append(("back",row["number"]-1))
        if row["onward"]: want.append(("deeper",row["number"]+1))
        assert got==want

    reader=folder/"reader"
    subprocess.run([cc,"-m32","-std=gnu99","-Wall","-Wextra","-Werror","-I",
                    str(world/"src_3.00"),"-x","c","-","-o",str(reader)],
                   input=READER,text=True,check=True,timeout=30)
    table=folder/"table"
    table.write_bytes(files[coast.TABLE])
    result=subprocess.check_output([str(reader),str(table)],text=True,timeout=5)
    seen=set()
    for line in result.splitlines():
        slot,name,keyword,*nums=line.split("\t")
        mob=next(m for m in mobs if m["id"]%100==int(slot))
        assert name==mob["name"] and keyword==mob["keyword"]
        assert list(map(int,nums))==[1,*[mob[k] for k in
            ("level","hp","xp","gold","dice","sides","armor","thaco","pack")],1,0,0]
        seen.add(int(slot))
    assert seen=={m["id"]%100 for m in mobs}
    for slot in set(range(100))-seen:
        assert files[coast.TABLE][slot*1184:(slot+1)*1184]==bytes(1184)

    def refuses(test_pins=pins):
        try:
            coast.plan_world(world,writer,test_pins)
        except ValueError:
            return
        raise AssertionError("Unsafe world collision accepted")

    refuses({**pins,"1009":"0"*64})
    refuses({k:v for k,v in pins.items() if k!="1009"})
    for relative in (coast.TABLE,coast.path(coast.FIRST)):
        occupied=world/relative
        assert not occupied.exists()
        occupied.write_bytes(b"occupied")
        try:
            refuses()
            assert occupied.read_bytes()==b"occupied"
        finally:
            occupied.unlink()
    existing=world/coast.path(1000)
    raw=existing.read_bytes()
    changed=bytearray(raw)
    struct.pack_into("<h",changed,sizes["random"],901)
    existing.write_bytes(changed)
    try:
        refuses()
    finally:
        existing.write_bytes(raw)
    assert coast.plan_world(world,writer,pins)==(files,manifest)
    for relative,sha in streets.items():
        assert coast.native.digest((world/relative).read_bytes())==sha
    print("PASS: 26 exact targets; 21 random rooms, 8 fixed guardians, 12 pack rooms; all 29 native monster records",flush=True)
    print("PASS: original street and entity bytes unchanged; bad pins, existing slots and spawn references refused",flush=True)
    import copy
    from oceancrest_streets import add_streets
    city,extended=files.copy(),copy.deepcopy(manifest)
    add_streets(world,writer,city,extended)
    assert len(city)==41 and len(extended["streets"])==15
    assert sum("boss" in row for row in extended["streets"].values())==4
    assert sum(row["wander"]["pack"]==2 for row in extended["streets"].values())==8
    assert city[coast.TABLE][:30*1184]==files[coast.TABLE][:30*1184]
    table.write_bytes(city[coast.TABLE])
    records={int(parts[0]):parts[1:] for parts in (line.split("\t") for line in
        subprocess.check_output([str(reader),str(table)],text=True,timeout=5).splitlines())}
    assert set(records)==set(range(1,49))
    for number,street in extended["streets"].items():
        rel=coast.path(int(number))
        old=coast.read_room(world,int(number))
        data=city[rel]
        assert old[:sizes["random"]]==data[:sizes["random"]]
        assert old[sizes["perm"]+12:]==data[sizes["perm"]+12:]
        assert data[sizes["traffic"]]==street["traffic"] in (42,48)
        assert struct.unpack_from("<10h",data,sizes["random"])==(street["wander"]["id"],)*10
        assert struct.unpack_from("<h",data,sizes["perm"]+sizes["misc"])[0]==street.get("boss",{}).get("id",0)
        assert struct.unpack_from("<i",data,sizes["perm"]+sizes["interval"])[0]==street["interval"]
        for k in ("wander","boss"):
            if k not in street: continue
            m=street[k]
            name,key,*stats=records[m["id"]%100]
            assert (name,key)==(m["name"],m["keyword"])
            assert list(map(int,stats[:5]))==[1,m["level"],m["hp"],m["xp"],m["gold"]]
            assert list(map(int,stats[-4:]))==[m["pack"],1,0,0]
    print("PASS: 15 street populations, four guardians, all 48 native templates and preserved exits")
    return files,manifest


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive",required=True,type=Path)
    parser.add_argument("--cc",default="gcc")
    parser.add_argument("--replay",action="store_true",help="Exercise all actual native routes and a natural pack in a fresh portable realm")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="oceancrest-outskirts-test-") as temp:
        folder=Path(temp)
        world=manage.prepare_archive(args.archive.resolve(strict=True),folder/"world","Realmkeeper")
        files,manifest=verify(world,folder,args.cc)
        if args.replay:
            from replay_outskirts import play
            for name,data in files.items():
                (world/name).write_bytes(data)
            source=world/"src_3.00"
            subprocess.run([sys.executable,str(coast.HERE.parent/"engine/manage.py"),
                            "build","--work",str(world),"--cc",args.cc],
                           check=True,timeout=240)
            reader=folder/"trail-reader"
            subprocess.run([args.cc,"-m32","-std=gnu99","-DTRAIL_REPLAY","-I",str(source),
                            str(coast.HERE/"oceancrest-native-records.c"),str(source/"compress.o"),
                            "-o",str(reader)],check=True,timeout=30)
            try:
                with (folder/"engine.log").open("wb") as log:
                    play(world,manifest,reader,log,isolation=None,combat=False)
            except Exception:
                print((folder/"engine.log").read_text(errors="replace")[-4000:],flush=True)
                raise
            print("PASS: portable ELF32 socket traversal and natural pack; no private release receipt",flush=True)
