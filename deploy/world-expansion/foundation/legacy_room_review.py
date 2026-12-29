"""Read-only comparison of unclassified room records with the pinned stock archive.

The comparison is diagnostic, NOT a waiver or native compatibility proof.
Only a reviewed actual loader can establish the meaning of legacy bytes.
Neither stock records nor private records are rewritten.
"""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct
import tarfile

from audit_world import audit,get_abi
from reserve_region import canonical,digest,require,write_new_private

ORIGINAL_SHA256="05fa24e9d475636bb77020e00a3c2b77a21516af63eef7baf6779ffc1f75e0c0"
MAX_ROOM_BYTES=4*1024*1024

def read_original(archive: Path,room_numbers: set[int]) -> dict[int,bytes]:
    require(not archive.is_symlink() and archive.is_file(),"unsafe original archive")
    h=hashlib.sha256()
    with archive.open("rb") as stream:
        for chunk in iter(lambda:stream.read(65536),b""):h.update(chunk)
    require(h.hexdigest()==ORIGINAL_SHA256,"original distribution pin mismatch")
    records={}
    # Do not extract paths. Read only exact canonical room member names.
    with tarfile.open(archive,"r|gz") as source:
        for member in source:
            if not re.fullmatch(r"rooms/r[0-9]{5}",member.name):continue
            n=int(member.name[-5:])
            if n not in room_numbers:continue
            require(n not in records,"duplicate stock room member")
            require(member.isfile() and 0<=member.size<=MAX_ROOM_BYTES,"unsafe stock room")
            reader=source.extractfile(member)
            require(reader is not None,"stock room unavailable")
            raw=reader.read(MAX_ROOM_BYTES+1)
            require(len(raw)==member.size,"stock room size changed")
            records[n]=raw
    return records

def compare(world: Path,abi: dict,builders: Path,archive: Path):
    inventory={}
    result=audit(world,abi,builders,inventory=inventory)
    numbers={r["number"] for r in inventory["warnings"] if r["kind"]=="room"}
    originals=read_original(archive,numbers)
    rows=[];classes=Counter()
    for entry in inventory["warnings"]:
        if entry["kind"]!="room":
            classes["non_room_warning"]+=1;continue
        n=entry["number"];path=world/"rooms"/f"r{n:05d}"
        raw=None
        if path.is_file() and not path.is_symlink() and path.stat().st_size<=MAX_ROOM_BYTES:
            raw=path.read_bytes()
        stock=originals.get(n)
        state="unreadable" if raw is None else "not_in_original" if stock is None else "exact_stock_bytes" if raw==stock else "changed_from_original"
        # Numeric filename aliases remain errors, even if the canonical path
        # happens to match stock bytes. The duplicate is not resolved.
        if entry["reason"]=="duplicate numeric room filename":state="ambiguous_filename"
        classes[state]+=1
        header=struct.unpack_from("<h",raw,0)[0] if raw is not None and len(raw)>=2 else None
        form=("truncated_header" if raw is not None and len(raw)<abi["room"] else
              "header_alias_or_placeholder" if header is not None and header!=n else
              "trailing_bytes" if entry["reason"]=="unconsumed room bytes" else "other")
        rows.append({"room":n,"reason":entry["reason"],"category":form,
                     "state":state,"current_sha256":digest(raw) if raw is not None else None,
                     "stock_sha256":digest(stock) if stock is not None else None,
                     "current_size":len(raw) if raw is not None else None,"header_room":header})
    # Exact stock match is useful evidence, not permission to skip an unknown
    # format, ignore tail references, or edit an existing world record.
    private={"schema":1,"world_sha256":result["snapshot_sha256"],"original_archive_sha256":ORIGINAL_SHA256,
             "classifications":dict(classes),"records":rows,"warnings":result["warnings"],
             "reservation_authorized":False}
    aggregate={"world_sha256":result["snapshot_sha256"],"warnings":result["warnings"],
               "classifications":dict(classes),"room_forms":dict(Counter(x["category"] for x in rows)),
               "review_sha256":digest(canonical(private)),"reservation_authorized":False}
    return private,aggregate

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("world",type=Path);p.add_argument("src",type=Path);p.add_argument("original",type=Path)
    p.add_argument("--builders",type=Path);p.add_argument("--private-output",type=Path)
    a=p.parse_args()
    private,summary=compare(a.world,get_abi(a.src),a.builders or a.world/"hollowdeep-data/builders.db",a.original)
    if a.private_output:write_new_private(a.private_output,canonical(private),a.world)
    print(json.dumps(summary,sort_keys=True))
if __name__=="__main__":main()
