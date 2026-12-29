"""Read-only native world capacity audit. Never assign IDs or write world records."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile

ABI_KEYS = ("room","monster","item","exit","room_id","random","perm_mon",
            "perm_obj","timer","timer_id","exit_room","carry","level","xp",
            "gold","spells","item_key","monster_key","RMAX","CMAX","OMAX",
            "MFILESIZE","OFILESIZE","MAXALVL","room_trap_exit","monster_room")
PROBE = '''
#include "mstruct.h"
#define O(T,F) __builtin_offsetof(T,F)
int hd_world_abi[]={sizeof(room),sizeof(creature),sizeof(object),sizeof(exit_),
O(room,rom_num),O(room,random),O(room,perm_mon),O(room,perm_obj),
sizeof(lasttime),O(lasttime,misc),O(exit_,room),O(creature,carry),
O(creature,level),O(creature,experience),O(creature,gold),O(creature,spells),
O(object,key),O(creature,key),RMAX,CMAX,OMAX,MFILESIZE,OFILESIZE,MAXALVL,
O(room,trapexit),O(creature,rom_num)};
'''
def get_abi(src: Path) -> dict:
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        (p/"probe.c").write_text(PROBE)
        subprocess.run(["cc","-m32","-S","-I",str(src.resolve()),str(p/"probe.c"),
                        "-o",str(p/"probe.s")],check=True,capture_output=True)
        asm = (p/"probe.s").read_text().split("hd_world_abi:",1)[1]
        vals = [int(v) for v in re.findall(r"^\s*\.long\s+(\d+)\s*$",asm,re.M)]
    if len(vals) != len(ABI_KEYS):
        raise ValueError("cannot establish native ABI")
    abi=dict(zip(ABI_KEYS, vals))
    if tuple(abi[k] for k in ("room","monster","item","exit","timer","MFILESIZE","OFILESIZE")) != (480,1184,352,44,12,100,100):
        raise ValueError("unsupported native ABI; audit refused")
    return abi

def audit(world: Path, abi: dict, builders: Path, *, inventory: dict | None = None) -> dict:
    h=hashlib.sha256()
    warnings=[]
    occupied={k:set() for k in ("room","monster","item")}
    zero={k:set() for k in ("monster","item")}
    refs={k:set() for k in occupied}
    bounds={"room":abi["RMAX"],"monster":abi["CMAX"],"item":abi["OMAX"]}
    mob_levels=[]
    seen_shards={k:set() for k in ("monster","item")}
    seen_rooms=set()
    if world.is_symlink() or any((world/name).is_symlink() or not (world/name).is_dir() for name in ("rooms","objmon")):
        raise ValueError("unsafe native world directory")
    total_rooms=0
    def read(path):
        if path.is_symlink() or not path.is_file():
            raise ValueError("nonregular world record")
        b=path.read_bytes()
        h.update(path.relative_to(world).as_posix().encode()+b"\0"+hashlib.sha256(b).digest())
        return b
    def s(b,p): return struct.unpack_from("<h",b,p)[0]
    def i(b,p): return struct.unpack_from("<i",b,p)[0]
    def ref(kind,value):
        if value>0: refs[kind].add(value)
    def item_refs(b,p):
        key=b[p+abi["item_key"]+40:p+abi["item_key"]+60].split(b"\0",1)[0]
        if key.isdigit(): ref("item",int(key))
    def items(b,p,n,depth=0):
        if depth>32 or not 0<=n<=10000: raise ValueError("invalid nested item count")
        for _ in range(n):
            if p+abi["item"]+4>len(b): raise ValueError("truncated item")
            item_refs(b,p)
            p+=abi["item"]
            cnt=i(b,p); p=items(b,p+4,cnt,depth+1)
        return p
    def mob_refs(b,offset=0):
        ref("room",s(b,offset+abi["monster_room"]))
        for j in range(10): ref("item", s(b,offset+abi["carry"]+2*j))
        key=b[offset+abi["monster_key"]+40:offset+abi["monster_key"]+60].split(b"\0",1)[0]
        if key.isdigit(): ref("monster",int(key))
    for path in sorted((world/"rooms").iterdir()):
        if not re.fullmatch(r"r\d+",path.name): continue
        total_rooms+=1; rid=int(path.name[1:]); occupied["room"].add(rid)
        try:
            if rid in seen_rooms: raise ValueError("duplicate numeric room filename")
            seen_rooms.add(rid)
            b=read(path)
            if len(b)<abi["room"]+24 or s(b,abi["room_id"])!=rid:
                raise ValueError("short or mismatched room header")
            ref("room",s(b,abi["room_trap_exit"]))
            for j in range(10):
                ref("monster",s(b,abi["random"]+2*j))
                ref("monster",s(b,abi["perm_mon"]+abi["timer_id"]+abi["timer"]*j))
                ref("item",s(b,abi["perm_obj"]+abi["timer_id"]+abi["timer"]*j))
            p=abi["room"]; n=i(b,p); p+=4
            if not 0<=n<=1000: raise ValueError("invalid exits count")
            for _ in range(n):
                if p+abi["exit"]>len(b): raise ValueError("short exit")
                ref("room",s(b,p+abi["exit_room"])); p+=abi["exit"]
            n=i(b,p); p+=4
            if not 0<=n<=1000: raise ValueError("invalid room mob count")
            for _ in range(n):
                if p+abi["monster"]+4>len(b): raise ValueError("short embedded mob")
                mob_refs(b,p); p+=abi["monster"]; nobj=i(b,p); p=items(b,p+4,nobj)
            n=i(b,p); p=items(b,p+4,n)
            for _ in range(3):
                n=i(b,p); p+=4
                if n<0 or p+n>len(b): raise ValueError("invalid descriptor length")
                p+=n
            if p!=len(b): raise ValueError("unconsumed room bytes")
        except (OSError,ValueError,struct.error) as ex:
            warnings.append(("room",rid,str(ex)))
    for path in sorted((world/"objmon").iterdir()):
        if not re.fullmatch(r"[mo]\d+",path.name): continue
        kind="monster" if path.name.startswith("m") else "item"
        shard=int(path.name[1:]); width=abi[kind]; slots=abi["MFILESIZE" if kind=="monster" else "OFILESIZE"]
        try:
            if shard in seen_shards[kind]: raise ValueError("duplicate numeric shard filename")
            seen_shards[kind].add(shard)
            b=read(path)
            if len(b)%width or len(b)>width*slots:
                raise ValueError("invalid shard length")
            for slot in range(len(b)//width):
                rid=shard*slots+slot; record=b[slot*width:(slot+1)*width]
                if any(record):
                    occupied[kind].add(rid)
                    if kind=="monster":
                        mob_refs(record); mob_levels.append(record[abi["level"]])
                    else: item_refs(record,0)
                else: zero[kind].add(rid)
        except (OSError,ValueError,struct.error) as ex:
            warnings.append((kind,shard,str(ex)))
    reserved=set(); ranges=[]
    if builders.exists() or builders.is_symlink():
        try:
            b=read(builders); tokens=b.decode("ascii").split()
            if len(tokens)<3 or tokens[:2]!=["HOLLOWDEEP_BUILDERS","1"]: raise ValueError("bad ranges header")
            count=int(tokens[2])
            if not 0<=count<=128 or len(tokens)!=3+3*count: raise ValueError("bad range count")
            for j in range(count):
                low,high=map(int,tokens[4+3*j:6+3*j])
                if not 2<=low<=high<bounds["room"] or any(x in reserved for x in range(low,high+1)):
                    raise ValueError("invalid or overlapping range")
                ranges.append([low,high]); reserved.update(range(low,high+1))
        except (OSError,ValueError) as ex: warnings.append(("ranges",0,str(ex)))
    summary={}
    for k,limit in bounds.items():
        in_range=set(range(1,limit))
        exclusion=occupied[k]|refs[k]|(reserved if k=="room" else set())
        free=in_range-exclusion
        summary[k]={"limit_exclusive":limit,"occupied_within":len(occupied[k]&in_range),
                    "occupied_outside":len(occupied[k]-in_range-{0}),
                    "referenced_unoccupied":len((refs[k]-occupied[k])&in_range),
                    "candidate_unreferenced_missing":len(free) if k=="room" else 0,
                    "candidate_unreferenced_zero":len(free&zero.get(k,set())),
                    "absent_or_unwritten":len(free-zero.get(k,set())) if k!="room" else 0}
    # Exact native IDs are for an authorized private reservation stage only.
    # The existing command-line output remains aggregate-only.
    if inventory is not None:
        inventory.update(occupied={k:sorted(v) for k,v in occupied.items()},
                         referenced={k:sorted(v) for k,v in refs.items()},
                         zero={k:sorted(v) for k,v in zero.items()},
                         shards={k:sorted(v) for k,v in seen_shards.items()},
                         reserved_rooms=sorted(reserved),
                         warnings=[{"kind":k,"number":n,"reason":why} for k,n,why in warnings])
    return {"abi":abi,"rooms_scanned":total_rooms,"records":summary,"builder_ranges":ranges,
            "highest_template_level":max(mob_levels,default=0),"warnings":len(warnings),
            "warning_kinds":{k:sum(x[0]==k for x in warnings) for k in sorted({x[0] for x in warnings})},
            "snapshot_sha256":h.hexdigest(),
            "allocation_authorized":False,"note":"World-only inventory; no player saves, hard-coded or extension cross-references scanned. Missing slots are not vacancy."}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("world",type=Path); p.add_argument("src",type=Path)
    p.add_argument("--builders",type=Path)
    a=p.parse_args()
    print(json.dumps(audit(a.world,get_abi(a.src),a.builders or a.world/"hollowdeep-data/builders.db"),sort_keys=True))
