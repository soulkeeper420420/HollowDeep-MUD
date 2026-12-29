"""Private deterministic reservation PLAN only; never creates any native world record.

Use only on a protected, stable copy. The review pins a fresh complete audit,
the exact content manifest, explicit room range and wholly absent template
shards, and a separately reviewed native source/dormant reference inventory.
The resulting mapping is not permission to install or evidence of vacancy on
a later live snapshot. No private input or plan belongs in public Git.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re

from audit_world import audit, get_abi
from validate_region import validate

SCHEMA=1
LIMITS={"monster":2048,"item":4096}
ABI_LIMITS={"CMAX":2048,"OMAX":4096}
KINDS=("room","monster","item")
SHA=re.compile(r"[0-9a-f]{64}\Z")
KEY=re.compile(r"[a-z0-9][a-z0-9_-]{0,79}\Z")

def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def canonical(value) -> bytes:
    return (json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True)+"\n").encode()

def require(ok,message):
    if not ok:raise ValueError(message)

def strict_json(raw: bytes):
    def pairs(items):
        result={}
        for k,v in items:
            require(k not in result,"duplicate JSON field")
            result[k]=v
        return result
    return json.loads(raw,object_pairs_hook=pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite value")))

def private_read(path: Path, maximum=4*1024*1024) -> bytes:
    require(not path.is_symlink() and path.is_file(),"unsafe input file")
    require(path.stat().st_size<=maximum,"input too large")
    raw=path.read_bytes()
    require(len(raw)<=maximum,"input too large")
    return raw

def read_pinned(path: Path, expected: str):
    require(isinstance(expected,str) and bool(SHA.fullmatch(expected)),"explicit SHA-256 pin required")
    raw=private_read(path)
    require(digest(raw)==expected,"input checksum mismatch")
    return strict_json(raw),raw

def exact_set(obj,keys,message):
    require(isinstance(obj,dict) and set(obj)==set(keys),message)

def ids(values,limit,label):
    require(isinstance(values,list) and all(type(x) is int and 0<x<limit for x in values),label+" invalid values")
    require(len(values)==len(set(values)),label+" duplicates")
    return set(values)

def keys(records):
    result=[r["key"] for r in records]
    require(all(isinstance(k,str) and KEY.fullmatch(k) for k in result),"invalid private content key")
    require(len(result)==len(set(result)),"duplicate private content key")
    return result

def verified_candidate_abi(installed,target):
    exact_set(target,installed,"candidate ABI fields changed")
    for key,value in installed.items():
        if key in ABI_LIMITS:
            require(value<=ABI_LIMITS[key] and target[key]==ABI_LIMITS[key],"unexpected capacity ceiling")
        else:
            require(target[key]==value,"native ABI/layout changed")
    require(installed["RMAX"]<=32768 and target["MFILESIZE"]==100 and target["OFILESIZE"]==100,
            "unsupported room or shard geometry")

def reserve(world,installed,target,builders,manifest_raw,review_raw,reference_raw):
    """Pure reviewed mapping generation; no native writes. No liveness claim."""
    verified_candidate_abi(installed,target)
    manifest=strict_json(manifest_raw); summary=validate(manifest)
    review=strict_json(review_raw)
    exact_set(review,("schema","region","manifest_sha256","world_sha256","candidate_abi_sha256",
                      "references_sha256","room_range","monster_shards","item_shards"),"invalid reservation review")
    require(type(review["schema"]) is int and review["schema"]==SCHEMA,"unsupported review schema")
    require(review["region"]==manifest["region"],"region mismatch")
    require(review["manifest_sha256"]==digest(manifest_raw),"private manifest changed")
    require(review["candidate_abi_sha256"]==digest(canonical(target)),"candidate ABI changed")
    require(review["references_sha256"]==digest(reference_raw),"reference review changed")
    reference=strict_json(reference_raw)
    exact_set(reference,("schema","native_source_manifest_sha256","scope","excluded"),"invalid reference inventory")
    require(type(reference["schema"]) is int and reference["schema"]==SCHEMA,"unsupported reference schema")
    require(isinstance(reference["native_source_manifest_sha256"],str) and SHA.fullmatch(reference["native_source_manifest_sha256"]),
            "missing independently reviewed source manifest digest")
    require(reference["scope"]==["native-source","extensions","dormant-world","persistent-references","operator-reservations"],
            "reference scope incomplete")
    exact_set(reference["excluded"],KINDS,"reference classes missing")
    inventory={}
    audited=audit(world,installed,builders,inventory=inventory)
    require(audited["snapshot_sha256"]==review["world_sha256"],"world snapshot changed")
    # Do not waive parse failures, even when the affected records lie outside
    # the intended allocation: their unknown references could point to it.
    require(audited["warnings"]==0,"unclassified world records; resolve before reserving")
    bounds={"room":target["RMAX"],**LIMITS}
    exclusion={}
    for kind in KINDS:
        blocked=set(inventory["occupied"][kind])|set(inventory["referenced"][kind])
        if kind=="room":blocked|=set(inventory["reserved_rooms"])
        blocked|=ids(reference["excluded"][kind],bounds[kind],kind+" exclusions")
        require(all(0<=i<bounds[kind] for i in blocked),"existing record/reference outside expanded limit")
        exclusion[kind]=blocked
    room_keys=keys(manifest["rooms"]); monster_keys=keys(manifest["monsters"])
    npc_keys=keys(manifest["npcs"]); item_keys=keys(manifest["items"])
    require(not set(monster_keys)&set(npc_keys),"combat/NPC key collision")
    block=review["room_range"]
    require(isinstance(block,list) and len(block)==2 and all(type(x) is int for x in block),"invalid room range")
    low,high=block
    require(2<=low<=high<bounds["room"] and high-low+1==len(room_keys),"room allocation is not exact contiguous span")
    room_ids=list(range(low,high+1))
    require(not (set(room_ids)&exclusion["room"]),"room record, reference or builder collision")

    def template_range(kind,count):
        selected=review[kind+"_shards"]; size=target["MFILESIZE" if kind=="monster" else "OFILESIZE"]
        require(isinstance(selected,list) and all(type(s) is int for s in selected),"invalid shard list")
        require(selected==sorted(set(selected)) and len(selected)==(count+size-1)//size,"shard count mismatch or duplicate")
        used=set(inventory["shards"][kind]);old=installed["CMAX" if kind=="monster" else "OMAX"]
        # Never touch a currently present shard, even one that is partial
        # or zero-filled. Reserve complete previously absent shards above
        # the historical template namespace, with no dangling references.
        available=[]
        for shard in selected:
            first=shard*size; last=first+size-1
            require(first>=1000 and last<bounds[kind],"shard outside expanded whole-shard range")
            require(shard not in used,"template shard already present")
            require(not(set(range(first,last+1))&exclusion[kind]),"template shard contains referenced or reserved ID")
            # installed may already be capacity-expanded on a reviewed host.
            require(old<=bounds[kind],"unexpected installed ceiling")
            available.extend(range(first,last+1))
        return available[:count],available[count:]
    mids,unused_m=template_range("monster",len(monster_keys)+len(npc_keys))
    iids,unused_i=template_range("item",len(item_keys))
    return {
        "schema":SCHEMA,"status":"private-reservation-plan-only","region":manifest["region"],
        "world_sha256":audited["snapshot_sha256"],"manifest_sha256":digest(manifest_raw),
        "candidate_abi_sha256":digest(canonical(target)),"references_sha256":digest(reference_raw),
        "review_sha256":digest(review_raw),"native_source_manifest_sha256":reference["native_source_manifest_sha256"],
        "mapping":{"rooms":dict(zip(room_keys,room_ids)),
                   "monsters":dict(zip(monster_keys,mids)),
                   "npcs":dict(zip(npc_keys,mids[len(monster_keys):])),
                   "items":dict(zip(item_keys,iids))},
        "whole_shards":{"monster":review["monster_shards"],"item":review["item_shards"]},
        "unused_reserved":{"monster":unused_m,"item":unused_i},
        "counts":summary,"external_connection":None,"native_records_written":False,
        "activation_authorized":False}

def write_new_private(path: Path,data: bytes,world: Path):
    resolved=path.resolve(strict=False)
    require(not resolved.is_relative_to(world.resolve()),"output must be outside protected world")
    require(not path.is_symlink(),"unsafe output")
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as stream:
        stream.write(data);stream.flush();os.fsync(stream.fileno())

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("world","installed_src","candidate_src","manifest","review","references","output"):
        p.add_argument(arg,type=Path)
    p.add_argument("--review-sha256",required=True)
    p.add_argument("--builders",type=Path)
    p.add_argument("--verify-sha256",help="Reproduce and verify an existing private plan without writing")
    a=p.parse_args()
    _,review_raw=read_pinned(a.review,a.review_sha256)
    target=get_abi(a.candidate_src);installed=get_abi(a.installed_src)
    result=reserve(a.world,installed,target,a.builders or a.world/"hollowdeep-data/builders.db",
                   private_read(a.manifest),review_raw,private_read(a.references))
    data=canonical(result);sha=digest(data)
    if a.verify_sha256:
        require(SHA.fullmatch(a.verify_sha256) and sha==a.verify_sha256 and private_read(a.output)==data,"reservation verification failed")
    else:write_new_private(a.output,data,a.world)
    # Deliberately don't print key mappings or new native IDs.
    print(json.dumps({"region":result["region"],"counts":result["counts"],"plan_sha256":sha,
                      "verified":bool(a.verify_sha256),"native_records_written":False,"activation_authorized":False},sort_keys=True))
if __name__=="__main__":main()
